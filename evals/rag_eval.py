"""Level 1 eval: Honne AI retrieval on the L'Etoile launch-incident dataset.

L'Etoile is a fictional industrial-IoT company in the middle of a bad product
launch (v4.2 broke a customer's gateway). Five teams work the incident with
their own agents, each allowed to read only its team's documents. This eval
asks: for every question an employee puts to their team's agent, does Honne's
retrieval bring back the right documents, never documents outside that agent's
permissions, and how fast?

It calls the deployed API, so the numbers are the production code path: the
same search_knowledge tool, embeddings, pgvector index and permission scope the
agents use (backend/workspaces/evaluation.py). Nothing is faked or replayed.

Metrics per case
  hit          at least one expected document retrieved
  recall       share of expected documents retrieved
  precision    share of retrieved documents that were expected
  mrr          1 / rank of the first expected document
  leaked       forbidden documents retrieved (must be 0; permissions test)
  latency_ms   server-side retrieval time; wall_ms adds network
  Ragas (--ragas): context_precision and context_recall, judged by an LLM
  against the case's reference facts.

Prerequisites: the L'Etoile workspace is built (evals/README.md), its UUID is
in RAG_EVALUATION_WORKSPACE_IDS on the server, and you are a workspace admin.

    export HONNE_TOKEN=<Supabase access token>
    python -m evals.rag_eval --api https://<backend> --workspace <uuid>
    python -m evals.rag_eval --api ... --workspace ... --ragas   # + LLM-judged scores
"""

import argparse
import asyncio
import json
import os
import re
import statistics
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import httpx

HERE = Path(__file__).parent
CASES = HERE / "letoile" / "cases.jsonl"
RESULTS = HERE / "results"

# Gemini's OpenAI-compatible endpoint, so Ragas can use the key the app already has.
GEMINI_OPENAI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


@dataclass(frozen=True)
class Case:
    id: str
    team: str
    agent: str
    employee: str
    question: str
    reference: str
    expected: tuple[str, ...]
    forbidden: tuple[str, ...]


@dataclass
class Record:
    case: Case
    scope_documents: int = 0
    retrieved: list[str] = field(default_factory=list)  # document stems, rank order
    contexts: list[str] = field(default_factory=list)
    latency_ms: float | None = None
    wall_ms: float | None = None
    metrics: dict = field(default_factory=dict)
    error: str | None = None


def clean_prompt(prompt: str) -> str:
    """What the employee asks, without the @handle, run notes or ordering hints."""
    text = re.sub(r"\[[^\]]*\]", " ", prompt)
    text = re.sub(r"^\s*\([^)]*\)", " ", text)
    text = re.sub(r"(?<!\w)@\w+('s)?\s*", lambda m: "" if not m.group(1) else "the engineer's ", text)
    return re.sub(r"\s+", " ", text).strip()


def stem(title: str) -> str:
    """'release_notes_v4.2.md' -> 'release_notes_v4.2'; matches expected_sources."""
    return re.sub(r"\.(md|txt|pdf|docx?)$", "", title.strip(), flags=re.IGNORECASE).lower()


def load_cases(path: Path = CASES) -> list[Case]:
    """Retrieval-level cases only: those with documents that must or must not come back.

    Answer-level checks (declines, web search, missing tools) are Level 2.
    """
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        expected = tuple(stem(s) for s in d.get("expected_sources", []))
        forbidden = tuple(stem(s) for s in d.get("forbidden_sources", []))
        if not expected and not forbidden:
            continue
        cases.append(
            Case(
                id=d["id"],
                team=d["team"],
                agent=d["agent"].lower(),
                employee=d.get("employee", ""),
                question=clean_prompt(d["prompt"]),
                reference="; ".join(d.get("must_include", [])),
                expected=expected,
                forbidden=forbidden,
            )
        )
    return cases


