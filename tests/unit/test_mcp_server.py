"""Honne MCP server (backend/mcp_server/): auth, tool list, and that every tool runs as the token's user
inside that user's permissions. DB reads and retrieval are faked; the HTTP + MCP layers are real."""

import json
from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException

from backend.auth.services import AuthError, SupabaseIdentity
from backend.knowledge.records import ChunkSnippet, DocumentHits
from backend.mcp_server import server as mcp_module

HEADERS = {"accept": "application/json, text/event-stream", "content-type": "application/json"}


@pytest.fixture
def honne(monkeypatch):
    user, workspace, doc = uuid4(), uuid4(), uuid4()
    searches = []

    def verify(token):
        if token != "good":
            raise AuthError("bad")
        return SupabaseIdentity(user_id=user, email=None)

    class Retrieval:
        async def search(self, user_id, query, *, scope):
            searches.append((user_id, query, scope))
            return [DocumentHits(doc, "release_notes_v4.2.md", None, (ChunkSnippet("Known issues", "invalid_app"),))]

    def visible(db, ws, uid):
        if ws != workspace:
            raise HTTPException(404, detail={"reason": "workspace_not_found"})
        return [{"id": str(doc), "title": "release_notes_v4.2.md", "url": None, "updated_at": "now"}]

    @contextmanager
    def no_db():
        yield None

    monkeypatch.setattr(mcp_module.SupabaseAuthService, "verify_token", staticmethod(verify))
    monkeypatch.setattr(mcp_module, "_session", no_db)
    monkeypatch.setattr(mcp_module, "workspaces_for", lambda db, uid: [{"id": str(workspace), "uid": str(uid)}])
    monkeypatch.setattr(mcp_module, "visible_document_rows", visible)
    monkeypatch.setattr(mcp_module, "agent_runtime", lambda *a: (_ for _ in ()).throw(
        mcp_module.ToolFailure("agent_not_found")))
    state = SimpleNamespace(knowledge=SimpleNamespace(service=Retrieval()))
    server = mcp_module.build_mcp_server(lambda: state)
    return SimpleNamespace(server=server, app=mcp_module.build_mcp_app(server), user=user, workspace=workspace,
                           doc=doc, searches=searches)


async def _rpc(honne, method, params=None, token="good"):
    headers = {**HEADERS, **({"authorization": f"Bearer {token}"} if token else {})}
    transport = httpx.ASGITransport(app=honne.app)
    async with honne.server.session_manager.run(), httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        return await c.post("/mcp", json=body, headers=headers)


async def _call(honne, name, **arguments):
    r = await _rpc(honne, "tools/call", {"name": name, "arguments": arguments})
    assert r.status_code == 200, r.text
    return r.json()["result"]


@pytest.mark.parametrize("token", [None, "forged"])
async def test_requires_a_valid_honne_token(honne, token):
    assert (await _rpc(honne, "tools/list", token=token)).status_code == 401


async def test_lists_the_honne_tools_as_read_only(honne):
    tools = (await _rpc(honne, "tools/list")).json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert names == {"list_workspaces", "list_documents", "search_knowledge", "find_documents", "read_document",
                     "list_agents", "ask_agent"}
    assert all(t["annotations"]["readOnlyHint"] for t in tools)


async def test_tools_run_as_the_token_user(honne):
    result = await _call(honne, "list_workspaces")
    assert result["structuredContent"]["result"] == [{"id": str(honne.workspace), "uid": str(honne.user)}]


async def test_search_is_scoped_to_documents_shared_with_the_user(honne):
    result = await _call(honne, "search_knowledge", workspace_id=str(honne.workspace), query="invalid_app")
    assert not result["isError"]
    hits = json.loads(result["content"][0]["text"])["results"]
    assert hits[0]["title"] == "release_notes_v4.2.md" and hits[0]["chunks"][0]["text"] == "invalid_app"
    user_id, query, scope = honne.searches[0]
    assert user_id == honne.user and query == "invalid_app"
    assert scope.workspace_id == honne.workspace and scope.document_ids == (honne.doc,)


async def test_other_workspace_is_refused_without_searching(honne):
    result = await _call(honne, "search_knowledge", workspace_id=str(uuid4()), query="ARR")
    assert result["isError"] and "workspace_not_found" in result["content"][0]["text"]
    assert honne.searches == []


async def test_unknown_or_forbidden_agent_is_refused(honne):
    result = await _call(honne, "ask_agent", workspace_id=str(honne.workspace), handle="salesanalyst",
                         message="What is Halden's ARR?")
    assert result["isError"] and "agent_not_found" in result["content"][0]["text"]
