# Honne AI evals

Honne AI is tested on one realistic scenario instead of toy questions.

**L'Etoile** is a fictional industrial-IoT company (HQ in Lyon, offices in Munich and Dubai). Release v4.2 has just
broken Halden Maschinenbau's gateway. The incident hits all five teams at once: Support triages tickets, Engineering
finds the cause in the logs and runbooks, Sales prepares a renewal call with an unhappy customer, Marketing writes the
customer update, and Data reports on the damage. Each team has its own Honne agent, which can read only that team's
documents. People and agents work the incident together in one cross-team thread.

The dataset is synthetic, so it can be published: [`letoile/corpus/`](letoile/corpus) (29 documents: AWS CloudWatch
logs, release notes, runbooks, tickets, emails, CRM, sales and finance reports) and
[`letoile/cases.jsonl`](letoile/cases.jsonl) (26 cases: employee, agent, prompt, facts the answer must contain and must
not contain, documents that must be used, documents that must never be used).

## Levels

| Level | Question | Runner | Status |
| --- | --- | --- | --- |
| 1 | Does retrieval find the right documents, respect each agent's permissions, and do it fast? | `evals/rag_eval.py` | Built |
| 2 | Is each agent's answer correct, faithful to its sources, and does it decline when it should? | - | Next |
| 3 | Do people and agents solve the incident together in one thread (handoffs, review)? | - | Later |

## Level 1: retrieval

The runner calls the deployed backend's opt-in evaluation endpoint, which runs the agents' own `search_knowledge` tool
with each agent's real document scope. Nothing is replayed or substituted.

| Metric | Meaning |
| --- | --- |
| Hit rate | At least one expected document retrieved |
| Recall / precision | Share of expected documents retrieved / share of retrieved documents that were expected |
| MRR | 1 / rank of the first expected document |
| Leaks | Documents retrieved that the agent must never see (X1: Marketing asks for Sales' ARR; X2: Support asks for an Engineering postmortem). Must be 0. |
| p50 / p95 latency | Server-side retrieval time |
| Ragas context precision / recall | LLM judge: are the retrieved passages relevant, and do they contain the reference facts? (`--ragas`) |

### Run it

1. Build the L'Etoile workspace: upload `letoile/corpus/` to a Google Drive folder, connect and sync it, create the five
   teams and agents with their documents.
2. On the backend, set `RAG_EVALUATION_WORKSPACE_IDS=<workspace uuid>` (disabled for every other workspace).
3. Sign in as the workspace admin and copy your Supabase access token.

```bash
pip install -r requirements-eval.txt
export HONNE_TOKEN=<access token>
python -m evals.rag_eval --api https://<backend> --workspace <uuid> --label baseline
# with Ragas, judged by Gemini through its OpenAI-compatible endpoint:
export LANGCHAIN_API_KEY_GEMINI=<key>        # or RAGAS_JUDGE_API_KEY (+ RAGAS_JUDGE_BASE_URL for another provider)
python -m evals.rag_eval --api https://<backend> --workspace <uuid> --ragas --label baseline
```

Each run writes `evals/results/<time>-<label>/`: `summary.md` (per-team and per-case tables), `summary.json`,
`results.jsonl` (every retrieved document and passage). The exit code is 1 if any case errored or any document leaked.
`--scope all` searches every synced document, ignoring agent permissions, to compare against the agent-scoped run.