def ranked_unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def retrieval_metrics(retrieved: list[str], expected: tuple[str, ...], forbidden: tuple[str, ...]) -> dict:
    docs = ranked_unique(retrieved)
    leaked = sorted(set(docs) & set(forbidden))
    if not expected:
        return {"leaked": leaked}
    found = [d for d in docs if d in expected]
    first = next((i for i, d in enumerate(docs, 1) if d in expected), None)
    return {
        "hit": bool(found),
        "recall": len(set(found)) / len(set(expected)),
        "precision": len(found) / len(docs) if docs else 0.0,
        "mrr": 1 / first if first else 0.0,
        "leaked": leaked,
    }


def agent_scope(agent: dict, documents: list[dict]) -> list[str]:
    """The synced documents an agent may read: its selected sources plus selected documents."""
    sources = {str(s) for s in agent.get("source_ids") or []}
    picked = {str(d) for d in agent.get("document_ids") or []}
    return [
        str(d["id"])
        for d in documents
        if d.get("sync_status") == "synced" and (str(d["id"]) in picked or str(d.get("source_id")) in sources)
    ]


class HonneClient:
    def __init__(self, api: str, token: str, workspace: str, transport: httpx.AsyncBaseTransport | None = None):
        self.workspace = workspace
        self.http = httpx.AsyncClient(
            base_url=api.rstrip("/") + "/api/workspaces",
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx.Timeout(60, connect=10),
            transport=transport,
        )

    async def _get(self, path: str):
        r = await self.http.get(f"/{self.workspace}{path}")
        r.raise_for_status()
        return r.json()

    async def documents(self) -> list[dict]:
        return (await self._get("/knowledge"))["documents"]

    async def agents(self) -> list[dict]:
        return await self._get("/agents")

    async def retrieve(self, query: str, document_ids: list[str]) -> tuple[dict, float]:
        start = time.monotonic()
        r = await self.http.post(
            f"/{self.workspace}/evaluation/retrieve", json={"query": query, "document_ids": document_ids}
        )
        wall = (time.monotonic() - start) * 1000
        if r.status_code >= 400:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        return r.json(), wall

    async def aclose(self):
        await self.http.aclose()


async def run_retrieval(client: HonneClient, cases: list[Case], scope: str) -> tuple[list[Record], dict]:
    documents = await client.documents()
    titles = {str(d["id"]): stem(d["title"]) for d in documents}
    agents = {a["handle"].lower(): a for a in await client.agents()}
    every = [str(d["id"]) for d in documents if d.get("sync_status") == "synced"]
    config: dict = {"scope": scope, "documents_synced": len(every)}

    records = []
    for case in cases:
        rec = Record(case)
        try:
            if scope == "agent":
                if case.agent not in agents:
                    raise RuntimeError(f"agent @{case.agent} not found in workspace")
                ids = agent_scope(agents[case.agent], documents)
            else:
                ids = every
            if not ids:
                raise RuntimeError(f"@{case.agent} has no synced documents in scope")
            rec.scope_documents = len(ids)
            payload, rec.wall_ms = await client.retrieve(case.question, ids)
            rec.retrieved = [titles.get(i, i) for i in payload["retrieved_source_ids"]]
            rec.contexts = payload["retrieved_contexts"]
            rec.latency_ms = payload.get("latency_ms")
            config.update(payload.get("retrieval_config", {}))
            rec.metrics = retrieval_metrics(rec.retrieved, case.expected, case.forbidden)
        except Exception as exc:  # noqa: BLE001 - every failure becomes an ERROR row, never a skip
            rec.error = f"{type(exc).__name__}: {exc}"
        print(_line(rec), flush=True)
        records.append(rec)
    return records, config


def make_judge(model: str, base_url: str, api_key: str):
    """Ragas LLM over any OpenAI-compatible endpoint (Gemini by default)."""
    from openai import AsyncOpenAI
    from ragas.llms import llm_factory

    return llm_factory(model, provider="openai", client=AsyncOpenAI(api_key=api_key, base_url=base_url))


