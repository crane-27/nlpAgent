"""Natural-language prompt -> SessionRequest parser for CiteTrace Web UI.

Supports zero-friction ChatGPT-style input such as:
- ``"陈谐"``
- ``"陈谐 0000-0001-7423-617X 上海交通大学"``
- ``"调研上海交通大学陈谐老师 2020-2026 年的 3 篇代表作，重点关注语音合成方法采用，开启开源生态"``

Uses fast deterministic extraction first, and optionally enriches complex
sentences with a single structured LLM call when an LLM is configured.
Explicit UI capsule overrides always win over parsed guesses.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from ..config import AppConfig
from ..core.models import Budget, ScholarInput, Scope, SessionRequest
from ..utils import parse_json_object

_ORCID_RE = re.compile(r"\b(\d{4}-\d{4}-\d{4}-\d{3}[\dX])\b", re.IGNORECASE)
_YEAR_RANGE_RE = re.compile(r"(20\d{2}|19\d{2})\s*[-–—~至到]\s*(20\d{2}|19\d{2})")
_YEAR_FROM_RE = re.compile(
    r"(?:(?:20\d{2}|19\d{2})\s*年?\s*(?:以来|至今|以后|之后|\+)|(?:since|from|after)\s+(20\d{2}|19\d{2}))",
    re.IGNORECASE,
)
_RECENT_YEARS_RE = re.compile(r"近\s*(\d{1,2})\s*年")
_MAX_WORKS_RE = re.compile(
    r"(?:(\d{1,2})\s*篇(?:代表作|论文|代表性论文)?|(?:top\s+)?(\d{1,2})\s+(?:works|papers))",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://[^\s,，。;；]+", re.IGNORECASE)
_ROLE_PLAN_RE = re.compile(r"方案\s*([CD])(?![a-zA-Z])", re.IGNORECASE)
_FIRST_ONLY_RE = re.compile(
    r"OpenAlex\s+first\b|(?:仅|只)(?:选取|选择|选|看|要|保留|统计|纳入)?(?:署名第一|第一作者|一作)",
    re.IGNORECASE,
)

_KNOWN_AFFILIATIONS = (
    ("上海交通大学", "Shanghai Jiao Tong University"),
    ("上海交大", "Shanghai Jiao Tong University"),
    ("上交", "Shanghai Jiao Tong University"),
    ("交大", "Shanghai Jiao Tong University"),
    ("清华大学", "Tsinghua University"),
    ("北京大学", "Peking University"),
    ("复旦大学", "Fudan University"),
    ("浙江大学", "Zhejiang University"),
    ("中国科学技术大学", "University of Science and Technology of China"),
    ("斯坦福", "Stanford University"),
    ("麻省理工", "Massachusetts Institute of Technology"),
    ("卡内基梅隆", "Carnegie Mellon University"),
    ("Shanghai Jiao Tong University", "Shanghai Jiao Tong University"),
    ("Tsinghua University", "Tsinghua University"),
    ("Peking University", "Peking University"),
    ("Stanford University", "Stanford University"),
    ("MIT", "Massachusetts Institute of Technology"),
    ("CMU", "Carnegie Mellon University"),
)

_COMPUTER_SCIENCE_DEPARTMENT_RE = re.compile(
    r"\s*计算机(?:科学(?:与(?:技术|工程))?)?(?:学院|学部|系)?"
)

_FOCUS_RE = re.compile(
    r"(?:重点关注|主要关注|关注方向[是为：:]?|侧重(?:调研)?|聚焦(?:于)?)\s*([^，。,；;\n]+)"
)
_WATCHLIST_RE = re.compile(
    r"(?:重点核查|关注引用者[：:]?|关注名单[：:]?|关注团队[：:]?)\s*([^，。,；;\n]+)"
)

_FILLER_RE = re.compile(
    r"(?:请|帮我|帮忙|我想|想要|调研|调查|查一下|查询|分析|看看|梳理|一下|老师|教授|院士|学者|"
    r"代表作|代表性论文|学术影响力|引用影响力|影响力|的|论文|情况|引用|开启|关闭|同时|并且|以及|"
    r"开源生态|开源|生态|含通讯作者|包括通讯作者|通讯作者|近\d+年|\d+篇)"
)


def _extract_name_heuristic(text: str, affiliation_raw: str | None) -> str | None:
    stripped_aff = text.replace(affiliation_raw, " ") if affiliation_raw else text
    # Look for explicit "<Name>老师" / "<Name>教授" first (after removing affiliation)
    cn_title = re.search(r"([\u4e00-\u9fff]{2,4})\s*(?:老师|教授|院士|学者)", stripped_aff)
    if cn_title:
        candidate = cn_title.group(1)
        if candidate not in {"这位", "目标", "知名", "通讯", "第一", "共同", "授课"}:
            return candidate

    cleaned = _ORCID_RE.sub(" ", stripped_aff)
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = _YEAR_RANGE_RE.sub(" ", cleaned)
    cleaned = _YEAR_FROM_RE.sub(" ", cleaned)
    cleaned = _FOCUS_RE.sub(" ", cleaned)
    cleaned = _WATCHLIST_RE.sub(" ", cleaned)
    if affiliation_raw:
        cleaned = cleaned.replace(affiliation_raw, " ")
    cleaned = _FILLER_RE.sub(" ", cleaned)
    cleaned = re.sub(r"[，。、；;：:,()（）\[\]{}\"'！？!?]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return None
    # Prefer a short English full name or Chinese name token
    en_match = re.search(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z.-]+){1,3})\b", cleaned)
    if en_match:
        return en_match.group(1).strip()
    cn_match = re.search(r"([\u4e00-\u9fff]{2,4})", cleaned)
    if cn_match:
        return cn_match.group(1).strip()
    return cleaned[:80]


def parse_prompt_heuristic(
    prompt: str,
    *,
    defaults: Mapping[str, Any] | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically parse a free-form prompt into a SessionRequest dict."""
    text = (prompt or "").strip()
    base = dict(defaults or {})
    ov = dict(overrides or {})

    orcid_match = _ORCID_RE.search(text)
    orcid = orcid_match.group(1).upper() if orcid_match else None

    homepage = None
    url_match = _URL_RE.search(text)
    if url_match and "orcid.org" not in url_match.group(0).lower():
        homepage = url_match.group(0).rstrip(".,;)")

    affiliation = None
    affiliation_raw = None
    for raw_key, canonical_aff in _KNOWN_AFFILIATIONS:
        match = re.search(re.escape(raw_key), text, re.IGNORECASE)
        if not match:
            continue
        if raw_key == "交大" and re.search(
            r"[\u4e00-\u9fff]$", _FILLER_RE.sub(" ", text[:match.start()])
        ):
            # Avoid interpreting a suffix of another university name as SJTU.
            continue
        department = _COMPUTER_SCIENCE_DEPARTMENT_RE.match(text, match.end())
        end = department.end() if department else match.end()
        affiliation = canonical_aff
        affiliation_raw = text[match.start():end]
        break

    role_plan = _ROLE_PLAN_RE.search(text)
    first_only = _FIRST_ONLY_RE.search(text)
    name_text = _FIRST_ONLY_RE.sub(" ", _ROLE_PLAN_RE.sub(" ", text))
    name = _extract_name_heuristic(name_text, affiliation_raw)

    year_from = int(base.get("year_from", 2015))
    year_to = int(base.get("year_to", 2026))
    # Unqualified years describe works. Citation bounds must be explicit.
    citation_period = re.search(
        r"(?:被引|施引|引用文献)(?:检索)?(?:时间范围|范围|年份|时间)?[：:\s]*(从|自|截至|至|到)?\s*"
        r"(\d{4})年?(?:\s*[-–—~至到]\s*(\d{4})年?)?(以来|之后|以前|之前)?", text)
    citation_from = citation_to = None
    work_text = text
    if citation_period:
        prefix, first, last, suffix = citation_period.groups()
        work_text = text.replace(citation_period.group(), "")
        if last:
            citation_from, citation_to = int(first), int(last)
        elif prefix in ("截至", "至", "到") or suffix in ("以前", "之前"):
            citation_to = int(first)
        elif prefix or suffix:
            citation_from = int(first)
        else:
            citation_from = citation_to = int(first)
    yr_range = _YEAR_RANGE_RE.search(work_text)
    if yr_range:
        y1, y2 = int(yr_range.group(1)), int(yr_range.group(2))
        year_from, year_to = min(y1, y2), max(y1, y2)
    else:
        yr_from = _YEAR_FROM_RE.search(work_text)
        if yr_from:
            yr_token = next((g for g in yr_from.groups() if g), None)
            if yr_token:
                year_from = int(yr_token)
            else:
                m_digits = re.search(r"(20\d{2}|19\d{2})", yr_from.group(0))
                if m_digits:
                    year_from = int(m_digits.group(1))
        else:
            recent = _RECENT_YEARS_RE.search(text)
            if recent:
                span = max(1, min(30, int(recent.group(1))))
                year_from = max(1950, year_to - span)

    max_works = int(base.get("max_works", 2))
    mw_match = _MAX_WORKS_RE.search(text)
    if mw_match:
        mw_token = next((g for g in mw_match.groups() if g), None)
        if mw_token:
            max_works = max(1, min(20, int(mw_token)))

    include_ecosystem = bool(base.get("include_ecosystem", True))
    if any(k in text.lower() for k in ("关闭开源", "不查开源", "不要生态", "without ecosystem", "no ecosystem")):
        include_ecosystem = False
    elif any(k in text.lower() for k in ("开源", "github", "huggingface", "生态", "ecosystem")):
        include_ecosystem = True

    enable_independence_audit = bool(base.get("enable_independence_audit", False))
    if any(k in text.lower() for k in ("关闭去偏", "不做去偏", "不排除自引")):
        enable_independence_audit = False
    elif any(k in text.lower() for k in ("独立他引", "排除自引", "去偏", "独立外部")):
        enable_independence_audit = True

    enable_critic_review = bool(base.get("enable_critic_review", False))
    if any(k in text.lower() for k in ("关闭审稿", "不要审稿", "关闭红蓝")):
        enable_critic_review = False
    elif any(k in text.lower() for k in ("红蓝对抗", "审稿人", "对抗审校", "交叉审校", "critic")):
        enable_critic_review = True

    work_role_policy = str(base.get("work_author_role_policy", "plan_c"))
    if role_plan:
        work_role_policy = "plan_" + role_plan.group(1).lower()
    elif first_only:
        work_role_policy = "plan_d"
    elif any(k in text for k in ("含通讯作者", "包含通讯作者", "包括通讯作者")):
        work_role_policy = "include_corresponding"

    focus: list[str] = []
    for m in _FOCUS_RE.finditer(text):
        for item in re.split(r"[、,/与和]", m.group(1)):
            cleaned = item.strip()
            if cleaned and cleaned not in focus:
                focus.append(cleaned)

    watchlist: list[str] = []
    for m in _WATCHLIST_RE.finditer(text):
        for item in re.split(r"[、,/与和]", m.group(1)):
            cleaned = item.strip()
            if cleaned and cleaned not in watchlist:
                watchlist.append(cleaned)

    # Known aliases convenience for Chinese-English scholar inputs
    aliases: list[str] = []
    en_alias = re.search(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z.-]+){1,2})\b", text)
    if en_alias and name and en_alias.group(1) != name:
        aliases.append(en_alias.group(1))

    # Apply explicit overrides from UI pills / structured form
    scholar_ov = ov.get("scholar") if isinstance(ov.get("scholar"), Mapping) else {}
    scope_ov = ov.get("scope") if isinstance(ov.get("scope"), Mapping) else {}
    budget_ov = ov.get("budget") if isinstance(ov.get("budget"), Mapping) else {}

    final_name = (scholar_ov.get("name") or name or "").strip() or None
    final_orcid = (scholar_ov.get("orcid") or orcid or "").strip() or None
    final_aff = (scholar_ov.get("affiliation") or affiliation or "").strip() or None
    final_home = (scholar_ov.get("homepage") or homepage or "").strip() or None
    final_aliases = list(scholar_ov.get("aliases") or aliases)

    if not final_name and not final_orcid:
        final_name = text[:80] if text else None

    scholar_dict: dict[str, Any] = {}
    if final_name:
        scholar_dict["name"] = final_name
    if final_orcid:
        scholar_dict["orcid"] = final_orcid
    if final_aff:
        scholar_dict["affiliation"] = final_aff
    if final_home:
        scholar_dict["homepage"] = final_home
    if final_aliases:
        scholar_dict["aliases"] = final_aliases

    def _pick_int(
        key: str, fallback: int, *, alt_map: Mapping[str, Any] | None = None
    ) -> int:
        raw = scope_ov.get(key)
        if raw in (None, "") and alt_map is not None:
            raw = alt_map.get(key)
        if raw in (None, ""):
            raw = base.get(key, fallback)
        if raw in (None, ""):
            return fallback
        return int(raw)

    def _pick_bool(key: str, fallback: bool) -> bool:
        raw = scope_ov.get(key)
        if raw is None:
            raw = base.get(key, fallback)
        if raw is None:
            return fallback
        return bool(raw)

    fulltexts_per_work = _pick_int("fulltexts_per_work", 5)
    fulltext_backfill = _pick_bool("fulltext_backfill", True)
    triage_top_k = _pick_int("triage_top_k", 20)
    max_citations_per_work = _pick_int("max_citations_per_work", 30)
    # Prevent a hidden default triage_top_k from silently throttling an explicitly
    # raised per-work fulltext target or backfill pool.
    if scope_ov.get("triage_top_k") in (None, ""):
        min_triage = fulltexts_per_work * 2 if fulltext_backfill else fulltexts_per_work
        triage_top_k = max(triage_top_k, min(100, min_triage))
    if scope_ov.get("max_citations_per_work") in (None, ""):
        max_citations_per_work = max(max_citations_per_work, min(100, triage_top_k))

    scope_dict: dict[str, Any] = {
        "citation_year_from": scope_ov.get("citation_year_from", citation_from),
        "citation_year_to": scope_ov.get("citation_year_to", citation_to),
        "year_from": int(scope_ov.get("year_from", year_from)),
        "year_to": int(scope_ov.get("year_to", year_to)),
        "max_works": int(scope_ov.get("max_works", max_works)),
        "max_citations_per_work": max_citations_per_work,
        "max_fulltexts": _pick_int("max_fulltexts", 30, alt_map=budget_ov),
        "fulltexts_per_work": fulltexts_per_work,
        "max_fulltext_downloads": _pick_int("max_fulltext_downloads", 60),
        "fulltext_concurrency": _pick_int("fulltext_concurrency", 3),
        "fulltext_timeout_s": _pick_int("fulltext_timeout_s", 45),
        "reuse_fulltext_cache": _pick_bool("reuse_fulltext_cache", True),
        "fulltext_backfill": fulltext_backfill,
        "triage_top_k": triage_top_k,
        "work_author_role_policy": str(
            scope_ov.get("work_author_role_policy", work_role_policy)
        ),
        "include_ecosystem": bool(scope_ov.get("include_ecosystem", include_ecosystem)),
        "enable_independence_audit": bool(
            scope_ov.get("enable_independence_audit", enable_independence_audit)
        ),
        "enable_critic_review": bool(
            scope_ov.get("enable_critic_review", enable_critic_review)
        ),
    }
    if scope_dict["year_from"] > scope_dict["year_to"]:
        scope_dict["year_from"], scope_dict["year_to"] = (
            scope_dict["year_to"],
            scope_dict["year_from"],
        )

    budget_dict: dict[str, Any] = {
        "max_wall_minutes": float(
            budget_ov.get("max_wall_minutes", base.get("max_wall_minutes", 360))
        ),
        "max_llm_calls": int(budget_ov.get("max_llm_calls", base.get("max_llm_calls", 1000))),
        "max_llm_tokens": int(
            budget_ov.get("max_llm_tokens", base.get("max_llm_tokens", 100_000_000))
        ),
        "max_tool_calls": int(
            budget_ov.get("max_tool_calls", base.get("max_tool_calls", 3000))
        ),
        "max_triage_llm_calls": int(
            budget_ov.get("max_triage_llm_calls", base.get("max_triage_llm_calls", 200))
        ),
        "max_openalex_usd": float(
            budget_ov.get("max_openalex_usd", base.get("max_openalex_usd", 20.0))
        ),
        "max_arxiv_requests": int(
            budget_ov.get("max_arxiv_requests", base.get("max_arxiv_requests", 500))
        ),
    }

    raw_focus_ov = ov.get("focus") if ov.get("focus") not in (None, "", []) else scope_ov.get("focus")
    raw_watch_ov = (
        ov.get("watchlist")
        if ov.get("watchlist") not in (None, "", [])
        else scope_ov.get("watchlist")
    )
    final_focus = raw_focus_ov if raw_focus_ov not in (None, "", []) else focus
    final_watchlist = raw_watch_ov if raw_watch_ov not in (None, "", []) else watchlist

    request = SessionRequest(
        scholar=ScholarInput.model_validate(scholar_dict),
        scope=Scope.model_validate(scope_dict),
        budget=Budget.model_validate(budget_dict),
        focus=final_focus,
        watchlist=final_watchlist,
    )
    return request.model_dump(mode="json")


