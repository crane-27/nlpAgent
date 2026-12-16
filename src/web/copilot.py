"""Grounded Research Copilot & Material Converter for CiteTrace sessions.

Powers the inline ChatGPT/Gemini-style side chat inside any completed or
in-progress session:
- strictly grounded in the session's ``evidence.json``, ``citations.json``,
  ``ecosystem.json``, and ``report.md``;
- supports quoted text follow-ups from the report ("引用追问");
- provides 3 one-click academic conversion presets (NSFC/Award impact summary,
  English homepage Impact Highlights, and peer-identified limitations / next
  research ideas);
- validates every ``[E####]`` mentioned in replies against the real evidence
  ledger and persists side-chat history to ``copilot_chat.json``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..config import AppConfig
from ..core.llm import LLMClient, response_usage_tokens
from ..core.session import atomic_write_text
from ..utils import utc_now

COPILOT_CHAT_FILE = "copilot_chat.json"
_EID_GROUP_RE = re.compile(r"\[(E\d{4,}(?:\s*[,，、]\s*E\d{4,})*)\]")
_EID_SINGLE_RE = re.compile(r"E\d{4,}")

COPILOT_PRESETS: dict[str, dict[str, str]] = {
    "grant_summary": {
        "label": "基金 / 评奖用 250 字影响陈述",
        "prompt": (
            "请严格基于当前已核查证据（优先引用实质性正向评价、方法采用、核心扩展与独立外部他引），"
            "提炼一段 220–300 字、可直接放进国家自然科学基金/学术评奖申报书的中文「学术影响力陈述」。"
            "要求：客观克制、行文凝练自然、绝不泄露 JSON/系统内部术语，且每项关键事实紧跟 [E####] 编号，"
            "最后附一句证据边界说明。"
        ),
    },
    "homepage_highlights": {
        "label": "英文个人主页 Impact Highlights",
        "prompt": (
            "Please synthesize 3–5 crisp, publication-grade English bullet points suitable for an academic "
            "homepage or CV 'Selected Impact & Adoption Highlights' section, strictly grounded in the verified "
            "evidence ledger and open-source ecosystem data. Highlight top-venue adoptions, method extensions, "
            "verified high-impact/Fellow teams (only if explicitly verified in the ledger—never invent titles), "
            "and open-source traction. Append [E####] provenance tags to every academic claim."
        ),
    },
    "research_gaps": {
        "label": "局限性汇总与未来研究选题",
        "prompt": (
            "请专门梳理当前证据账本中引用论文指出的局限性（limitation）、方法扩展方向（extension）与工程落地瓶颈，"
            "提炼 3 个最具研究价值的「后续改进切入点 / 顶会选题方向」。每个方向请包含："
            "① 同行指出的具体瓶颈（附 [E####] 原文依据）；② 可行的技术改进思路；③ 建议验证场景。"
        ),
    },
}


def read_copilot_history(session_dir: Path) -> list[dict[str, Any]]:
    path = session_dir / COPILOT_CHAT_FILE
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    items = raw.get("messages") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return []
    return [dict(item) for item in items if isinstance(item, dict)]


def write_copilot_history(session_dir: Path, messages: Sequence[Mapping[str, Any]]) -> None:
    atomic_write_text(
        session_dir / COPILOT_CHAT_FILE,
        json.dumps(
            {
                "schema_version": "1.0",
                "updated_at": utc_now(),
                "messages": list(messages),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )


def clear_copilot_history(session_dir: Path) -> None:
    path = session_dir / COPILOT_CHAT_FILE
    if path.exists():
        try:
            path.unlink()
        except OSError:
            write_copilot_history(session_dir, [])


def extract_cited_eids(text: str, valid_eids: set[str]) -> tuple[list[str], list[str]]:
    """Return (valid_cited, unknown_cited) preserving first-seen order."""
    valid_found: list[str] = []
    unknown_found: list[str] = []
    for grp in _EID_GROUP_RE.finditer(text or ""):
        for item in _EID_SINGLE_RE.finditer(grp.group(1)):
            eid = item.group(0)
            if eid in valid_eids:
                if eid not in valid_found:
                    valid_found.append(eid)
            else:
                if eid not in unknown_found:
                    unknown_found.append(eid)
    return valid_found, unknown_found


def _build_grounding_bundle(
    *,
    request: Mapping[str, Any],
    status: Mapping[str, Any],
    citations: Mapping[str, Any],
    evidence: Sequence[Mapping[str, Any]],
    ecosystem: Sequence[Mapping[str, Any]],
    report_md: str,
) -> tuple[str, set[str]]:
    selected = status.get("selected_scholar") if isinstance(status.get("selected_scholar"), Mapping) else {}
    req_scholar = request.get("scholar") if isinstance(request.get("scholar"), Mapping) else {}
    scholar_name = str(selected.get("name") or req_scholar.get("name") or req_scholar.get("orcid") or "目标学者")
    affs = list(selected.get("affiliations") or [])
    if not affs and req_scholar.get("affiliation"):
        affs = [str(req_scholar["affiliation"])]

    works_compact = []
    for w in (citations.get("works") or [])[:10]:
        if not isinstance(w, Mapping):
            continue
        works_compact.append(
            {
                "paper_id": w.get("target_paper_id"),
                "title": w.get("target_title"),
                "year": w.get("year"),
                "venue": w.get("venue"),
                "citation_count": w.get("citation_count"),
                "author_position": w.get("author_position"),
                "is_corresponding": w.get("is_corresponding"),
            }
        )

    valid_eids: set[str] = set()
    ev_compact = []
    for ev in evidence[:40]:
        if not isinstance(ev, Mapping):
            continue
        eid = str(ev.get("evidence_id") or "").strip()
        if eid:
            valid_eids.add(eid)
        citing = ev.get("citing") if isinstance(ev.get("citing"), Mapping) else {}
        assess = ev.get("author_assessment") if isinstance(ev.get("author_assessment"), Mapping) else {}
        authors_brief = []
        for a in (assess.get("authors") or [])[:4]:
            if isinstance(a, Mapping):
                authors_brief.append(
                    {
                        "name": a.get("name"),
                        "role": a.get("role"),
                        "h_index": a.get("h_index"),
                        "verified_honors": a.get("verified_honors") or [],
                    }
                )
        ev_compact.append(
            {
                "evidence_id": eid,
                "target_title": ev.get("target_title") or (ev.get("target") or {}).get("title"),
                "citing_title": ev.get("citing_title") or citing.get("title"),
                "year": ev.get("year") or citing.get("year"),
                "venue": citing.get("venue") or ev.get("venue"),
                "relations": ev.get("relations") or [],
                "verification": ev.get("verification"),
                "status": ev.get("status"),
                "claim": ev.get("claim") or ev.get("claim_zh"),
                "quote": str(ev.get("quote") or "")[:480],
                "independence": (assess.get("independence") or {}).get("label_zh")
                if isinstance(assess.get("independence"), Mapping)
                else None,
                "authors": authors_brief,
            }
        )

    eco_compact = []
    for eco in ecosystem[:6]:
        if not isinstance(eco, Mapping):
            continue
        gh = eco.get("github") if isinstance(eco.get("github"), Mapping) else {}
        hf = eco.get("huggingface") if isinstance(eco.get("huggingface"), Mapping) else {}
        eco_compact.append(
            {
                "paper_title": eco.get("paper_title") or eco.get("method_name"),
                "summary_zh": eco.get("summary_zh"),
                "primary_repo": (gh.get("primary_repo") or {}).get("full_name")
                if isinstance(gh.get("primary_repo"), Mapping)
                else None,
                "github_stars": gh.get("total_stars"),
                "hf_downloads": hf.get("total_model_downloads"),
                "industrial_signals": [
                    s.get("category")
                    for s in (eco.get("industrial_adoption_signals") or [])
                    if isinstance(s, Mapping)
                ],
            }
        )

    bundle = {
        "scholar": {
            "name": scholar_name,
            "affiliations": affs[:2],
            "h_index": selected.get("h_index"),
            "cited_by_count": selected.get("cited_by_count"),
        },
        "representative_works": works_compact,
        "evidence_ledger": ev_compact,
        "ecosystem_summary": eco_compact,
        "report_excerpt": (report_md or "")[:3600],
    }
    return json.dumps(bundle, ensure_ascii=False, indent=2), valid_eids


async def run_session_copilot(
    *,
    session_dir: Path,
    session_id: str,
    config: AppConfig,
    question: str,
    quoted_text: str | None = None,
    preset: str | None = None,
    request: Mapping[str, Any],
    status: Mapping[str, Any],
    citations: Mapping[str, Any],
    evidence: Sequence[Mapping[str, Any]],
    ecosystem: Sequence[Mapping[str, Any]],
    report_md: str,
    llm_client: LLMClient | None = None,
) -> dict[str, Any]:
    """Execute one grounded multi-turn Copilot turn and persist to copilot_chat.json."""
    preset_key = (preset or "").strip()
    preset_info = COPILOT_PRESETS.get(preset_key)
    effective_question = (question or "").strip() or (preset_info["prompt"] if preset_info else "")
    if not effective_question:
        raise ValueError("追问内容不能为空")

    context_json, valid_eids = _build_grounding_bundle(
        request=request,
        status=status,
        citations=citations,
        evidence=evidence,
        ecosystem=ecosystem,
        report_md=report_md,
    )

    system_prompt = (
        "你是 CiteTrace 的「科研追问与材料转化助手（Grounded Research Copilot）」。\n"
        "严格准则：\n"
        "1. 你的所有学术事实与引用判断必须**严格基于**下方提供的本次调研证据账本（evidence_ledger）、代表作清单与开源生态快照，绝不编造论文、数据或未核实的学者头衔；\n"
        "2. 每个涉及具体引用论文的陈述后面，必须紧跟可回溯的证据编号，例如 `[E0001]` 或 `[E0001、E0002]`（切勿粘连成 `E0001E0002`，也切勿编造不在账本中的编号）；\n"
        "3. 严格区分实质正向（method_use / extension / positive_evaluation）与仅数据复用（data_reuse）、背景提及（background）、局限讨论（limitation）及缺全文待核项（needs_review）；绝不把背景/局限拔高为正面认可；\n"
        "4. 行文自然流畅、学术专业，禁止泄露 `h_index=`、`verified_honors 为空`、`metadata_only` 等程序内部字段名；\n"
        "5. 若用户的问题超出当前证据账本范围，请坦诚说明当前已核查材料的边界，不要凭空猜测。\n\n"
        "=== 本次调研结构化证据与上下文 ===\n"
        f"{context_json}"
    )

    history = read_copilot_history(session_dir)
    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for prev in history[-8:]:
        role = prev.get("role")
        content = str(prev.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})

    clean_quote = (quoted_text or "").strip()[:800]
    user_turn_prompt = (
        f"【用户从调研报告中引用的片段】\n> {clean_quote}\n\n【追问】\n{effective_question}"
        if clean_quote
        else effective_question
    )
    messages.append({"role": "user", "content": user_turn_prompt})

    client = llm_client or LLMClient(config.llm, session_id=session_id)
    call = await client.chat(messages, tools=None)
    reply_text = ""
    if getattr(call, "response", None) and getattr(call.response, "choices", None):
        reply_text = str(call.response.choices[0].message.content or "").strip()
    if not reply_text:
        reply_text = "未能从模型获取有效回复，请稍后重试。"

    cited_valid, cited_unknown = extract_cited_eids(reply_text, valid_eids)
    model_used = str(
        getattr(getattr(client, "config", None), "model", "")
        or (call.request or {}).get("model")
        or config.llm.model
    )

    display_user_text = (
        preset_info["label"]
        if preset_info and not (question or "").strip()
        else (question or "").strip()
    )
    now_ts = utc_now()
    user_record = {
        "role": "user",
        "content": display_user_text,
        "quoted_text": clean_quote or None,
        "preset": preset_key or None,
        "ts": now_ts,
    }
    response_usage = getattr(call.response, "usage", None)
    if response_usage is not None and hasattr(response_usage, "model_dump"):
        usage_payload = response_usage.model_dump(mode="json")
    elif isinstance(response_usage, Mapping):
        usage_payload = dict(response_usage)
    elif response_usage is not None:
        usage_payload = {"total_tokens": response_usage_tokens(call.response)}
    else:
        usage_payload = {}
    assistant_record = {
        "role": "assistant",
        "content": reply_text,
        "model": model_used,
        "cited_eids": cited_valid,
        "unknown_eids": cited_unknown,
        "usage": usage_payload,
        "duration_ms": call.duration_ms,
        "ts": utc_now(),
    }

    updated_history = [*history, user_record, assistant_record]
    write_copilot_history(session_dir, updated_history)

    return {
        "reply": assistant_record,
        "messages": updated_history,
        "model": model_used,
    }


__all__ = [
    "COPILOT_CHAT_FILE",
    "COPILOT_PRESETS",
    "clear_copilot_history",
    "extract_cited_eids",
    "read_copilot_history",
    "run_session_copilot",
    "write_copilot_history",
]