async def add_ragas_scores(records: list[Record], llm) -> None:
    from ragas.metrics.collections import ContextPrecision, ContextRecall

    precision, recall = ContextPrecision(llm=llm), ContextRecall(llm=llm)
    for rec in records:
        if rec.error or not rec.case.expected or not rec.contexts:
            continue
        args = {"user_input": rec.case.question, "reference": rec.case.reference, "retrieved_contexts": rec.contexts}
        try:
            rec.metrics["context_precision"] = float((await precision.ascore(**args)).value)
            rec.metrics["context_recall"] = float((await recall.ascore(**args)).value)
        except Exception as exc:  # noqa: BLE001 - a judge failure is recorded, the run goes on
            rec.metrics["ragas_error"] = f"{type(exc).__name__}: {exc}"[:200]
        print(f"  ragas {rec.case.id:4} {rec.metrics.get('context_precision', '-')!s:6} "
              f"{rec.metrics.get('context_recall', '-')!s:6}", flush=True)


def _mean(values: list[float]) -> float | None:
    return round(statistics.fmean(values), 3) if values else None


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))], 1)


def aggregate(records: list[Record]) -> dict:
    ok = [r for r in records if not r.error]
    scored = [r for r in ok if r.case.expected]
    perms = [r for r in ok if r.case.forbidden]

    def m(key):
        return [r.metrics[key] for r in scored if key in r.metrics]

    lat = [r.latency_ms for r in ok if r.latency_ms is not None]
    return {
        "cases": len(records),
        "errors": len(records) - len(ok),
        "hit_rate": _mean([float(v) for v in m("hit")]),
        "recall": _mean(m("recall")),
        "precision": _mean(m("precision")),
        "mrr": _mean(m("mrr")),
        "context_precision": _mean(m("context_precision")),
        "context_recall": _mean(m("context_recall")),
        "permission_checks": len(perms),
        "leaks": sum(len(r.metrics.get("leaked", [])) for r in ok),
        "latency_p50_ms": _pct(lat, 0.5),
        "latency_p95_ms": _pct(lat, 0.95),
    }


def _fmt(v) -> str:
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def _line(rec: Record) -> str:
    if rec.error:
        return f"{rec.case.id:4} ERROR {rec.error}"
    mx = rec.metrics
    return (f"{rec.case.id:4} @{rec.case.agent:13} hit={_fmt(mx.get('hit')):3} recall={_fmt(mx.get('recall'))} "
            f"mrr={_fmt(mx.get('mrr'))} leaked={len(mx.get('leaked', []))} {_fmt(rec.latency_ms)} ms")