async def parse_prompt_to_request(
    prompt: str,
    *,
    config: AppConfig,
    defaults: Mapping[str, Any] | None = None,
    overrides: Mapping[str, Any] | None = None,
    use_llm: bool = True,
) -> SessionRequest:
    """Parse a natural-language prompt into a validated SessionRequest.

    Uses a fast single-turn LLM extractor only when the prompt is a multi-word
    natural-language request and the LLM is configured; always falls back to
    deterministic parsing on any error so starting a run never fails due to parsing.
    """
    heuristic = parse_prompt_heuristic(prompt, defaults=defaults, overrides=overrides)
    text = (prompt or "").strip()

    should_try_llm = (
        use_llm
        and len(text) >= 12
        and bool(config.llm.base_url.strip())
        and bool(config.llm.model.strip())
        and bool(config.llm.resolve_api_key())
        and not (isinstance(overrides, Mapping) and isinstance(overrides.get("scholar"), Mapping) and overrides["scholar"].get("name"))
    )
    if not should_try_llm:
        return SessionRequest.model_validate(heuristic)

    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=config.llm.resolve_api_key(),
            base_url=config.llm.base_url,
            timeout=12.0,
            max_retries=0,
        )
        completion = await client.chat.completions.create(
            model=config.llm.model,
            temperature=0.0,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "从用户输入中抽取学者调研参数，只输出严格 JSON 对象，不要解释：\n"
                        '{"name": "学者姓名或null", "orcid": "ORCID或null", '
                        '"affiliation": "英文或中文机构名或null", "aliases": ["英文名或别名"], '
                        '"year_from": 2015, "year_to": 2026, "max_works": 2, '
                        '"focus": ["关注方向"], "watchlist": ["关注学者或机构"], '
                        '"include_ecosystem": true}'
                    ),
                },
                {"role": "user", "content": text},
            ],
        )
        raw = completion.choices[0].message.content or ""
        parsed = parse_json_object(raw)
        if isinstance(parsed, dict):
            merged_ov = dict(overrides or {})
            scholar_ov = dict(merged_ov.get("scholar") or {})
            if parsed.get("name") and not scholar_ov.get("name"):
                scholar_ov["name"] = str(parsed["name"]).strip()
            if parsed.get("orcid") and not scholar_ov.get("orcid"):
                scholar_ov["orcid"] = str(parsed["orcid"]).strip()
            if parsed.get("affiliation") and not scholar_ov.get("affiliation"):
                scholar_ov["affiliation"] = str(parsed["affiliation"]).strip()
            if isinstance(parsed.get("aliases"), list) and not scholar_ov.get("aliases"):
                scholar_ov["aliases"] = [str(a).strip() for a in parsed["aliases"] if str(a).strip()]
            merged_ov["scholar"] = scholar_ov

            scope_ov = dict(merged_ov.get("scope") or {})
            for key in ("year_from", "year_to", "max_works"):
                if key.startswith("year_") and re.search(r"被引|施引|引用文献", text):
                    continue
                if parsed.get(key) is not None and key not in scope_ov:
                    try:
                        scope_ov[key] = int(parsed[key])
                    except (TypeError, ValueError):
                        pass
            if isinstance(parsed.get("include_ecosystem"), bool) and "include_ecosystem" not in scope_ov:
                scope_ov["include_ecosystem"] = parsed["include_ecosystem"]
            merged_ov["scope"] = scope_ov

            if isinstance(parsed.get("focus"), list) and not merged_ov.get("focus"):
                merged_ov["focus"] = [str(x).strip() for x in parsed["focus"] if str(x).strip()]
            if isinstance(parsed.get("watchlist"), list) and not merged_ov.get("watchlist"):
                merged_ov["watchlist"] = [str(x).strip() for x in parsed["watchlist"] if str(x).strip()]
            enriched = parse_prompt_heuristic(prompt, defaults=defaults, overrides=merged_ov)
            return SessionRequest.model_validate(enriched)
    except Exception:  # noqa: BLE001 - parser must always degrade gracefully
        pass
    return SessionRequest.model_validate(heuristic)


__all__ = ["parse_prompt_heuristic", "parse_prompt_to_request"]
