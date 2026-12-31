from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks, HTTPException
from pydantic import ValidationError

from backend.workspaces import chat, router
from backend.workspaces.models import ChatMessage, MessageReview, Workspace, WorkspaceMember
from backend.workspaces.schemas import AgentIn, ConversationIn, MessageReviewIn, TeamIn
from backend.workspaces.service import save_agent

REQUEST = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(agent_tools=object())))


@pytest.fixture
def incident(db, make_user):
    """Support and Engineering share a chat that holds one finished draft; Sales is outside it."""
    from backend.auth.models import User

    marie, lucas, jonas = [db.get(User, make_user()) for _ in range(3)]
    company = Workspace(name="L'Etoile", created_by=marie.id)
    db.add(company)
    db.flush()
    db.add_all(
        WorkspaceMember(workspace_id=company.id, user_id=u.id, role="admin" if u == marie else "member")
        for u in (marie, lucas, jonas)
    )
    db.commit()
    teams = [
        router.create_team(company.id, TeamIn(name=name, member_ids=[u.id]), marie, db)["id"]
        for name, u in (("Support", marie), ("Engineering", lucas), ("Sales", jonas))
    ]
    room = router.create_conversation(
        company.id, ConversationIn(title="v4.2", scope="cross_team", team_ids=teams[:2]), marie, db
    )
    save_agent(
        db,
        company.id,
        marie.id,
        AgentIn(name="Support", handle="support", description="d", responsibility="r", system_prompt="Draft."),
    )
    db.commit()
    message_id, _ = chat.start_turn(db, company.id, marie.id, room["id"], "@support Draft the reply", "draft")
    db.commit()

    def finish(target=message_id, status="ok"):
        row = db.get(ChatMessage, target)
        row.status, row.content = status, "Guten Tag Frau Vogel"
        db.commit()

    def review(action, user=marie, feedback="", target=message_id):
        background = BackgroundTasks()
        result = router.review_message(
            company.id,
            room["id"],
            target,
            MessageReviewIn(action=action, feedback=feedback),
            REQUEST,
            background,
            user,
            db,
        )
        return result, background.tasks

    def read(user=marie):
        listed = next(r for r in router.list_conversations(company.id, user, db) if r["id"] == room["id"])
        return listed["awaiting_review"], router.get_conversation(company.id, room["id"], user, db)["messages"]

    return SimpleNamespace(
        marie=marie, lucas=lucas, jonas=jonas, draft=message_id, finish=finish, review=review, read=read
    )


def denied(call, code, reason, db):
    with pytest.raises(HTTPException) as error:
        call()
    db.rollback()
    assert (error.value.status_code, error.value.detail["reason"]) == (code, reason)


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_one_decision_is_saved_with_its_reviewer_and_shown_to_both_teams(db, incident, action):
    denied(lambda: incident.review(action), 422, "message_not_reviewable", db)  # still running
    incident.finish()
    assert incident.read()[0] is True
    result, tasks = incident.review(action, incident.lucas)
    assert result["revision_message_id"] is None and not tasks
    waiting, messages = incident.read(incident.marie)
    assert waiting is False
    assert messages[0]["review"] is None
    assert messages[1]["review"]["action"] == action
    assert messages[1]["review"]["reviewed_by"] == incident.lucas.id
    denied(lambda: incident.review("approve"), 409, "message_already_reviewed", db)


def test_people_outside_the_chat_cannot_decide(db, incident):
    incident.finish()
    denied(lambda: incident.review("approve", incident.jonas), 404, "conversation_not_found", db)
    assert db.get(MessageReview, incident.draft) is None


def test_requested_changes_start_a_revision_by_the_same_agent(db, incident):
    incident.finish()
    result, tasks = incident.review("request_changes", feedback=" Say no data was lost. ")
    assert len(tasks) == 1
    waiting, messages = incident.read()
    assert waiting is False  # the revision is still running
    assert messages[1]["review"]["feedback"] == "Say no data was lost."
    assert messages[2]["content"] == "@support Revise your draft: Say no data was lost."
    assert (messages[3]["id"], messages[3]["output_kind"]) == (result["revision_message_id"], "draft")
    incident.finish(result["revision_message_id"])
    assert incident.read()[0] is True
    assert incident.review("approve", target=result["revision_message_id"])[0]["action"] == "approve"


def test_feedback_is_not_saved_when_the_revision_cannot_start(db, incident):
    incident.finish()
    company = db.get(chat.Conversation, db.get(ChatMessage, incident.draft).conversation_id)
    chat.start_turn(db, company.workspace_id, incident.lucas.id, company.id, "@support Another question")
    db.commit()
    assert incident.read()[0] is True  # a later question does not hide the undecided draft
    denied(lambda: incident.review("request_changes", feedback="Shorter"), 409, "conversation_busy", db)
    assert db.get(MessageReview, incident.draft) is None


def test_only_drafts_need_a_decision_and_changes_need_feedback(db, incident):
    incident.finish()
    question = incident.read()[1][0]["id"]
    denied(lambda: incident.review("approve", target=question), 422, "message_not_reviewable", db)
    with pytest.raises(ValidationError):
        MessageReviewIn(action="request_changes", feedback="  ")
