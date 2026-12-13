"""Honne AI as an MCP server: any MCP client can use a workspace's knowledge and agents.

Claude, Cursor, an IDE or another company's agent connects to `/mcp` with the
user's own Honne (Supabase) access token. Every tool runs as that user, through
the same permission checks as the web app:

- workspace membership for everything,
- source and document sharing for knowledge (visible_documents),
- team assignment for agents (require_agent_access), and each agent's own
  document scope when it answers.

Read-only on purpose: ask_agent runs in preview mode, so no Google document is
created and nothing is written to a conversation. Tool results never go to
LangSmith (tracing disabled), matching the workspace runtime.
"""

import asyncio
import json
import logging
from collections.abc import Callable
from contextlib import contextmanager
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from langchain_core.messages import HumanMessage
from langsmith import tracing_context
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from sqlalchemy import select
from starlette.applications import Starlette

from backend.ai.tools.access import sources_json
from backend.ai.tools.context import ToolContext
from backend.ai.tools.knowledge_tools import FIND, READ, SEARCH, build_knowledge_tools
from backend.auth.services import AuthError, SupabaseAuthService
from backend.core.config import settings
from backend.core.database import SessionLocal
from backend.knowledge.permissions import WorkspaceKnowledgeScope

logger = logging.getLogger(__name__)

INSTRUCTIONS = (
    "Honne AI is a shared AI workspace: a company's documents in one place, and team agents built on them. "
    "Start with list_workspaces, then search_knowledge or list_agents. Every answer is limited to what the "
    "signed-in user may see; an empty result can mean the document exists but is not shared with them."
)
READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


class ToolFailure(ToolError):
    """A refusal the client sees as the tool error (no access, unknown agent). Never carries document text;
    any other exception reaches the client only as a generic error."""


class SupabaseTokenVerifier:
    """The MCP bearer token is the user's normal Supabase access token."""

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            identity = await asyncio.to_thread(SupabaseAuthService.verify_token, token)
        except AuthError:
            return None
        return AccessToken(token=token, client_id="honne", scopes=[], subject=str(identity.user_id))


def current_user_id() -> UUID:
    token = get_access_token()
    if token is None or not token.subject:
        raise ToolFailure("not_authenticated")
    return UUID(token.subject)


@contextmanager
def _session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _reason(exc: HTTPException) -> str:
    detail = exc.detail
    return detail.get("reason", "forbidden") if isinstance(detail, dict) else str(detail)


async def _in_db(fn: Callable[..., Any], *args) -> Any:
    """Run a workspace-service function in a worker thread with its own session."""

    def work():
        with _session() as db:
            try:
                return fn(db, *args)
            except HTTPException as exc:
                raise ToolFailure(_reason(exc)) from None

    return await asyncio.to_thread(work)


# --- permission-checked reads (sync, run through _in_db; tests replace them) -------------------------


def workspaces_for(db, user_id: UUID) -> list[dict]:
    from backend.workspaces.models import Workspace, WorkspaceMember

    rows = db.execute(
        select(Workspace, WorkspaceMember)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user_id)
        .order_by(Workspace.created_at)
    )
    return [{"id": str(w.id), "name": w.name, "role": m.role} for w, m in rows]


def visible_document_rows(db, workspace_id: UUID, user_id: UUID) -> list[dict]:
    from backend.workspaces import service

    service.member(db, workspace_id, user_id)
    return [
        {"id": str(d.id), "title": d.title, "url": d.source_url, "updated_at": str(d.updated_at)}
        for d in service.visible_documents(db, workspace_id, user_id)
        if d.sync_status == "synced"
    ]


def usable_agents(db, workspace_id: UUID, user_id: UUID) -> list[dict]:
    from backend.agents.models import AgentConfiguration
    from backend.workspaces import service
    from backend.workspaces.models import Team

    service.member(db, workspace_id, user_id)
    teams = dict(db.execute(select(Team.id, Team.name).where(Team.workspace_id == workspace_id)).all())
    rows = db.scalars(
        select(AgentConfiguration).where(
            AgentConfiguration.workspace_id == workspace_id,
            AgentConfiguration.archived_at.is_(None),
            service.agent_access(user_id),
        ).order_by(AgentConfiguration.handle)
    )
    return [
        {
            "handle": a.handle,
            "name": a.name,
            "team": teams.get(a.team_id),
            "description": a.description,
            "responsibility": a.responsibility,
        }
        for a in rows
    ]


def agent_runtime(db, workspace_id: UUID, user_id: UUID, handle: str):
    """The saved agent's current version, checked for team access, as the workspace runtime builds it."""
    from backend.agents.models import AgentConfiguration
    from backend.workspaces.models import AgentVersion
    from backend.workspaces.runtime import configuration_context

    agent = db.scalar(
        select(AgentConfiguration).where(
            AgentConfiguration.workspace_id == workspace_id,
            AgentConfiguration.handle == handle.lstrip("@").lower(),
            AgentConfiguration.archived_at.is_(None),
        )
    )
    version = agent and db.scalar(
        select(AgentVersion.id).where(AgentVersion.agent_id == agent.id, AgentVersion.version == agent.version)
    )
    if not version:
        raise ToolFailure("agent_not_found")
    record, scope, tools, _allowed, _number = configuration_context(db, workspace_id, user_id, version)
    return record, scope, tools


