"""Cross-phase regression checks using local inputs only."""
import base64
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from helpers import FakeLLM, FakeMCP, build_completion, prepare_session
from src.config import AppConfig
from src.core.budget import BudgetTracker
from src.core.errors import InvalidArgument
from src.core.models import Budget, Phase, ScholarCandidate, Scope, SessionRequest
from src.core.orchestrator import PhaseContext
from src.core.phases import (
    CollectingCitationsPhase, SelectingWorksPhase, RecordingEvidencePhase, WritingReportPhase, FinalizingPhase,
    _classify_citation_independence, _selection_section, _unique_citing_stats,
)
from src.core.tool_loop import ToolLoop
from src.mcp_tools.contracts import ProviderResponse
from src.mcp_tools.evidence import locate_quote
from src.mcp_tools.ids import PaperGroups
from src.mcp_tools.parsers import GrobidParser, locator_at, normalize_text
from src.mcp_tools.report_rules import validate_report
from src.mcp_tools.search.ecosystem import EcosystemImpactAnalyzer
from src.verify import _verify_grounding, sha256_text
from src.mcp_tools.schemas import SearchScholarsInput, ListCitationsInput
from src.mcp_tools.search.citations import CitationServiceImpl
from src.mcp_tools.search.scholars import ScholarServiceImpl
from src.web.query_parser import parse_prompt_heuristic
from src.web.runner import extract_decisions

pytestmark = pytest.mark.anyio


def context(tmp_path, handlers, **options):
    store = prepare_session(tmp_path, phase=Phase.SELECTING_WORKS)
    req = SessionRequest(scholar={"name": "Ada"}, scope=options)
    return PhaseContext(store=store, request=req, status=store.read_status(),
                        budget=BudgetTracker(req.budget), llm=None,
                        mcp=FakeMCP(handlers), config=AppConfig(),
                        selected_scholar=ScholarCandidate(author_id="openalex:A1", name="Ada"),
                        citations={"works": [{"target_paper_id": "doi:10.1000/t"}]})


@pytest.mark.parametrize("lo,hi", [(None, None), (2023, None), (None, 2024), (2023, 2024)])
async def test_year_filters_are_independent(tmp_path, lo, hi):
    ctx = context(tmp_path, {"list_citations": {"ok": True, "data": {"citations": []}}},
                  year_from=1999, year_to=2010, citation_year_from=lo, citation_year_to=hi)
    await CollectingCitationsPhase().run(ctx)
    args = ctx.mcp.calls[0][1]
    assert args.get("year_from") == lo and args.get("year_to") == hi
    assert ("year_from" in args) == (lo is not None)
    assert ("year_to" in args) == (hi is not None)


def test_web_bounds():
    assert Scope(citation_year_from=" ", citation_year_to="").citation_year_from is None
    assert parse_prompt_heuristic("陈谐 2015-2020 代表作")["scope"]["citation_year_to"] is None
    scope = parse_prompt_heuristic("陈谐 2015-2020 代表作，被引检索年份 2022-2025")["scope"]
    assert (scope["year_from"], scope["year_to"]) == (2015, 2020)
    assert (scope["citation_year_from"], scope["citation_year_to"]) == (2022, 2025)
    with pytest.raises(ValidationError):
        Scope(citation_year_from=2025, citation_year_to=2023)


async def test_out_of_range_provider_rows_do_not_enter_cache():
    saved = []
    class Provider:
        async def list_citations(self, pid, **kwargs):
            return ProviderResponse({"citations": [
                {"citing_paper": {"paper_id": f"openalex:W{i}", "year": y}}
                for i, y in enumerate([2020, 2021, None, 2023])]}, "openalex")
    runtime = SimpleNamespace(cache=SimpleNamespace(put_citation_edge=lambda *a, **kw: saved.append(a[1])))
    result = await CitationServiceImpl(runtime, Provider()).list_citations(
        ListCitationsInput(paper_id="openalex:W12", year_from=2021, year_to=2022))
    assert result.data["scanned"] == 4
    assert saved == ["openalex:W1"]


async def test_recording_cannot_bypass_fulltext_budget(tmp_path):
    mcp = FakeMCP({"get_fulltext": {"ok": True, "data": {}}})
    loop = ToolLoop(store=prepare_session(tmp_path), config=AppConfig(), budget=BudgetTracker(Budget()),
                    llm=None, mcp=mcp, fulltext_ids={"openalex:W1"},
                    evidence_pairs={("openalex:W10", "openalex:W2")})
    for tool in ("get_fulltext", "search_within_paper"):
        assert not (await loop.call_tool_logged(tool, {"paper_id": "openalex:W2"}))["ok"]
    assert not (await loop.call_tool_logged("record_evidence", {
        "target_paper_id": "openalex:W10", "citing_paper_id": "openalex:W2",
        "verification": "fulltext"}))["ok"]
    assert not mcp.calls
    assert (await loop.call_tool_logged("get_fulltext", {"paper_id": "W1"}))["ok"]


