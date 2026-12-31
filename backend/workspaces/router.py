"""Authenticated /api/workspaces API. Every workspace operation checks current membership."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from langchain_core.messages import HumanMessage
from langsmith import tracing_context
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.agent_tools.documents import list_documents as generated_documents
from backend.agents.models import AgentConfiguration
from backend.agents.records import AgentConfig
from backend.agents.runner import CustomAgentRunner
from backend.ai.tools.access import sources_json as tool_sources_json
from backend.ai.tools.context import ToolContext
from backend.auth.models import User
from backend.auth.services import get_current_user
from backend.core.database import get_db
from backend.knowledge.models import KnowledgeDocument, KnowledgeSource
from backend.knowledge.permissions import WorkspaceKnowledgeScope
from backend.knowledge.sync import run_sync_in_background
from backend.workspaces import audiences, chat, service, workflow
from backend.workspaces.activity import router as activity_router
from backend.workspaces.delegation import ASK_AGENTS, build_ask_agents, colleagues
from backend.workspaces.evaluation import router as evaluation_router
from backend.workspaces.models import (
    AgentVersion,
    Conversation,
    ConversationTeam,
    MessageReview,
    Team,
    TeamMember,
    WorkflowReview,
    WorkflowRun,
    WorkflowStep,
    Workspace,
    WorkspaceMember,
    WorkspaceSource,
)
from backend.workspaces.runtime import (
    AGENT_TIMEOUT_S,
    LEAD_TIMEOUT_S,
    PLATFORM_RULES,
    colleague_runner,
    error_code,
)
from backend.workspaces.schemas import (
    AgentEdit,
    AgentIn,
    ConversationIn,
    MemberIn,
    MessageIn,
    MessageReviewIn,
    PreviewIn,
    ReviewIn,
    ShareIn,
    TeamIn,
    WorkflowIn,
    WorkspaceIn,
)

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])
router.include_router(evaluation_router)
router.include_router(activity_router)


def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        service.fail(409, "workspace_configuration_conflict")


def knowledge(request):
    value = getattr(request.app.state, "agent_tools", None) or getattr(request.app.state, "knowledge", None)
    if value is None:
        service.fail(503, "knowledge_tools_disabled")
    return value


def graph(request):
    value = getattr(request.app.state, "workspace_graph", None)
    if value is None:
        service.fail(503, "workspace_workflow_unavailable")
    return value


@router.get("")
def list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [
        {"id": w.id, "name": w.name, "role": m.role, "created_at": w.created_at}
        for w, m in db.execute(
            select(Workspace, WorkspaceMember)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(WorkspaceMember.user_id == user.id)
            .order_by(Workspace.created_at)
        )
    ]


@router.post("", status_code=201)
def create_workspace(
    body: WorkspaceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    row = Workspace(name=body.name, created_by=user.id)
    db.add(row)
    db.flush()
    db.add(WorkspaceMember(workspace_id=row.id, user_id=user.id, role="admin"))
    commit(db)
    return {"id": row.id, "name": row.name, "role": "admin", "created_at": row.created_at}


@router.get("/{workspace_id}")
def get_workspace(workspace_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = service.member(db, workspace_id, user.id)
    row = db.get(Workspace, workspace_id)
    return {
        "id": row.id,
        "name": row.name,
        "role": membership.role,
        "user_id": user.id,
        "members": service.members_json(db, workspace_id),
        "sources": service.sources_json(db, workspace_id, user.id),
    }


@router.get("/{workspace_id}/members")
def list_members(workspace_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    service.member(db, workspace_id, user.id)
    return service.members_json(db, workspace_id)


@router.post("/{workspace_id}/members", status_code=201)
def add_member(
    workspace_id: UUID, body: MemberIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    service.member(db, workspace_id, user.id, admin=True)
    employee = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if employee is None:
        service.fail(404, "registered_employee_not_found")
    if db.get(WorkspaceMember, (workspace_id, employee.id)):
        service.fail(409, "employee_already_member")
    db.add(WorkspaceMember(workspace_id=workspace_id, user_id=employee.id, role=body.role))
    commit(db)
    return service.members_json(db, workspace_id)


@router.get("/{workspace_id}/teams")
def list_teams(workspace_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = service.member(db, workspace_id, user.id)
    teams = db.scalars(select(Team).where(Team.workspace_id == workspace_id).order_by(Team.name)).all()
    members = {}
    for row in db.scalars(select(TeamMember).where(TeamMember.workspace_id == workspace_id)):
        members.setdefault(row.team_id, []).append(row.user_id)
    return [
        {"id": team.id, "name": team.name, "is_member": user.id in members.get(team.id, []),
         "member_ids": members.get(team.id, []) if membership.role == "admin" else []}
        for team in teams
    ]


@router.post("/{workspace_id}/teams", status_code=201)
def create_team(
    workspace_id: UUID, body: TeamIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return save_team(workspace_id, body, None, user, db)


@router.put("/{workspace_id}/teams/{team_id}")
def save_team(
    workspace_id: UUID,
    body: TeamIn,
    team_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service.member(db, workspace_id, user.id, admin=True)
    # Serialize edits and reject stale membership identities through composite foreign keys.
    db.scalar(select(Workspace).where(Workspace.id == workspace_id).with_for_update())
    member_ids = set(body.member_ids)
    current_ids = set(db.scalars(select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == workspace_id)))
    if not member_ids <= current_ids:
        service.fail(422, "team_member_not_in_workspace")
    team = db.get(Team, team_id) if team_id else Team(workspace_id=workspace_id, name=body.name)
    if team is None or team.workspace_id != workspace_id:
        service.fail(404, "team_not_found")
    team.name = body.name
    db.add(team)
    # Give new teams their ID before creating membership rows.
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        service.fail(409, "workspace_configuration_conflict")
    existing = {
        row.user_id: row for row in db.scalars(
            select(TeamMember).where(TeamMember.workspace_id == workspace_id, TeamMember.team_id == team.id)
        )
    }
    for user_id in existing.keys() - member_ids:
        db.delete(existing[user_id])
    for user_id in member_ids - existing.keys():
        db.add(TeamMember(workspace_id=workspace_id, team_id=team.id, user_id=user_id))
    commit(db)
    return {"id": team.id, "name": team.name, "is_member": user.id in member_ids, "member_ids": sorted(member_ids)}


@router.get("/{workspace_id}/knowledge")
def list_knowledge(workspace_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    service.member(db, workspace_id, user.id)
    docs = service.visible_documents(db, workspace_id, user.id)
    return {
        "sources": service.sources_json(db, workspace_id, user.id),
        "documents": [
            {
                "id": d.id,
                "source_id": d.source_id,
                "title": d.title,
                "source_url": d.source_url,
                "sync_status": d.sync_status,
                "updated_at": d.updated_at,
                "chunk_count": d.chunk_count,
            }
            for d in docs
        ],
    }


@router.post("/{workspace_id}/knowledge/sources", status_code=201)
def share_source(
    workspace_id: UUID, body: ShareIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    service.member(db, workspace_id, user.id, admin=True)
    source = db.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.id == body.source_id, KnowledgeSource.user_id == user.id
        )
    )
    if source is None:
        service.fail(404, "own_source_not_found")
    if body.document_ids:
        found = set(
            db.scalars(
                select(KnowledgeDocument.id).where(
                    KnowledgeDocument.source_id == source.id,
                    KnowledgeDocument.user_id == user.id,
                    KnowledgeDocument.id.in_(body.document_ids),
                )
            ).all()
        )
        if found != set(body.document_ids):
            service.fail(422, "document_not_in_source")
    from sqlalchemy.dialects.postgresql import insert

    db.execute(
        insert(WorkspaceSource)
        .values(
            workspace_id=workspace_id,
            source_id=source.id,
            owner_id=user.id,
            shared_by=user.id,
            document_ids=None if body.document_ids is None else [str(v) for v in body.document_ids],
        )
        .on_conflict_do_update(
            index_elements=[WorkspaceSource.workspace_id, WorkspaceSource.source_id],
            set_={
                "document_ids": None if body.document_ids is None else [str(v) for v in body.document_ids],
                "shared_by": user.id,
            },
        )
    )
    commit(db)
    return {"shared": True, "source_id": source.id}


@router.delete("/{workspace_id}/knowledge/sources/{source_id}", status_code=204)
def unshare_source(
    workspace_id: UUID, source_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    service.member(db, workspace_id, user.id, admin=True)
    row = db.get(WorkspaceSource, (workspace_id, source_id))
    if row is None:
        service.fail(404, "shared_source_not_found")
    db.delete(row)
    commit(db)
    return Response(status_code=204)


@router.post("/{workspace_id}/knowledge/sources/{source_id}/sync", status_code=202)
def sync_shared_source(
    workspace_id: UUID,
    source_id: UUID,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service.member(db, workspace_id, user.id, admin=True)
    share = db.get(WorkspaceSource, (workspace_id, source_id))
    if share is None:
        service.fail(404, "shared_source_not_found")
    # Resolve the connector owner on the server; do not accept an owner/token from the caller.
    background.add_task(run_sync_in_background, share.owner_id, source_id)
    return {"status": "sync_requested", "source_id": source_id}


@router.get("/{workspace_id}/agents")
def list_agents(workspace_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = service.member(db, workspace_id, user.id)
    access = service.agent_access(user.id)
    return [
        {**service.agent_json(row), "can_use": can_use}
        for row, can_use in db.execute(
            select(AgentConfiguration, access)
            .where(
                AgentConfiguration.workspace_id == workspace_id,
                AgentConfiguration.archived_at.is_(None),
                True if membership.role == "admin" else access,
            )
            .order_by(AgentConfiguration.handle)
        )
    ]


@router.post("/{workspace_id}/agents", status_code=201)
def create_agent(
    workspace_id: UUID, body: AgentIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    try:
        row = service.save_agent(db, workspace_id, user.id, body)
        commit(db)
    except IntegrityError:
        db.rollback()
        service.fail(409, "agent_handle_taken")
    return service.agent_json(row)


@router.put("/{workspace_id}/agents/{agent_id}")
def edit_agent(
    workspace_id: UUID,
    agent_id: UUID,
    body: AgentEdit,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        row = service.save_agent(db, workspace_id, user.id, body, agent_id, body.expected_version)
        commit(db)
    except IntegrityError:
        db.rollback()
        service.fail(409, "agent_handle_taken")
    return service.agent_json(row)


@router.delete("/{workspace_id}/agents/{agent_id}", status_code=204)
def archive_agent(
    workspace_id: UUID, agent_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    service.member(db, workspace_id, user.id, admin=True)
    row = service.get_agent(db, workspace_id, agent_id, lock=True)
    row.archived_at, row.updated_at = datetime.now(UTC), datetime.now(UTC)
    commit(db)
    return Response(status_code=204)


@router.post("/{workspace_id}/agents/preview")
async def preview_agent(
    workspace_id: UUID,
    body: PreviewIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import asyncio

    service.member(db, workspace_id, user.id, admin=True)
    cfg = body.configuration
    service.validate_permissions(db, workspace_id, user.id, cfg)
    user_id = user.id
    db.rollback()  # release the connection before making model calls
    current = datetime.now(UTC)
    config = AgentConfig(
        id=uuid4(),
        user_id=user_id,
        handle=cfg.handle,
        model=cfg.model,
        system_prompt=cfg.system_prompt,
        guardrails=cfg.guardrails,
        created_at=current,
        updated_at=current,
        responsibility=cfg.responsibility,
    )
    steps, usage, extra = [], {}, ()
    enabled = tuple(cfg.enabled_tools)
    if ASK_AGENTS in enabled:
        team = [c for c in colleagues(db, workspace_id, user_id, config.id) if c.handle != cfg.handle]
        db.rollback()

        async def colleague_event(name, data):
            steps.append({"event": name, **data})

        if team:
            run = colleague_runner(knowledge(request), workspace_id, user_id)
            extra = (build_ask_agents(team, run, colleague_event, usage),)
        else:
            enabled = tuple(t for t in enabled if t != ASK_AGENTS)
    ctx = ToolContext(
        user_id=user_id,
        agent="custom",
        correlation_id=str(config.id),
        extra_tools=extra,
        knowledge_scope=WorkspaceKnowledgeScope(workspace_id, tuple(cfg.source_ids), tuple(cfg.document_ids)),
        enabled_tools=enabled,
        preview=True,
    )
    try:
        with tracing_context(enabled=False):
            result = await asyncio.wait_for(
                CustomAgentRunner.run(
                    config,
                    [HumanMessage(body.message)],
                    knowledge(request),
                    ctx,
                    platform_rules=PLATFORM_RULES,
                ),
                LEAD_TIMEOUT_S if extra else AGENT_TIMEOUT_S,
            )
        return {
            "colleagues": [s for s in steps if s["event"] != "colleague_started"],
            **result.output.model_dump(),
            "sources": tool_sources_json(result.sources),
            "steps": [
                {"tool_name": c.name, "ok": c.ok, "result_count": c.result_count, "error_code": c.error_code}
                for c in result.calls
            ],
        }
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - never expose provider prompts/documents through HTTP errors
        service.fail(502, error_code(exc))


@router.post("/{workspace_id}/conversations", status_code=201)
def create_conversation(
    workspace_id: UUID,
    body: ConversationIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service.member(db, workspace_id, user.id)
    if body.team_ids:
        teams = set(db.scalars(select(Team.id).where(Team.workspace_id == workspace_id, Team.id.in_(body.team_ids))))
        if teams != set(body.team_ids):
            service.fail(422, "team_not_found")
        if not db.scalar(select(audiences.team_membership(workspace_id, body.team_ids[0], user.id))):
            service.fail(403, "home_team_membership_required")
    row = Conversation(workspace_id=workspace_id, title=body.title, created_by=user.id, scope=body.scope)
    db.add(row)
    db.flush()
    for position, team_id in enumerate(body.team_ids):
        db.add(ConversationTeam(workspace_id=workspace_id, conversation_id=row.id, team_id=team_id, position=position))
    commit(db)
    return audiences.conversation_json(db, [row])[0]


@router.get("/{workspace_id}/conversations")
def list_conversations(
    workspace_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    service.member(db, workspace_id, user.id)
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.workspace_id == workspace_id, audiences.chat_access(user.id))
        .order_by(Conversation.updated_at.desc())
        .limit(100)
    ).all()
    return audiences.conversation_json(db, rows)


@router.get("/{workspace_id}/conversations/{conversation_id}")
def get_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service.member(db, workspace_id, user.id)
    row = chat.conversation(db, workspace_id, conversation_id, user.id)
    chat.expire_messages(db, conversation_id)
    commit(db)
    messages = db.execute(
        select(chat.ChatMessage, AgentVersion.version)
        .outerjoin(AgentVersion, AgentVersion.id == chat.ChatMessage.agent_version_id)
        .where(chat.ChatMessage.conversation_id == row.id)
        .order_by(chat.ChatMessage.seq)
    ).all()
    artifacts = {}
    for document in generated_documents(db, workspace_id, message_ids=[message.id for message, _ in messages]):
        artifacts.setdefault(document["message_id"], []).append(document)
    reviews = {
        review.message_id: {
            "action": review.action,
            "feedback": review.feedback,
            "reviewed_by": review.reviewed_by,
            "created_at": review.created_at,
        }
        for review in db.scalars(
            select(MessageReview).where(MessageReview.message_id.in_([message.id for message, _ in messages]))
        )
    }
    return {
        **audiences.conversation_json(db, [row])[0],
        "messages": [
            {**chat.message_json(message), "agent_version": version,
             "artifacts": artifacts.get(str(message.id), []), "review": reviews.get(message.id)}
            for message, version in messages
        ],
    }


@router.post("/{workspace_id}/conversations/{conversation_id}/messages", status_code=202)
def post_message(
    workspace_id: UUID,
    conversation_id: UUID,
    body: MessageIn,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    access = knowledge(request)
    message_id, attempt_id = chat.start_turn(db, workspace_id, user.id, conversation_id, body.message, body.output_kind)
    commit(db)
    background.add_task(chat.run_turn, access, message_id, attempt_id)
    return {"message_id": message_id, "status": "running"}


@router.post("/{workspace_id}/conversations/{conversation_id}/retry", status_code=202)
def retry_message(
    workspace_id: UUID,
    conversation_id: UUID,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    access = knowledge(request)
    message_id, attempt_id = chat.retry_turn(db, workspace_id, user.id, conversation_id)
    commit(db)
    background.add_task(chat.run_turn, access, message_id, attempt_id)
    return {"message_id": message_id, "status": "running"}


@router.post("/{workspace_id}/conversations/{conversation_id}/messages/{message_id}/review")
def review_message(
    workspace_id: UUID,
    conversation_id: UUID,
    message_id: UUID,
    body: MessageReviewIn,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    access = knowledge(request) if body.action == "request_changes" else None
    turn = chat.review_message(db, workspace_id, user.id, conversation_id, message_id, body)
    commit(db)
    if turn:
        background.add_task(chat.run_turn, access, *turn)
    return {"message_id": message_id, "action": body.action, "revision_message_id": turn[0] if turn else None}


@router.post("/{workspace_id}/workflows", status_code=202)
def start_workflow(
    workspace_id: UUID,
    body: WorkflowIn,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    coordinator = graph(request)
    run_id, attempt_id = workflow.start_run(db, workspace_id, user.id, body)
    commit(db)
    background.add_task(workflow.run_workflow, coordinator, run_id, attempt_id)
    return {"id": run_id, "status": "queued"}


def run_json(run, full=False):
    result = {
        k: getattr(run, k)
        for k in (
            "id",
            "workspace_id",
            "initiated_by",
            "request",
            "status",
            "agents",
            "revision",
            "error_code",
            "created_at",
            "started_at",
            "finished_at",
        )
    }
    if full:
        result["state"] = run.state
    return result


@router.get("/{workspace_id}/workflows")
def list_workflows(workspace_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    service.member(db, workspace_id, user.id)
    runs = db.scalars(
        select(WorkflowRun)
        .where(WorkflowRun.workspace_id == workspace_id)
        .order_by(WorkflowRun.created_at.desc())
        .limit(50)
    ).all()
    for row in runs:
        workflow.expire_run(db, row)
    commit(db)
    return [run_json(r) for r in runs]


@router.get("/{workspace_id}/workflows/{run_id}")
def get_workflow(
    workspace_id: UUID, run_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    service.member(db, workspace_id, user.id)
    row = workflow.get_run(db, workspace_id, run_id)
    workflow.expire_run(db, row)
    commit(db)
    steps = db.scalars(
        select(WorkflowStep)
        .where(WorkflowStep.run_id == row.id)
        .order_by(WorkflowStep.created_at, WorkflowStep.id)
    ).all()
    reviews = db.scalars(
        select(WorkflowReview).where(WorkflowReview.run_id == row.id).order_by(WorkflowReview.created_at)
    ).all()
    return {
        **run_json(row, full=True),
        "artifacts": generated_documents(db, workspace_id, run_id=run_id),
        "steps": [
            {
                k: getattr(s, k)
                for k in (
                    "id",
                    "revision",
                    "event",
                    "agent_id",
                    "agent_version",
                    "tool_name",
                    "details",
                    "created_at",
                )
            }
            for s in steps
        ],
        "reviews": [
            {k: getattr(r, k) for k in ("id", "revision", "reviewed_by", "action", "feedback", "created_at")}
            for r in reviews
        ],
        "duration_ms": sum(
            s.details.get("duration_ms", 0) for s in steps if s.event in ("agent_completed", "agent_failed")
        ),
    }


@router.post("/{workspace_id}/workflows/{run_id}/review", status_code=202)
def review_workflow(
    workspace_id: UUID,
    run_id: UUID,
    body: ReviewIn,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    coordinator = graph(request)
    attempt_id = workflow.review_run(db, workspace_id, user.id, run_id, body)
    commit(db)
    background.add_task(
        workflow.run_workflow,
        coordinator,
        run_id,
        attempt_id,
        decision={"action": body.action, "feedback": body.feedback.strip()},
    )
    return {"id": run_id, "status": "queued"}


@router.post("/{workspace_id}/workflows/{run_id}/retry", status_code=202)
def retry_workflow(
    workspace_id: UUID,
    run_id: UUID,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    coordinator = graph(request)
    attempt_id = workflow.retry_run(db, workspace_id, user.id, run_id)
    commit(db)
    background.add_task(workflow.run_workflow, coordinator, run_id, attempt_id, retry=True)
    return {"id": run_id, "status": "queued"}
