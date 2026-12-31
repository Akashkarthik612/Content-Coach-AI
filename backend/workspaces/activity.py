"""What agents did lately, for the Overview page: finished work, tokens and an estimated cost.

Counts only what the caller may already open: their chats, and the workspace's workflow runs.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from backend.agents.models import AgentModel
from backend.auth.models import User
from backend.auth.services import get_current_user
from backend.core.database import get_db
from backend.workspaces import service
from backend.workspaces.audiences import chat_access
from backend.workspaces.models import AgentVersion, ChatMessage, Conversation, WorkflowRun, WorkflowStep

router = APIRouter()

# USD per million tokens, Standard paid tier: input, output (thinking tokens included).
# https://ai.google.dev/gemini-api/docs/pricing, read 2026-12-31.
PRICES = {AgentModel.GEMINI_FLASH.value: (1.50, 9.00)}


def cost(usage: dict, model: str) -> float | None:
    if model not in PRICES:
        return None
    price_in, price_out = PRICES[model]
    return (usage.get("input_tokens", 0) * price_in + usage.get("output_tokens", 0) * price_out) / 1_000_000


@router.get("/{workspace_id}/activity")
def activity(
    workspace_id: UUID,
    days: int = Query(default=1, ge=1, le=30),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service.member(db, workspace_id, user.id)
    since = datetime.now(UTC) - timedelta(days=days)
    runs = []  # (handle, status, usage, model, finished_at, item)
    question = aliased(ChatMessage)
    for message, chat, asked, configuration in db.execute(
        select(ChatMessage, Conversation, func.left(question.content, 200), AgentVersion.configuration)
        .join(Conversation, Conversation.id == ChatMessage.conversation_id)
        .outerjoin(AgentVersion, AgentVersion.id == ChatMessage.agent_version_id)
        .outerjoin(
            question,
            (question.conversation_id == ChatMessage.conversation_id)
            & (question.seq == ChatMessage.seq - 1)
            & (question.role == "user"),
        )
        .where(
            Conversation.workspace_id == workspace_id,
            chat_access(user.id),
            ChatMessage.role == "assistant",
            ChatMessage.status.in_(("ok", "failed")),
            ChatMessage.finished_at >= since,
        )
        .order_by(ChatMessage.finished_at.desc())
    ):
        helpers = [s["handle"] for s in message.steps if s.get("event") == "colleague_answered"]
        item = {
            "conversation_id": chat.id,
            "scope": chat.scope,
            "title": chat.title,
            "request": asked,
            "agent_handle": message.agent_handle,
            "helpers": helpers,
            "output_kind": message.output_kind,
            "finished_at": message.finished_at,
        }
        model = (configuration or {}).get("model", "")
        runs.append((message.agent_handle, message.status, message.usage, model, item))
    for step, configuration in db.execute(
        select(WorkflowStep, AgentVersion.configuration)
        .join(WorkflowRun, WorkflowRun.id == WorkflowStep.run_id)
        .outerjoin(
            AgentVersion,
            (AgentVersion.agent_id == WorkflowStep.agent_id)
            & (AgentVersion.version == WorkflowStep.agent_version),
        )
        .where(
            WorkflowRun.workspace_id == workspace_id,
            WorkflowStep.event.in_(("agent_completed", "agent_failed")),
            WorkflowStep.created_at >= since,
        )
    ):
        status = "ok" if step.event == "agent_completed" else "failed"
        model = (configuration or {}).get("model", "")
        runs.append((step.details.get("handle"), status, step.details.get("usage") or {}, model, None))

    agents: dict[str, dict] = {}
    tokens = failed = 0
    spent, unpriced = 0.0, False
    for handle, status, usage, model, _ in runs:
        price = cost(usage, model)
        used = usage.get("total_tokens", 0)
        row = agents.setdefault(handle, {"handle": handle, "runs": 0, "tokens": 0, "cost_usd": 0.0})
        row["runs"] += 1
        row["tokens"] += used
        row["cost_usd"] += price or 0
        tokens += used
        failed += status == "failed"
        spent += price or 0
        unpriced = unpriced or (price is None and used > 0)
    return {
        "days": days,
        "finished": len(runs) - failed,
        "failed": failed,
        "tokens": tokens,
        "cost_usd": round(spent, 6),
        "cost_is_partial": unpriced,
        "agents": sorted(agents.values(), key=lambda a: (-a["cost_usd"], a["handle"] or "")),
        "items": [item for _, status, _, _, item in runs if item and status == "ok"][:6],
    }
