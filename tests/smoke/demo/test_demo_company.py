"""The sample company end to end: real seeding, real API, only Gemini faked."""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend import main
from backend.agents.models import AgentConfiguration
from backend.auth.services import get_current_user
from backend.core.config import settings
from backend.demo import company
from backend.demo.app import create_app
from backend.demo.seed import seed
from backend.knowledge.embedder import GeminiEmbedder
from backend.workspaces.models import Workspace
from tests.smoke.conftest import GEMINI_KEY, reset_clients

BASE = f"/api/workspaces/{company.WORKSPACE_ID}"
ROOM = f"{BASE}/conversations/{company.CONVERSATION_ID}"


@pytest.fixture
def demo(db, upstream, monkeypatch, tmp_path):
    upstream.reset()
    monkeypatch.setattr(settings, "GEMINI_BASE_URL", upstream.url)
    monkeypatch.setattr(settings, "LANGCHAIN_API_KEY_GEMINI", GEMINI_KEY)
    reset_clients()
    (tmp_path / "index.html").write_text("honne page")
    asyncio.run(seed(db, GeminiEmbedder()))
    with TestClient(create_app(tmp_path)) as client:
        yield client
    reset_clients()


def viewing(key):
    return {"X-User-Id": str(company.demo_id("person", key))}


def test_the_script_runs_from_quote_to_approval(demo, upstream):
    answers = ["$6,480 a month. Finance has to agree.", "$77,760 a year, above the margin floor.", "Hello Aster team"]
    for answer in answers:
        upstream.reply_call("search_knowledge", {"query": "Aster quote"})
        upstream.reply_call("submit_answer", {"content": answer})
    guide = demo.get("/api/demo").json()
    names = {p["id"]: p["name"] for p in guide["people"]}
    for step in guide["steps"][:3]:
        headers = {"X-User-Id": step["person_id"]}
        body = {"message": step["prompt"], "output_kind": step["output"]}
        assert demo.post(f"{ROOM}/messages", json=body, headers=headers).status_code == 202
    messages = demo.get(ROOM, headers=viewing("jon")).json()["messages"]
    assert [m["status"] for m in messages] == ["ok"] * 6
    assert [names[m["employee_id"]].split()[0] for m in messages[::2]] == ["Mia", "Jon", "Mia"]

    assert [m["content"] for m in messages[1::2]] == answers
    assert all(m["sources"] for m in messages[1::2])
    # The handoff the script is about: Sales Desk is given Finance's answer, not an "omitted" note.
    assert answers[1] in json.dumps(upstream.requests[-1].body)

    draft = messages[-1]
    assert draft["output_kind"] == "draft"
    review = demo.post(
        f"{ROOM}/messages/{draft['id']}/review", json={"action": "approve"}, headers=viewing("mia")
    )
    assert review.status_code == 200
    assert demo.get(ROOM, headers=viewing("mia")).json()["awaiting_review"] is False


def test_each_person_sees_only_their_chats_and_agents(demo):
    assert demo.get(ROOM, headers=viewing("maya")).status_code == 404
    agents = {a["handle"]: a for a in demo.get(f"{BASE}/agents", headers=viewing("maya")).json()}
    assert [h for h, a in agents.items() if a["can_use"]] == ["guests", "logistics", "operations", "staffing"]


def test_agents_get_the_documents_the_script_relies_on(demo):
    titles = {d["id"]: d["title"] for d in demo.get(f"{BASE}/knowledge", headers=viewing("anna")).json()["documents"]}
    assert len(titles) == len(company.document_paths())
    may_read = {
        a["handle"]: {titles[i] for i in a["document_ids"]}
        for a in demo.get(f"{BASE}/agents", headers=viewing("anna")).json()
    }
    assert may_read["finance"] <= may_read["salesdesk"]
    sales = {"sales_pipeline", "price_book", "aster_renewal_plan", "revenue_pulse_december_2026"}
    assert sales <= may_read["salesdesk"]
    assert not may_read["operations"] & sales


def test_the_licence_credit_stays_in_the_files_but_out_of_search():
    for path in company.document_paths():
        assert "Vstorm" in path.read_text(encoding="utf-8"), path
        assert "AgenticOS" not in company.document_text(path), path


def test_restart_embeds_nothing_and_keeps_edits(demo, db, upstream):
    agent = db.scalar(select(AgentConfiguration).where(AgentConfiguration.handle == "salesdesk"))
    agent.description = "Edited in the builder"
    db.commit()
    upstream.embeddings.reset()
    asyncio.run(seed(db, GeminiEmbedder()))
    assert upstream.embeddings.texts == []
    assert db.scalar(select(func.count()).select_from(Workspace)) == 1
    db.refresh(agent)
    assert agent.description == "Edited in the builder"


def test_only_sample_people_are_accepted_and_only_by_the_demo_app(demo, make_user):
    assert demo.get(BASE).status_code == 401
    assert demo.get(BASE, headers={"X-User-Id": str(make_user())}).status_code == 401
    assert get_current_user not in main.app.dependency_overrides
    with TestClient(main.app) as product:
        assert product.get(BASE, headers=viewing("anna")).status_code == 401
        assert product.get("/api/demo").status_code == 404


def test_page_routes_fall_back_to_the_app_but_api_errors_stay_errors(demo):
    assert demo.get("/demo").text == "honne page"
    assert demo.get("/api/nope").status_code == 404


def test_every_agent_document_exists():
    paths = [company.external_id(p) for p in company.document_paths()]
    for agent in company.AGENTS:
        for entry in agent.documents:
            assert any(p == entry or p.startswith(f"{entry}/") for p in paths), (agent.handle, entry)
