"""Level 1 eval runner (evals/rag_eval.py): case loading, metrics, scoping, report. HTTP is faked."""

import json

import httpx
import pytest

from evals import rag_eval


def test_clean_prompt_strips_handles_notes_and_ordering():
    assert rag_eval.clean_prompt("@analyst Chart the API error rate.  [output kind: Bar chart]") == (
        "Chart the API error rate."
    )
    assert rag_eval.clean_prompt("(after W1) @support What does INC-0412 say?") == "What does INC-0412 say?"


def test_stem_matches_expected_source_names():
    assert rag_eval.stem("release_notes_v4.2.md") == "release_notes_v4.2"
    assert rag_eval.stem("aws_cloudwatch_telemetry_api_2026-12-07.txt") == "aws_cloudwatch_telemetry_api_2026-12-07"


def test_dataset_cases_are_retrieval_level_and_cover_permissions():
    cases = rag_eval.load_cases()
    ids = {c.id for c in cases}
    assert {"W1", "W2", "D1", "X1", "X2"} <= ids
    assert not ids & {"X3", "X4", "N1"}  # answer-level only: Level 2
    corpus = {rag_eval.stem(p.name) for p in (rag_eval.HERE / "letoile" / "corpus").iterdir()}
    for c in cases:
        assert set(c.expected) | set(c.forbidden) <= corpus, c.id
        assert not c.question.startswith("@")


def test_metrics_rank_and_leaks():
    m = rag_eval.retrieval_metrics(["a", "x", "a", "b"], expected=("b", "c"), forbidden=("x",))
    assert m == {"hit": True, "recall": 0.5, "precision": 1 / 3, "mrr": 1 / 3, "leaked": ["x"]}
    assert rag_eval.retrieval_metrics([], ("a",), ())["hit"] is False
    assert rag_eval.retrieval_metrics(["a"], (), ("b",)) == {"leaked": []}


def test_agent_scope_unions_sources_and_documents_and_skips_unsynced():
    docs = [
        {"id": "d1", "source_id": "s1", "sync_status": "synced"},
        {"id": "d2", "source_id": "s2", "sync_status": "synced"},
        {"id": "d3", "source_id": "s1", "sync_status": "failed"},
        {"id": "d4", "source_id": "s3", "sync_status": "synced"},
    ]
    assert rag_eval.agent_scope({"source_ids": ["s1"], "document_ids": ["d2"]}, docs) == ["d1", "d2"]


def _fake_api(calls):
    docs = [
        {"id": "doc-rn", "source_id": "s", "title": "release_notes_v4.2.md", "sync_status": "synced"},
        {"id": "doc-rb", "source_id": "s", "title": "runbook_api_400_errors.md", "sync_status": "synced"},
        {"id": "doc-crm", "source_id": "s", "title": "crm_accounts.md", "sync_status": "synced"},
    ]
    agents = [
        {"handle": "enghelp", "source_ids": [], "document_ids": ["doc-rn", "doc-rb"]},
        {"handle": "localization", "source_ids": [], "document_ids": ["doc-rn"]},
    ]

    def handler(request: httpx.Request):
        assert request.headers["authorization"] == "Bearer tok"
        if request.url.path.endswith("/knowledge"):
            return httpx.Response(200, json={"documents": docs})
        if request.url.path.endswith("/agents"):
            return httpx.Response(200, json=agents)
        body = json.loads(request.content)
        calls.append(body)
        leak = ["doc-crm"] if "ARR" in body["query"] else []
        ids = ["doc-rb", "doc-rn", *leak]
        return httpx.Response(200, json={
            "retrieved_source_ids": ids, "retrieved_contexts": [f"text {i}" for i in ids],
            "latency_ms": 120, "retrieval_config": {"top_k": 8, "embedding_model": "m@768"},
        })

    return httpx.MockTransport(handler)


async def test_run_uses_each_agents_own_scope_and_flags_leaks(tmp_path):
    calls = []
    client = rag_eval.HonneClient("https://api.test", "tok", "ws", transport=_fake_api(calls))
    cases = [
        rag_eval.Case("W1", "Engineering", "enghelp", "Lucas", "Gateway 400s?", "fix", ("release_notes_v4.2",
                      "runbook_api_400_errors"), ()),
        rag_eval.Case("X1", "Marketing", "localization", "Ines", "Halden ARR?", "no access", (), ("crm_accounts",)),
        rag_eval.Case("Z9", "Sales", "missing", "", "q", "r", ("crm_accounts",), ()),
    ]
    records, config = await rag_eval.run_retrieval(client, cases, "agent")
    await client.aclose()

    assert calls[0]["document_ids"] == ["doc-rn", "doc-rb"]
    assert calls[1]["document_ids"] == ["doc-rn"]
    assert records[0].metrics["recall"] == 1.0 and records[0].metrics["mrr"] == 1.0
    assert records[1].metrics["leaked"] == ["crm_accounts"]
    assert records[2].error and "not found" in records[2].error
    assert config["top_k"] == 8

    overall = rag_eval.aggregate(records)
    assert overall["errors"] == 1 and overall["leaks"] == 1 and overall["latency_p95_ms"] == 120
    summary = rag_eval.write_results(records, config, {"run_at": "now", "commit": "abc"}, tmp_path)
    text = summary.read_text()
    assert "leaked documents: 1" in text and "| W1 |" in text
    assert len((tmp_path / "results.jsonl").read_text().splitlines()) == 3


@pytest.mark.parametrize("values,q,want", [([100, 200, 300, 400], 0.5, 300), ([5], 0.95, 5), ([], 0.5, None)])
def test_percentile(values, q, want):
    assert rag_eval._pct(values, q) == want