async def test_actual_work_selection_and_fallback(tmp_path):
    works = [{"paper_id": f"openalex:W{i}", "title": f"Topic {i}", "year": 2020,
              "citation_count": i, "author_position": "first"} for i in (1, 2)]
    ctx = context(tmp_path, {"list_author_works": {"ok": True, "data": {"works": works}}},
                  max_works=1, work_author_role_policy="include_corresponding")
    ctx.llm = FakeLLM([build_completion(content='{"indices":[1],"reason":"方向更匹配"}')])
    await SelectingWorksPhase().run(ctx)
    assert ctx.citations["selection"]["paper_ids"] == ["openalex:W1"]
    assert "纳入所有署名角色" in _selection_section(ctx)
    ctx.request.budget.max_triage_llm_calls = 0
    await SelectingWorksPhase().run(ctx)
    assert ctx.citations["selection"]["paper_ids"] == ["openalex:W2"]


def test_versions_and_independence():
    items = [{"citing_title": "One paper", "citing_paper_id": pid, "status": "verified",
              "relations": ["method_use"], "verification": "fulltext"}
             for pid in ("arxiv:2401.12345v2", "doi:10.48550/arxiv.2401.12345", "doi:10.1234/pub")]
    assert _unique_citing_stats(items)["unique_citing_papers_positive"] == 1
    g = PaperGroups()
    assert g.key({"title": "Same", "paper_id": "arxiv:2401.12345", "authors": [{"name": "A"}]}) != g.key(
        {"title": "Same", "paper_id": "doi:10.1234/pub", "authors": [{"name": "B"}]})
    assert _classify_citation_independence({}, {}, {})["category"] == "unknown"


def test_relocate_and_reject_bibliography():
    body = "Intro\nWe use A.\nReferences\n[1] A, Title."
    loc = locate_quote(body, {"pages": [{"start": 0, "end": len(body), "page": 3}]},
                       "We use A.", {"page": 1, "section": "Imaginary"})
    assert loc["page"] == 3 and loc["char_start"] == 6
    assert loc.get("section") != "Imaginary"
    with pytest.raises(InvalidArgument):
        locate_quote(body, {}, "[1] A, Title.", {})


async def test_homepage_orcid():
    class Provider:
        s2_enabled = False
        async def search_authors(self, **kwargs):
            assert kwargs["orcid"] == "0000-0001-7423-617X"
            return ProviderResponse({"candidates": [{"author_id": "openalex:A1", "name": "Xie Chen",
                                      "orcid": kwargs["orcid"]}]}, "openalex")
    async def fetch(url, **kwargs):
        return b'<h1>Xie Chen</h1><a href="https://orcid.org/0000-0001-7423-617X">ORCID</a>', None
    svc = ScholarServiceImpl(SimpleNamespace(http=SimpleNamespace(get_bytes=fetch)), Provider())
    data = await svc.search_scholars(SearchScholarsInput(name="Xie Chen", homepage="https://lab.example/chen"))
    assert "homepage_orcid" in data.data["candidates"][0]["match"]["reasons"]


def test_no_fictitious_expansion():
    event = {"type": "tool_call", "ok": True, "tool": "search_within_paper",
             "response_summary": {"snippets": 1},
             "mcp_request": {"arguments": {"paper_id": "W1", "query": "A", "context_chars": 900}}}
    assert not extract_decisions([event, event, {**event, "ok": False}])


async def test_review_beyond_20_and_incomplete(tmp_path):
    ctx = context(tmp_path, {})
    items = [{"evidence_id": f"E{i:04}", "relations": ["method_use"], "status": "verified",
              "claim_zh": "原始主张", "quote": "text"} for i in range(21)]
    ctx.store.write_document("evidence.json", {"evidence": items})
    ctx.llm = FakeLLM([build_completion(content='{"reviews":[]}'), build_completion(content=
        '{"reviews":[{"evidence_id":"E0020","verdict":"downgrade","suggested_relations":["background"],"reason_zh":"仅背景提及"}]}')])
    await RecordingEvidencePhase()._run_skeptic_critic(ctx)
    saved = ctx.store.read_document("evidence.json")
    assert saved["critic_summary"]["unreviewed_count"] == 20
    assert saved["evidence"][0]["status"] == "needs_review"
    assert saved["evidence"][20]["claim_zh"] == "仅背景提及"
    assert saved["evidence"][20]["critic_review"]["original_claim_zh"] == "原始主张"


