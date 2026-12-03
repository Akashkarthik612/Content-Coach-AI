# Honne AI repository guide

Honne AI is a shared AI workspace for company knowledge and collaborative work. It also has personal content studios for LinkedIn, Reddit, and X. This repository is `Akashkarthik612/Content-Coach-AI`. Honne Careers has a separate repository, data model, and deployments.

## Where to work

| Area | Entry points |
| --- | --- |
| React app and home cards | `frontend/src/App.jsx`, `frontend/src/pages/HomeDashboardPage.jsx`, `frontend/src/pages/home/` |
| Workspace and team chat | `frontend/src/pages/DemoWorkspacePage.jsx`, `frontend/src/pages/demo/`, `frontend/src/api/workspaces.js` |
| FastAPI, authentication, settings and database | `backend/main.py`, `backend/auth/`, `backend/core/`, `backend/alembic/versions/` |
| Workspace chat, membership and agent versions | `backend/workspaces/{router,models,audiences,chat,service,runtime}.py` |
| Durable workflows and human review | `backend/workspaces/workflow.py`, `frontend/src/pages/demo/WorkflowPanel.jsx` |
| Source ingestion and retrieval | `backend/knowledge/`, especially `connectors/gdrive.py`, `pipeline.py`, `sync.py`, `permissions.py` |
| Custom agents, tools, and optional reports | `backend/agents/`, `backend/ai/tools/`, `backend/agent_tools/` |
| Platform studios and LinkedIn history | `backend/ai/independent_agents/`, `frontend/src/pages/home/useHomeChats.js` |

## Product model

- One workspace has members and teams. A personal workspace chat belongs to its creator. A cross-team chat has a home team plus explicitly selected audience teams. Workspace administrators manage teams but must belong to an audience team to read a cross-team thread. Old workspace-wide chats retain their original visibility and are listed under Workflows → Previous workspace conversations.
- Conversation history and execution state use PostgreSQL. A turn uses bounded, attributed history from its current conversation. Chat visibility applies to direct reads, sends, retries, background context, and generated report listings. Workspace team membership and chat audience membership are independent of workspace admin status.
- Workspace agents are versioned. A team assignment limits who can run an agent. Team members can intentionally share the resulting answer in a cross-team thread. Admins select indexed workspace sources and individual documents for each agent. The workspace document catalog follows its own source grants. The workspace-wide launch workflow uses workspace-wide specialists.
- Agent output previews render Markdown drafts and reports, bounded nonnegative bar data, and ordered process diagrams. Charts and diagrams have a text fallback if no valid structured data arrives. Google Docs generation is separate and uses the requesting employee’s connected account.
- Google Drive ingestion reuses unchanged chunks and vectors. Source authorization intersects current workspace membership, source/document sharing and agent configuration. Recheck grants at retrieval and runtime boundaries. Previously visible historical replies are retained.
- The LangGraph launch workflow pins versions, passes source-backed facts from Product to Marketing and Support, and persists checkpoints, review decisions and revisions. Background jobs have attempt fencing, timeouts, and explicit retry. They are not a durable external queue.
- Keep private content, prompts, tool results, source excerpts, OAuth tokens and private output out of tracing. Workspace execution already suppresses automatic LangSmith payload tracing and records sanitized events and usage locally. Adding LangSmith metadata tracing requires an explicitly sanitized collector. Never put credentials in documentation or tests.

## Develop and verify

- Use Python 3.12 and a supported Node release matching CI. Install `requirements.txt`, `requirements-test.txt`, and run `npm ci` in `frontend`.
- Start a disposable PostgreSQL with pgvector and use the example environment files. Run `alembic upgrade head`, `uvicorn backend.main:app --reload`, and `npm run dev` from `frontend`.
- Run `pytest` against a disposable local database named `honne_test` via `TEST_DATABASE_URL`. Tests truncate that database. Unit tests can run without it. Run `npm run build` and `npm run test:workspace` from `frontend`.
- The production frontend is on Vercel and the FastAPI backend is the `Content-Coach-AI` Render service. Both are linked to `main`. The Docker entrypoint runs Alembic before Uvicorn. Verify the backend deploy and frontend separately. After scoped chats exist, fix forward or roll back to a revision that enforces chat audiences. A binary from before audience checks can expose scoped data even if the migration is still present.
- Use synthetic demo data. Create separate Marketing and Sales teams, create a cross-team chat from Marketing for Sales, and verify access from a Sales-only account and denial from an unrelated workspace member. Demonstrate a current source and a real agent result before recording.

See `README.md` for setup, `docs/organizational-demo.md` for the original backend architecture, and `docs/agent-report-tools.md` for providers.