def render_summary(records: list[Record], config: dict, meta: dict) -> str:
    overall = aggregate(records)
    teams = sorted({r.case.team for r in records})
    head = "| {} | Cases | Hit rate | Recall | Precision | MRR | Ctx precision | Ctx recall | p50 ms | p95 ms |"
    sep = "| --- " * 10 + "|"

    def row(label, rs):
        a = aggregate(rs)
        cells = [a["hit_rate"], a["recall"], a["precision"], a["mrr"], a["context_precision"],
                 a["context_recall"], a["latency_p50_ms"], a["latency_p95_ms"]]
        return f"| {label} | {a['cases']} | " + " | ".join(_fmt(c) for c in cells) + " |"

    lines = [
        "# Honne AI Level 1 eval: retrieval on the L'Etoile launch incident",
        "",
        f"Run {meta['run_at']} · commit `{meta['commit']}` · scope `{config.get('scope')}` · "
        f"top_k {config.get('top_k', '-')} · embeddings `{config.get('embedding_model', '-')}`"
        + (f" · judge `{meta['judge']}`" if meta.get("judge") else ""),
        "",
        (
            f"**{overall['cases']} cases, {overall['errors']} errors. Permission checks: "
            f"{overall['permission_checks']}, leaked documents: {overall['leaks']}.**"
        ),
        "",
        head.format("Team"),
        sep,
        *[row(t, [r for r in records if r.case.team == t]) for t in teams],
        row("**All**", records),
        "",
        "## Per case",
        "",
        "| Case | Team | Agent | Question | Expected | Retrieved (rank order) | Hit | Recall | MRR | Leaked | ms |",
        "| --- " * 11 + "|",
    ]
    for r in records:
        mx = r.metrics
        retrieved = ", ".join(ranked_unique(r.retrieved)) if not r.error else f"ERROR {r.error}"
        lines.append(
            f"| {r.case.id} | {r.case.team} | @{r.case.agent} | {r.case.question[:90]} | "
            f"{', '.join(r.case.expected) or '-'} | {retrieved} | {_fmt(mx.get('hit'))} | "
            f"{_fmt(mx.get('recall'))} | {_fmt(mx.get('mrr'))} | {', '.join(mx.get('leaked', [])) or '0'} | "
            f"{_fmt(r.latency_ms)} |"
        )
    return "\n".join(lines) + "\n"


def write_results(records: list[Record], config: dict, meta: dict, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8") as f:
        for r in records:
            row = {**asdict(r.case), **{k: v for k, v in asdict(r).items() if k != "case"}}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out / "summary.json").write_text(
        json.dumps({"meta": meta, "config": config, "overall": aggregate(records)}, indent=2), encoding="utf-8"
    )
    (out / "summary.md").write_text(render_summary(records, config, meta), encoding="utf-8")
    return out / "summary.md"


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


async def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--api", required=True, help="backend base URL, e.g. https://content-coach-ai.onrender.com")
    p.add_argument("--workspace", required=True, help="L'Etoile workspace UUID")
    p.add_argument("--token", default=os.environ.get("HONNE_TOKEN"), help="Supabase access token (or HONNE_TOKEN)")
    p.add_argument("--scope", choices=("agent", "all"), default="agent",
                   help="agent: each agent's own documents (default); all: every synced document")
    p.add_argument("--only", help="comma-separated case ids, e.g. W1,W2")
    p.add_argument("--label", default="", help="run name suffix, e.g. baseline or hybrid")
    p.add_argument("--ragas", action="store_true", help="add Ragas context precision/recall (LLM judge)")
    p.add_argument("--judge-model", default=os.environ.get("RAGAS_JUDGE_MODEL", "gemini-3.5-flash"))
    p.add_argument("--judge-base-url", default=os.environ.get("RAGAS_JUDGE_BASE_URL", GEMINI_OPENAI_URL))
    args = p.parse_args(argv)
    if not args.token:
        p.error("pass --token or set HONNE_TOKEN")

    cases = load_cases()
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c.id in wanted]
    client = HonneClient(args.api, args.token, args.workspace)
    try:
        records, config = await run_retrieval(client, cases, args.scope)
    finally:
        await client.aclose()

    meta = {"run_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"), "commit": _commit(), "label": args.label}
    if args.ragas:
        key = os.environ.get("RAGAS_JUDGE_API_KEY") or os.environ.get("LANGCHAIN_API_KEY_GEMINI")
        if not key:
            p.error("--ragas needs RAGAS_JUDGE_API_KEY or LANGCHAIN_API_KEY_GEMINI")
        meta["judge"] = args.judge_model
        await add_ragas_scores(records, make_judge(args.judge_model, args.judge_base_url, key))

    name = datetime.now(UTC).strftime("%Y%m%d-%H%M") + (f"-{args.label}" if args.label else "")
    summary = write_results(records, config, meta, RESULTS / name)
    overall = aggregate(records)
    print(f"\n{json.dumps(overall)}\n-> {summary}")
    return 1 if overall["errors"] or overall["leaks"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