# --- server ------------------------------------------------------------------------------------------


def build_mcp_server(get_state: Callable[[], Any]) -> MCPServer:
    """get_state() returns app.state at call time (knowledge services are built in the app lifespan)."""
    base = (settings.MCP_PUBLIC_URL or "http://localhost:8000").rstrip("/")
    mcp = MCPServer(
        name="honne-ai",
        title="Honne AI",
        instructions=INSTRUCTIONS,
        token_verifier=SupabaseTokenVerifier(),
        auth=AuthSettings(
            issuer_url=f"{settings.SUPABASE_URL or 'https://supabase.invalid'}/auth/v1",
            resource_server_url=f"{base}/mcp",
            validate_token_resource=False,  # Supabase tokens carry aud "authenticated", checked in verify_token
        ),
    )

    def knowledge_access():
        state = get_state()
        access = getattr(state, "agent_tools", None) or getattr(state, "knowledge", None)
        if access is None or getattr(access, "service", None) is None:
            raise ToolFailure("knowledge_tools_disabled")
        return access

    async def run_knowledge_tool(workspace_id: str, name: str, args: dict) -> dict:
        user_id, ws = current_user_id(), UUID(workspace_id)
        docs = await _in_db(visible_document_rows, ws, user_id)
        if not docs:
            return {"results": [], "note": "No synced documents are shared with you in this workspace."}
        ctx = ToolContext(
            user_id=user_id,
            agent="mcp",
            correlation_id=str(uuid4()),
            knowledge_scope=WorkspaceKnowledgeScope(ws, document_ids=tuple(UUID(d["id"]) for d in docs)),
            enabled_tools=(name,),
        )
        tool = next(t for t in build_knowledge_tools(ctx, knowledge_access().service) if t.name == name)
        with tracing_context(enabled=False):
            return json.loads(await tool.ainvoke(args))

    @mcp.tool(annotations=READ_ONLY)
    async def list_workspaces() -> list[dict]:
        """The Honne workspaces you belong to, with your role in each."""
        return await _in_db(workspaces_for, current_user_id())

    @mcp.tool(annotations=READ_ONLY)
    async def list_documents(workspace_id: str) -> list[dict]:
        """Synced documents shared with you in a workspace (title, id, link)."""
        return await _in_db(visible_document_rows, UUID(workspace_id), current_user_id())

    @mcp.tool(annotations=READ_ONLY)
    async def search_knowledge(workspace_id: str, query: str) -> dict:
        """Search the workspace's shared documents by meaning. Returns the most relevant passages, grouped by
        document, from documents you are allowed to read."""
        return await run_knowledge_tool(workspace_id, SEARCH, {"query": query})

    @mcp.tool(annotations=READ_ONLY)
    async def find_documents(workspace_id: str, title_query: str) -> dict:
        """Find documents by part of their title, e.g. 'release notes'. Returns ids for read_document."""
        return await run_knowledge_tool(workspace_id, FIND, {"title_query": title_query})

    @mcp.tool(annotations=READ_ONLY)
    async def read_document(workspace_id: str, document_id: str, offset: int = 0) -> dict:
        """Read a document's text from a character offset; follow next_offset for the rest."""
        return await run_knowledge_tool(workspace_id, READ, {"document_id": document_id, "offset": offset})

    @mcp.tool(annotations=READ_ONLY)
    async def list_agents(workspace_id: str) -> list[dict]:
        """The team agents you can ask in this workspace (handle, team, what each is responsible for)."""
        return await _in_db(usable_agents, UUID(workspace_id), current_user_id())

    @mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True))
    async def ask_agent(workspace_id: str, handle: str, message: str) -> dict:
        """Ask one of the workspace's team agents (e.g. 'enghelp'). It answers from its own team's documents and
        tools, as it would in Honne, and cites its sources. Preview mode: it creates no Google documents."""
        from backend.agents.runner import CustomAgentRunner
        from backend.workspaces.runtime import AGENT_TIMEOUT_S, PLATFORM_RULES

        if not message.strip() or len(message) > 4000:
            raise ToolFailure("message must be 1 to 4000 characters")
        user_id, ws = current_user_id(), UUID(workspace_id)
        record, scope, tools = await _in_db(agent_runtime, ws, user_id, handle)
        ctx = ToolContext(
            user_id=user_id, agent="custom", correlation_id=str(uuid4()),
            knowledge_scope=scope, enabled_tools=tools, preview=True,
        )
        with tracing_context(enabled=False):
            result = await asyncio.wait_for(
                CustomAgentRunner.run(record, [HumanMessage(message)], knowledge_access(), ctx,
                                      platform_rules=PLATFORM_RULES),
                AGENT_TIMEOUT_S,
            )
        logger.info("mcp.ask_agent handle=%s tool_calls=%d", record.handle, len(result.calls))
        return {
            "agent": f"@{record.handle}",
            **result.output.model_dump(),
            "sources": sources_json(result.sources),
            "steps": [{"tool": c.name, "ok": c.ok, "results": c.result_count} for c in result.calls],
        }

    return mcp


def build_mcp_app(server: MCPServer) -> Starlette:
    """Streamable HTTP at /mcp (plus /.well-known/oauth-protected-resource). Stateless JSON responses, so it
    works behind Render's proxy without sticky sessions. Bearer auth replaces DNS-rebinding protection."""
    return server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
