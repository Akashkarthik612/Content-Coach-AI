"""Chat audiences and agent grants. Callers derive identity from authentication."""

from sqlalchemy import and_, func, or_, select

from backend.workspaces.models import (
    ChatMessage,
    Conversation,
    ConversationTeam,
    MessageReview,
    Team,
    TeamMember,
)


def team_membership(workspace_id, team_id, user_id):
    return (
        select(TeamMember.user_id)
        .where(
            TeamMember.workspace_id == workspace_id,
            TeamMember.team_id == team_id,
            TeamMember.user_id == user_id,
        )
        .correlate_except(TeamMember)
        .exists()
    )


def chat_access(user_id):
    audience = (
        select(ConversationTeam.team_id)
        .where(
            ConversationTeam.workspace_id == Conversation.workspace_id,
            ConversationTeam.conversation_id == Conversation.id,
            team_membership(ConversationTeam.workspace_id, ConversationTeam.team_id, user_id),
        )
        .correlate(Conversation)
        .exists()
    )
    return or_(
        Conversation.scope == "legacy",
        and_(Conversation.scope == "personal", Conversation.created_by == user_id),
        and_(Conversation.scope == "cross_team", audience),
    )


def conversation_json(db, rows):
    if not rows:
        return []
    audiences = {}
    for conversation_id, team_id, name in db.execute(
        select(ConversationTeam.conversation_id, Team.id, Team.name)
        .join(Team, Team.id == ConversationTeam.team_id)
        .where(ConversationTeam.conversation_id.in_([row.id for row in rows]))
        .order_by(ConversationTeam.position)
    ):
        audiences.setdefault(conversation_id, []).append({"id": team_id, "name": name})
    # A chat waits for a decision while its newest finished draft or report has none.
    newest = (
        select(ChatMessage.conversation_id, func.max(ChatMessage.seq).label("seq"))
        .where(
            ChatMessage.conversation_id.in_([row.id for row in rows]),
            ChatMessage.role == "assistant",
            ChatMessage.status == "ok",
            ChatMessage.output_kind.in_(("draft", "report")),
        )
        .group_by(ChatMessage.conversation_id)
        .subquery()
    )
    waiting = set(
        db.scalars(
            select(ChatMessage.conversation_id)
            .join(
                newest,
                and_(newest.c.conversation_id == ChatMessage.conversation_id, newest.c.seq == ChatMessage.seq),
            )
            .outerjoin(MessageReview, MessageReview.message_id == ChatMessage.id)
            .where(MessageReview.message_id.is_(None))
        )
    )
    return [
        {
            "id": row.id,
            "title": row.title,
            "scope": row.scope,
            "teams": audiences.get(row.id, []),
            "created_by": row.created_by,
            "updated_at": row.updated_at,
            "awaiting_review": row.id in waiting,
        }
        for row in rows
    ]