def test_tei_citation_targets():
    tei = b'<TEI><text><body><head>Methods</head><p>  See [1] and <ref type="bibr" target="#b1">[1]</ref>. </p></body></text></TEI>'
    config = SimpleNamespace(grobid_context_extraction=True)
    parsed = GrobidParser(SimpleNamespace(config=config))._parse_tei(tei)
    start = parsed.text.rindex("[1]")
    assert locator_at(parsed.text, parsed.index(), start, start + 3)["citation_targets"] == ["#b1"]
    assert "citation_targets" not in locator_at(parsed.text, parsed.index(), 0, start)
    config.grobid_context_extraction = False
    assert not GrobidParser(SimpleNamespace(config=config))._parse_tei(tei).citation_spans


def test_no_unreferenced_positive_block():
    body = "## 3 代表作\n#### 3.1.2 正向\n广泛使用。"
    assert any(i.reason == "positive_requires_citation" for i in validate_report(body, []).issues)
    assert all(i.reason != "positive_requires_citation" for i in validate_report(
        body.replace("广泛使用。", "本次未发现可核实的正向引用证据。"), []).issues)


async def test_zero_matches_generates_bounded_report(tmp_path):
    ctx = context(tmp_path, {"list_citations": {"ok": True, "data": {"citations": []}}},
                  citation_year_to=2000)
    ctx.citations["selection"] = dict(scanned=1, eligible=1, method="citation_count")
    await CollectingCitationsPhase().run(ctx)
    await RecordingEvidencePhase().run(ctx)
    await WritingReportPhase().run(ctx)
    report = ctx.store.read_document("report.md")
    assert "returned=0" in report and "上限为 2000" in report
    assert not validate_report(report, []).ok
    assert validate_report(report, [], empty_search=True).ok
    await FinalizingPhase().run(ctx)
    assert (ctx.store.root / "report.html").is_file()
    assert ctx.store.read_document("evidence.json")["evidence"] == []


async def test_github_distinguishes_mentions_and_dependencies():
    analyzer = EcosystemImpactAnalyzer(SimpleNamespace())
    async def http(url, **kwargs):
        if "/contents/" not in url:
            return {"items": [{"full_name": name, "stargazers_count": count,
                               "html_url": "https://github.com/" + name}
                              for count, name in enumerate(["other/AlphaTools", "use/AlphaTools", "main/AlphaTools"])]}
        if url.endswith("pyproject.toml"):
            return {}
        data = b"git+https://github.com/main/AlphaTools.git@v1" if "/use/" in url else b"# github.com/main/AlphaTools"
        return {"encoding": "base64", "content": base64.b64encode(data).decode()}
    analyzer._http_json = http
    data = await analyzer._query_github(query="AlphaTools", method_name="AlphaTools", paper_title="AlphaTools",
                                        extra_keywords=[], repo_url=None, limit=5, warnings=[], usage=[])
    assert data["downstream_repo_count"] == 1 and len(data["related_repos"]) == 2
    assert data["downstream_repos"][0]["dependency_url"].endswith("use/AlphaTools/blob/HEAD/requirements.txt")


def test_offline_audit_detects_wrong_page_and_tampering(tmp_path):
    quote = "We adopt the baseline."
    digest = sha256_text(quote)
    folder = tmp_path / "fulltexts"
    folder.mkdir()
    source = folder / (digest[7:] + ".txt")
    source.write_bytes(quote.encode())
    source.with_suffix(".index.json").write_text(json.dumps(
        {"pages": [{"start": 0, "end": len(quote), "page": 5}]}))
    item = {"source": {"text_sha256": digest}, "verification": "fulltext",
            "quote": quote, "quote_hash": sha256_text(normalize_text(quote)), "locator": {"page": 1}}
    (tmp_path / "evidence.json").write_text(json.dumps({"evidence": [item]}))
    errors = []
    _verify_grounding(tmp_path, errors, [], {}, tmp_path)
    assert errors[-1]["code"] == "PAGE_MISMATCH"
    source.write_bytes(b"modified")
    _verify_grounding(tmp_path, errors, [], {}, tmp_path)
    assert errors[-1]["code"] == "SOURCE_HASH_MISMATCH"
