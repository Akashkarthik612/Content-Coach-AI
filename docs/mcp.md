# Honne AI MCP server

Any MCP client (Claude Desktop, Claude Code, Cursor, an IDE, another company's agent) can connect to a Honne workspace
and use its shared knowledge and team agents. Each call runs as the signed-in Honne user, with the same checks as the
web app: workspace membership, source and document sharing, team access to agents, and each agent's own document scope.

Endpoint: `https://<backend>/mcp` (Streamable HTTP, stateless JSON). Auth: `Authorization: Bearer <Supabase access token>`.
Code: `backend/mcp_server/server.py`. Tests: `tests/unit/test_mcp_server.py`.

| Tool | What it does |
| --- | --- |
| `list_workspaces` | Workspaces you belong to and your role |
| `list_documents` | Synced documents shared with you in a workspace |
| `search_knowledge` | Semantic search over those documents (same tool the agents use) |
| `find_documents` | Find documents by title |
| `read_document` | Read a document's text, paged |
| `list_agents` | Team agents you are allowed to ask |
| `ask_agent` | Ask an agent (e.g. `enghelp`); it answers from its team's documents and cites sources. Preview mode: no Google Docs are created |

All tools are read-only. Refusals (`workspace_not_found`, `agent_not_found`, also when your team may not use that agent) come back as tool
errors; other failures return a generic error and never include document text.

## Connect a client

Claude Code:

```bash
claude mcp add --transport http honne https://<backend>/mcp --header "Authorization: Bearer $HONNE_TOKEN"
```

Cursor (`.cursor/mcp.json`) or any client that takes headers:

```json
{ "mcpServers": { "honne": { "url": "https://<backend>/mcp", "headers": { "Authorization": "Bearer <token>" } } } }
```

Then ask, for example: "In the L'Etoile workspace, ask @enghelp why Halden's gateway returns invalid_app."

## Limits

- Supabase access tokens expire after about an hour; reconnect with a fresh token. An OAuth sign-in flow
  (the server already publishes `/.well-known/oauth-protected-resource/mcp`) is the next step.
- Set `MCP_PUBLIC_URL` on the backend to its public base URL so the advertised resource URL is correct.
- Not exposed yet: writing to conversations, starting workflows, creating Google Docs.
