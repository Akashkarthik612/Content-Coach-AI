from functools import partial
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend.agent_tools.documents import list_documents
from backend.agent_tools.models import AgentDocument
from backend.workspaces import chat, router
from backend.workspaces.models import ChatMessage, Conversation, TeamMember, Workspace, WorkspaceMember
from backend.workspaces.schemas import AgentIn, ConversationIn, TeamIn
from backend.workspaces.service import save_agent


def test_selected_teams_and_owner_control_history_replies_and_reports(db, make_user):
    from backend.auth.models import User

    marketing, sales, support = [db.get(User, make_user()) for _ in range(3)]
    company = Workspace(name="RelayGrid", created_by=marketing.id)
    db.add(company)
    db.flush()
    db.add_all(
        [
            WorkspaceMember(
                workspace_id=company.id, user_id=user.id, role="admin" if user == marketing else "member"
            )
            for user in (marketing, sales, support)
        ]
    )
    db.commit()
    departments = [
        router.create_team(company.id, TeamIn(name=name, member_ids=[user.id]), marketing, db)["id"]
        for name, user in zip(("Marketing", "Sales", "Support"), (marketing, sales, support), strict=True)
    ]
    private = router.create_conversation(company.id, ConversationIn(title="Mine"), marketing, db)
    shared = router.create_conversation(
        company.id,
        ConversationIn(title="Pilot launch", scope="cross_team", team_ids=departments[:2]),
        marketing,
        db,
    )
    legacy = Conversation(workspace_id=company.id, scope="legacy", title="Previous collaboration")
    msg = ChatMessage(conversation_id=private["id"], seq=1, role="assistant", content="Private content")
    db.add_all([legacy, msg])
    db.flush()
    db.add(
        AgentDocument(
            workspace_id=company.id,
            message_id=msg.id,
            created_by=marketing.id,
            title="Private draft",
            revision="0",
            request_key="private",
            payload={},
            sources=[],
            status="draft",
        )
    )
    db.commit()

    assert {row["id"] for row in router.list_conversations(company.id, sales, db)} == {
        shared["id"],
        legacy.id,
    }
    assert {row["id"] for row in router.list_conversations(company.id, support, db)} == {legacy.id}
    assert router.get_conversation(company.id, shared["id"], sales, db)["teams"][1]["name"] == "Sales"
    assert list_documents(db, company.id, viewer_id=marketing.id)[0]["title"] == "Private draft"
    assert list_documents(db, company.id, viewer_id=sales.id) == []
    for user, identifier in ((sales, private["id"]), (support, shared["id"])):
        for action in (
            partial(router.get_conversation, company.id, identifier, user, db),
            partial(chat.start_turn, db, company.id, user.id, identifier, "@example ping"),
            partial(chat.retry_turn, db, company.id, user.id, identifier),
        ):
            with pytest.raises(HTTPException) as denied:
                action()
            assert denied.value.status_code == 404

    with pytest.raises(HTTPException) as denied:
        router.create_conversation(
            company.id,
            ConversationIn(scope="cross_team", team_ids=[departments[0], departments[2]]),
            sales,
            db,
        )
    assert denied.value.status_code == 403

    with pytest.raises(HTTPException) as absent:
        router.create_conversation(
            company.id, ConversationIn(scope="cross_team", team_ids=[departments[0], uuid4()]), marketing, db
        )
    assert absent.value.status_code == 422

    agent = save_agent(
        db,
        company.id,
        marketing.id,
        AgentIn(
            name="Marketing agent",
            handle="brand-writer",
            description="Draft on brand",
            responsibility="Draft on brand",
            system_prompt="Write concise launch content.",
            team_id=departments[0],
        ),
    )
    company_agent = save_agent(
        db,
        company.id,
        marketing.id,
        AgentIn(
            name="Sales assistant",
            handle="sales-helper",
            description="Prepare a brief",
            responsibility="Prepare a brief",
            system_prompt="Create an accurate account brief.",
        ),
    )
    db.commit()
    assert {row["id"] for row in router.list_agents(company.id, sales, db)} == {company_agent.id}
    with pytest.raises(HTTPException) as denied:
        chat.start_turn(db, company.id, sales.id, shared["id"], f"@{agent.handle} Write a draft")
    assert denied.value.status_code == 404
    message_id, attempt = chat.start_turn(
        db, company.id, sales.id, shared["id"], "@sales-helper Draft a brief", "draft"
    )
    assert db.get(ChatMessage, message_id).output_kind == "draft"
    db.delete(db.get(TeamMember, (company.id, departments[1], sales.id)))
    db.commit()
    with pytest.raises(HTTPException) as denied:
        chat._job_context(db, message_id, attempt)
    assert denied.value.status_code == 404
