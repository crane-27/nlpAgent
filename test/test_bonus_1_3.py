"""Tests for Bonus Dimension 1 (open-source/community ecosystem impact)
and Bonus Dimension 3 upgrades (7-class intent metrics, Cohen's kappa,
blind teammate review, and offline session scorecard).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from eval.f5tts_grounding_v1.review_agreement import (
    export_blind_sheet,
    score_blind_agreement,
)
from eval.f5tts_grounding_v1.run_intent_eval import (
    INTENT_GOLD_PATH,
    format_intent_markdown,
    parse_intent_response,
)
from src.__main__ import _build_parser
from src.config import AppConfig
from src.core.budget import BudgetTracker
from src.core.models import Budget, Phase, Relation, ScholarInput, SessionRequest
from src.core.orchestrator import PhaseContext
from src.core.phases import EnrichingImpactPhase, FinalizingPhase
from src.eval_metrics import (
    ALL_RELATIONS,
    compute_cohens_kappa,
    evaluate_session_dir,
    format_session_scorecard_md,
    score_intent_predictions,
)
from src.mcp_tools.http import HttpClient, HttpResponse
from src.mcp_tools.runtime import Runtime, RuntimeConfig
from src.mcp_tools.schemas import AnalyzeOpenSourceImpactInput
from src.mcp_tools.search.ecosystem import (
    ECOSYSTEM_CAVEAT_ZH,
    EcosystemImpactAnalyzer,
    extract_method_name,
)

from helpers import FakeMCP, prepare_session

pytestmark = pytest.mark.anyio


class ScriptedTransport:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls: list[dict[str, Any]] = []

    async def request(
        self,
        method: str,
        url: str,
        *,
        params=None,
        headers=None,
        timeout_s: float = 30.0,
        stream: bool = False,
        max_bytes: int | None = None,
    ) -> HttpResponse:
        self.calls.append({"url": url, "params": dict(params or {}), "headers": dict(headers or {})})
        return self.handler(url, dict(params or {}), dict(headers or {}))


def _json_resp(payload: Any, *, url: str = "https://mock.test", status: int = 200) -> HttpResponse:
    return HttpResponse(
        status_code=status,
        headers={"content-type": "application/json"},
        content=json.dumps(payload).encode("utf-8"),
        url=url,
    )


# ---------------------------------------------------------------------------
# Bonus 1: Open-source, HuggingFace, and Hacker News ecosystem analyzer
# ---------------------------------------------------------------------------
def test_extract_method_name_from_titles() -> None:
    assert (
        extract_method_name(
            "F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching"
        )
        == "F5-TTS"
    )
    assert extract_method_name("Plain Title Without Colon", ["CustomMethod"]) == "CustomMethod"
    assert extract_method_name("A very long plain title without any colon separator") is None


async def test_ecosystem_analyzer_aggregates_github_hf_and_hn(tmp_path: Path) -> None:
    def handler(url: str, params: dict, headers: dict) -> HttpResponse:
        if "api.github.com/search/repositories" in url:
            return _json_resp(
                {
                    "items": [
                        {
                            "full_name": "SWivid/F5-TTS",
                            "html_url": "https://github.com/SWivid/F5-TTS",
                            "description": "Official F5-TTS implementation with Gradio demo",
                            "stargazers_count": 12500,
                            "forks_count": 1800,
                            "open_issues_count": 40,
                            "language": "Python",
                            "license": {"spdx_id": "MIT"},
                            "topics": ["tts", "gradio", "speech-synthesis"],
                            "pushed_at": "2026-10-01T00:00:00Z",
                            "fork": False,
                        },
                        {
                            "full_name": "community/ComfyUI-F5-TTS",
                            "html_url": "https://github.com/community/ComfyUI-F5-TTS",
                            "description": "ComfyUI node and ONNX inference wrapper for F5-TTS",
                            "stargazers_count": 420,
                            "forks_count": 55,
                            "open_issues_count": 5,
                            "language": "Python",
                            "license": {"spdx_id": "Apache-2.0"},
                            "topics": ["comfyui", "onnx"],
                            "pushed_at": "2026-11-01T00:00:00Z",
                            "fork": False,
                        },
                        {
                            "full_name": "noise/unrelated-repo",
                            "html_url": "https://github.com/noise/unrelated-repo",
                            "description": "Completely unrelated project",
                            "stargazers_count": 99999,
                            "forks_count": 1000,
                            "topics": [],
                            "fork": False,
                        },
                    ]
                },
                url=url,
            )
        if "huggingface.co/api/models" in url:
            return _json_resp(
                [
                    {
                        "id": "SWivid/F5-TTS",
                        "downloads": 850000,
                        "likes": 1200,
                        "pipeline_tag": "text-to-speech",
                        "tags": ["tts", "f5-tts"],
                        "lastModified": "2026-10-15T00:00:00Z",
                    },
                    {
                        "id": "community/F5-TTS-Japanese",
                        "downloads": 12000,
                        "likes": 85,
                        "pipeline_tag": "text-to-speech",
                        "tags": ["f5-tts"],
                    },
                ],
                url=url,
            )
        if "huggingface.co/api/datasets" in url:
            return _json_resp(
                [{"id": "community/F5-TTS-Eval", "downloads": 4300, "likes": 30, "tags": []}],
                url=url,
            )
        if "huggingface.co/api/spaces" in url:
            return _json_resp(
                [{"id": "mrfakename/E2-F5-TTS", "likes": 950, "sdk": "gradio", "tags": []}],
                url=url,
            )
        if "hn.algolia.com/api/v1/search" in url:
            return _json_resp(
                {
                    "hits": [
                        {
                            "objectID": "41999999",
                            "title": "Show HN: F5-TTS open-source flow matching TTS",
                            "url": "https://github.com/SWivid/F5-TTS",
                            "points": 312,
                            "num_comments": 94,
                            "created_at": "2025-10-12T10:00:00Z",
                        },
                        {
                            "objectID": "41000001",
                            "title": "Unrelated HN Story",
                            "url": "https://example.com/other",
                            "points": 500,
                            "num_comments": 200,
                        },
                    ]
                },
                url=url,
            )
        return _json_resp({}, url=url, status=404)

    runtime = Runtime(
        RuntimeConfig(runs_dir=tmp_path / "runs", cache_dir=tmp_path / "cache"),
        http=HttpClient(ScriptedTransport(handler)),
    )
    try:
        analyzer = EcosystemImpactAnalyzer(runtime)
        result = await analyzer.analyze(
            AnalyzeOpenSourceImpactInput(
                paper_title="F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching",
                paper_id="arxiv:2410.06885",
                scholar_name="陈谐",
            )
        )
        data = result.data
        assert data["method_name"] == "F5-TTS"
        assert data["github"]["primary_repo"]["full_name"] == "SWivid/F5-TTS"
        assert data["github"]["primary_repo"]["stars"] == 12500
        # Unrelated 99999-star repo must be filtered out
        assert data["github"]["matched_repo_count"] == 2
        assert data["github"]["downstream_repo_count"] == 0
        assert len(data["github"]["related_repos"]) == 1
        assert data["github"]["total_stars"] == 12920
        assert data["huggingface"]["models_count"] == 2
        assert data["huggingface"]["total_model_downloads"] == 862000
        assert data["huggingface"]["datasets_count"] == 1
        assert data["huggingface"]["spaces_count"] == 1
        assert len(data["community_discussions"]) == 1
        assert data["community_discussions"][0]["points"] == 312
        categories = {sig["category"] for sig in data["industrial_adoption_signals"]}
        assert {"inference_runtime", "workflow_plugin", "live_community_demo"} <= categories
        assert data["caveat"] == ECOSYSTEM_CAVEAT_ZH
        assert "SWivid/F5-TTS" in data["summary_zh"]
        assert "github" in data["verification_sources"]
        assert "huggingface" in data["verification_sources"]
        assert "hackernews" in data["verification_sources"]
    finally:
        runtime.close()


async def test_ecosystem_pipeline_writes_ecosystem_json_and_renders_html(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_eco1", phase=Phase.ENRICHING_IMPACT)
    citations = {
        "schema_version": "1.0",
        "session_id": store.session_id,
        "works": [
            {
                "target_paper_id": "arxiv:2410.06885",
                "target_title": "F5-TTS: A Fairytaler that Fakes Fluent Speech",
                "total": 1,
                "scanned": 1,
                "returned": 1,
                "deduped": 0,
                "collected": True,
                "candidates": [
                    {
                        "paper_id": "doi:10.1000/c1",
                        "selected": True,
                        "fulltext_checked": True,
                        "citing_paper": {
                            "paper_id": "doi:10.1000/c1",
                            "title": "Citing Paper",
                            "year": 2025,
                            "authors": [{"name": "Alice", "author_id": "openalex:A1"}],
                        },
                    }
                ],
            }
        ],
        "coverage": {"fulltexts_total": 1, "fulltexts_done": 1},
    }
    store.write_document("citations.json", citations)
    eco_response = {
        "ok": True,
        "data": {
            "paper_id": "arxiv:2410.06885",
            "paper_title": "F5-TTS: A Fairytaler that Fakes Fluent Speech",
            "method_name": "F5-TTS",
            "github": {
                "primary_repo": {
                    "full_name": "SWivid/F5-TTS",
                    "html_url": "https://github.com/SWivid/F5-TTS",
                    "stars": 12500,
                    "forks": 1800,
                },
                "downstream_repo_count": 3,
                "total_stars": 13000,
            },
            "huggingface": {
                "models_count": 5,
                "datasets_count": 1,
                "spaces_count": 2,
                "total_model_downloads": 900000,
            },
            "community_discussions": [{"title": "F5-TTS on HN", "points": 200}],
            "industrial_adoption_signals": [{"category": "workflow_plugin", "count": 2}],
            "summary_zh": "「F5-TTS」开源与社区生态观测：GitHub 主仓库获 12500 Stars。",
            "caveat": ECOSYSTEM_CAVEAT_ZH,
        },
    }
    mcp = FakeMCP(
        {
            "get_authors": lambda args: {
                "ok": True,
                "data": {
                    "authors": [
                        {
                            "author_id": "openalex:A1",
                            "name": "Alice",
                            "h_index": 35,
                            "cited_by_count": 6000,
                            "sources": ["openalex"],
                        }
                    ]
                },
            },
            "analyze_open_source_impact": lambda args: eco_response,
        }
    )
    request = SessionRequest(
        scholar=ScholarInput(name="陈谐"),
        scope={"include_ecosystem": True},
    )
    ctx = PhaseContext(
        store=store,
        request=request,
        status=store.read_status(),
        budget=BudgetTracker(Budget()),
        llm=None,  # type: ignore[arg-type]
        mcp=mcp,
        config=AppConfig(runs_dir=str(tmp_path / "runs")),
        citations=citations,
    )
    await EnrichingImpactPhase().run(ctx)

    eco_doc = store.read_document("ecosystem.json")
    assert len(eco_doc["works"]) == 1
    assert eco_doc["works"][0]["method_name"] == "F5-TTS"

    # Now finalize and verify report.html + evaluate_session_dir
    store.write_document(
        "evidence.json",
        {
            "session_id": store.session_id,
            "evidence": [
                {
                    "evidence_id": "E0001",
                    "status": "verified",
                    "target_paper_id": "arxiv:2410.06885",
                    "citing_paper_id": "doi:10.1000/c1",
                    "citing_title": "Citing Paper",
                    "year": 2025,
                    "claim_zh": "采用 F5-TTS 骨干",
                    "relations": ["method_use"],
                    "quote": "We use F5-TTS as backbone.",
                    "verification": "fulltext",
                    "locator": {"page": 3, "section": "Experiments"},
                    "source": {"url": "https://arxiv.org/pdf/2501.00001.pdf", "text_sha256": "sha256:abc"},
                    "author_assessment": {
                        "authors": [{"name": "Alice", "role": "corresponding", "h_index": 35}],
                        "coauthor_caveat": "共著提示",
                        "prestige_verifications": [
                            {
                                "name": "Alice",
                                "identity_match_confidence": "high",
                                "tool_ref": "tool_logs/1.json",
                                "verified_honors": [{"label": "ACL Fellow", "evidence_url": "https://www.wikidata.org/wiki/Q1"}],
                                "evidence_urls": ["https://www.wikidata.org/wiki/Q1"],
                            }
                        ],
                    },
                }
            ],
        },
    )
    store.write_document(
        "report.md",
        """# 1 调研范围与方法

