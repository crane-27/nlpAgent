"""Regression tests for the paired ZIP experiment."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from eval.zip_ablation.verify import check_rows
from eval.zip_ablation.compare import paired_counts
from src.core.errors import InvalidArgument
from src.core.models import Scope, SessionRequest
from src.core.phases import RecordingEvidencePhase
from src.mcp_tools.report_rules import POSITIVE_RELATIONS
from src.utils import sha256_text


def _request():
    return SessionRequest(scholar={"name": "Test"}, evidence_harness="abstract",
                          scope=Scope(max_fulltexts=0, max_fulltext_downloads=0))


@pytest.mark.anyio
async def test_abstract_uses_all_matched_candidates_in_same_size_batches():
    ctx = SimpleNamespace(request=_request())
    agent = RecordingEvidencePhase()
    agent._record_batch = AsyncMock()
    candidates = [{"target_paper_id": "openalex:W1", "fulltext_allowed": False, "abstract": str(i)}
                  for i in range(17)]
    await agent._record_candidates(ctx, candidates)
    batches = [a.args[1] for a in agent._record_batch.await_args_list]
    assert [len(b) for b in batches] == [8, 8, 1]
    assert sum(batches, []) == candidates
    candidates[0]["fulltext_allowed"] = True
    with pytest.raises(InvalidArgument):
        await agent._record_candidates(ctx, candidates)


@pytest.mark.anyio
async def test_abstract_hides_fulltext_tools(monkeypatch):
    call = AsyncMock()
    monkeypatch.setattr("src.core.phases.ToolLoop.run", call)
    ctx = SimpleNamespace(request=_request(), store=SimpleNamespace(session_id="ses_example"),
                          state={}, llm=None, mcp=None, budget=None, config=None)
    await RecordingEvidencePhase()._record_batch(ctx, [
        dict(target_paper_id="openalex:W1", citing_paper_id="openalex:W2",
             abstract="A sample abstract", fulltext_allowed=False)])
    args = call.await_args.kwargs
    assert not {"get_fulltext", "search_within_paper"} & args["allowed_tools"]
    assert "A sample abstract" in args["user_prompt"]
    assert "get_fulltext" in RecordingEvidencePhase.allowed_tools


def test_source_hash_must_belong_to_citing_paper_and_data_reuse_is_not_positive():
    assert "data_reuse" not in POSITIVE_RELATIONS
    a, b = "openalex:W1", "openalex:W2"
    index = {"citations": {a: [{"citing_paper": {"paper_id": b}}]},
             "fulltext_hashes": {b: sha256_text("right source")}}
    row = dict(evidence_id="E0001", target_paper_id=a, citing_paper_id=b,
               verification="fulltext", source={"text_sha256": sha256_text("wrong source")})
    assert check_rows(index, [row])
    row["source"]["text_sha256"] = index["fulltext_hashes"][b]
    assert check_rows(index, [row]) == []
    row["target_paper_id"] = "openalex:W3"
    assert check_rows(index, [row])


def test_pairwise_comparison_keeps_missing_and_unverified_separate():
    rows = [
        {"full": "method_use", "generic": "missing"},
        {"full": "no_verified_fulltext", "generic": "extension"},
        {"full": "method_use|background", "generic": "positive_evaluation"},
        {"full": "data_reuse", "generic": "background"},
    ]
    counts = paired_counts(rows, "full", "generic")
    assert counts["registered"]["n"] == 3
    assert counts["registered"]["positive_right_only"] == 1
    assert counts["both_verified"] == dict(n=2, positive_both=1, positive_left_only=0,
                                           positive_right_only=0, positive_neither=1)
