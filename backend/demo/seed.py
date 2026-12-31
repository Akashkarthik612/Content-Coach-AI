"""Load L'Etoile through the same ingestion and agent code the product uses.

Safe to run on every start: unchanged documents are not embedded again, and a
company that already exists is left alone, so edits made in the UI survive.
"""

import logging

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.ai.tools.registry import KNOWLEDGE_TOOLS
from backend.auth.models import User
from backend.demo import company
from backend.knowledge.embedder import Embedder
from backend.knowledge.pipeline import IngestionPipeline
from backend.knowledge.records import FetchedDocument, FileMeta
from backend.knowledge.repository import KnowledgeRepository
from backend.workspaces.models import (
    Conversation,
    ConversationTeam,
    Team,
    TeamMember,
    Workspace,
    WorkspaceMember,
    WorkspaceSource,
)
from backend.workspaces.schemas import AgentIn
from backend.workspaces.service import save_agent

logger = logging.getLogger(__name__)


async def seed(db: Session, embedder: Embedder) -> None:
    admin = next(p for p in company.PEOPLE if p.role == "admin")
    db.execute(
        insert(User)
        .values(
            [{"id": p.id, "username": p.name, "email": f"{p.key}@letoile.example"} for p in company.PEOPLE]
        )
        .on_conflict_do_nothing()
    )
    db.commit()

    source = KnowledgeRepository.create_source(
        db, admin.id, "upload", "letoile-demo", "L'Etoile documents", {}
    )
    pipeline = IngestionPipeline(KnowledgeRepository, embedder)
    paths = company.document_paths()
    for number, path in enumerate(paths, 1):
        markdown = path.suffix == ".md"
        meta = FileMeta(
            external_id=company.external_id(path),
            title=path.stem,
            mime_type="text/markdown" if markdown else "text/plain",
        )
        document = FetchedDocument(meta, path.read_text(encoding="utf-8"), "markdown" if markdown else "plain")
        result = await pipeline.ingest(db, admin.id, source.id, document)
        if result.status == "failed":
            raise RuntimeError(f"Could not load {meta.external_id}: {result.reason}")
        logger.info("demo document %d/%d %s: %s", number, len(paths), meta.external_id, result.status)

    if db.get(Workspace, company.WORKSPACE_ID) is None:
        _create_company(db, admin, source.id)
        db.commit()
        logger.info("demo company created")


def _create_company(db: Session, admin: company.Person, source_id) -> None:
    """One transaction: the company exists completely or not at all."""
    workspace_id = company.WORKSPACE_ID
    db.add(Workspace(id=workspace_id, name="L'Etoile", created_by=admin.id))
    db.flush()
    db.add_all(WorkspaceMember(workspace_id=workspace_id, user_id=p.id, role=p.role) for p in company.PEOPLE)
    team_ids = {p.team: company.demo_id("team", p.team) for p in company.PEOPLE}
    db.add_all(Team(id=team_id, workspace_id=workspace_id, name=name) for name, team_id in team_ids.items())
    db.add(
        WorkspaceSource(
            workspace_id=workspace_id, source_id=source_id, owner_id=admin.id, shared_by=admin.id
        )
    )
    db.flush()
    db.add_all(
        TeamMember(workspace_id=workspace_id, team_id=team_ids[team], user_id=p.id)
        for p in company.PEOPLE
        for team in (p.team, *p.also_in)
    )
    db.add(
        Conversation(
            id=company.CONVERSATION_ID,
            workspace_id=workspace_id,
            title=company.CONVERSATION_TITLE,
            created_by=admin.id,
            scope="cross_team",
        )
    )
    db.flush()
    db.add_all(
        ConversationTeam(
            workspace_id=workspace_id,
            conversation_id=company.CONVERSATION_ID,
            team_id=team_ids[name],
            position=position,
        )
        for position, name in enumerate(company.CONVERSATION_TEAMS)
    )
    documents = {d.external_id: d.id for d in KnowledgeRepository.list_documents(db, admin.id)}
    for agent in company.AGENTS:
        save_agent(
            db,
            workspace_id,
            admin.id,
            AgentIn(
                name=agent.name,
                handle=agent.handle,
                description=agent.description,
                responsibility=agent.description,
                system_prompt=agent.instructions,
                team_id=team_ids[agent.team],
                document_ids=[id for path, id in documents.items() if company.may_read(agent, path)],
                enabled_tools=[*KNOWLEDGE_TOOLS, *(["ask_agents"] if agent.asks_others else [])],
            ),
        )