说明 [E0001]

## 2 学者消歧与代表作

陈谐

## 3 逐篇被引分析

### 3.1 F5-TTS

#### 3.1.1 检索覆盖

#### 3.1.2 实质性正向

采用 F5-TTS 骨干 [E0001]

#### 3.1.3 背景/局限

#### 3.1.4 未核查

## 5 覆盖统计与限制

覆盖说明

## 6 证据表

[E0001]
""",
    )
    outcome = await FinalizingPhase().run(ctx)
    assert outcome.next_phase == Phase.COMPLETED
    html_doc = store.read_document("report.html")
    assert "开源与社区生态影响力" in html_doc
    assert "SWivid/F5-TTS" in html_doc

    scorecard = evaluate_session_dir(store.root)
    assert scorecard["report_audit"]["matrix_ok"] is True
    assert scorecard["report_audit"]["report_html_exists"] is True
    assert scorecard["grounding_faithfulness"]["verified_rate"] == 1.0
    assert scorecard["grounding_faithfulness"]["locator_completeness_rate"] == 1.0
    assert scorecard["restraint_and_dedup"]["unique_citing_papers_positive"] == 1
    assert scorecard["restraint_and_dedup"]["contradictory_relation_count"] == 0
    assert scorecard["prestige_and_roles"]["corresponding_author_captured_count"] == 1
    assert scorecard["prestige_and_roles"]["prestige_verified_count"] == 1
    assert scorecard["ecosystem"]["works_analyzed"] == 1
    assert scorecard["ecosystem"]["github_total_stars"] == 13000
    assert scorecard["ecosystem"]["hf_total_model_downloads"] == 900000
    md = format_session_scorecard_md(scorecard)
    assert "自动评测记分卡" in md
    assert "13000" in md


# ---------------------------------------------------------------------------
# Bonus 3: 7-class intent metrics, Cohen's kappa, blind review & benchmark GT
# ---------------------------------------------------------------------------
def test_intent_ground_truth_aligns_strictly_with_seven_relation_vocab() -> None:
    rows = [
        json.loads(line)
        for line in INTENT_GOLD_PATH.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    assert len(rows) == 12
    assert [r["sample_id"] for r in rows] == [f"F{i:02d}" for i in range(1, 13)]
    valid = set(ALL_RELATIONS)
    for row in rows:
        rels = set(row["relations"])
        assert rels and rels <= valid
        assert not ({"positive_evaluation", "limitation"} <= rels)
        if "unknown" in rels:
            assert len(rels) == 1


def test_score_intent_predictions_computes_f1_and_restraint_diagnostics() -> None:
    gold = [
        {"sample_id": "S1", "relations": ["method_use", "extension"]},
        {"sample_id": "S2", "relations": ["background"]},
        {"sample_id": "S3", "relations": ["data_reuse"]},
        {"sample_id": "S4", "relations": ["positive_evaluation"]},
    ]
    pred = [
        {"sample_id": "S1", "relations": ["method_use", "extension"]},
        # Restraint violation: background inflated to positive_evaluation
        {"sample_id": "S2", "relations": ["positive_evaluation"]},
        # Restraint violation: data_reuse confused as method_use
        {"sample_id": "S3", "relations": ["method_use"]},
        # Contradictory prediction
        {"sample_id": "S4", "relations": ["positive_evaluation", "limitation"]},
    ]
    metrics = score_intent_predictions(gold, pred)
    assert metrics["samples"] == 4
    assert metrics["exact_match_accuracy"] == 0.25
    assert metrics["restraint"]["background_inflated_to_positive"] == 1
    assert metrics["restraint"]["data_reuse_confused_as_method_use"] == 1
    assert metrics["restraint"]["contradictory_predictions"] == 1
    assert metrics["positive_binary"]["recall"] == 1.0
    md = format_intent_markdown({"fulltext": metrics})
    assert "Macro-F1" in md
    assert "背景误拔高为正面数" in md


def test_parse_intent_response_handles_json_and_invalid_text() -> None:
    ok = parse_intent_response(
        '{"relations": ["method_use", "extension"], "quote": "we use F5-TTS", "page": 3, "reason_zh": "采用并扩展"}'
    )
    assert ok["parse_error"] is False
    assert ok["relations"] == ["method_use", "extension"]
    bad = parse_intent_response("not json at all")
    assert bad["parse_error"] is True
    assert bad["relations"] == []


def test_cohens_kappa_and_blind_review_roundtrip(tmp_path: Path) -> None:
    perfect = compute_cohens_kappa(["supported", "contradicted", "supported"], ["supported", "contradicted", "supported"])
    assert perfect["kappa"] == 1.0
    assert perfect["disagreements"] == []

    partial = compute_cohens_kappa(
        ["supported", "contradicted", "supported", "contradicted"],
        ["supported", "contradicted", "contradicted", "contradicted"],
    )
    assert 0.0 < partial["kappa"] < 1.0
    assert len(partial["disagreements"]) == 1
    assert partial["disagreements"][0]["index"] == 2

    blind_csv = tmp_path / "blind.csv"
    exported = export_blind_sheet(blind_csv)
    assert exported == 24

    # Simulate a second teammate completing the blind review matching GT on 23/24 claims
    gt_rows = [
        json.loads(line)
        for line in (INTENT_GOLD_PATH.parent / "ground_truth.jsonl").read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    gt_verdicts = {cid: v for r in gt_rows for cid, v in r["judgments"].items()}
    intent_gt = {
        r["sample_id"]: ";".join(r["relations"])
        for r in [
            json.loads(line)
            for line in INTENT_GOLD_PATH.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
    }

    with blind_csv.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for idx, row in enumerate(rows):
        cid = row["claim_id"]
        verdict = gt_verdicts[cid]
        if idx == 0:
            verdict = "supported" if verdict == "contradicted" else "contradicted"
        row["reviewer_verdict"] = verdict
        row["reviewer_relations"] = intent_gt[row["sample_id"]]
    with blind_csv.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    agreement = score_blind_agreement(blind_csv)
    assert agreement["verdict_agreement"]["n"] == 24
    assert agreement["verdict_agreement"]["observed_agreement"] == round(23 / 24, 4)
    assert agreement["verdict_agreement"]["kappa"] > 0.9
    assert len(agreement["verdict_agreement"]["disagreements"]) == 1
    assert agreement["relation_agreement"]["exact_match_accuracy"] == 1.0


def test_cli_parses_ecosystem_and_evaluate_subcommands() -> None:
    parser = _build_parser()
    eco_args = parser.parse_args(["ecosystem", "--title", "F5-TTS: Speech", "--scholar", "陈谐"])
    assert eco_args.command == "ecosystem"
    assert eco_args.title == "F5-TTS: Speech"
    eval_args = parser.parse_args(["evaluate", "--session", "runs/ses_1", "--markdown", "out.md"])
    assert eval_args.command == "evaluate"
    assert eval_args.markdown == "out.md"
