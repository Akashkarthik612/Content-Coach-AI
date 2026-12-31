"""A lead agent asks its colleagues: real loop, real permissions, only Gemini faked."""

import json

import pytest

from backend.demo import company
from tests.smoke.demo.test_demo_company import BASE, ROOM, demo, viewing  # noqa: F401 - fixture
from tests.smoke.fake_upstream import call_reply

QUESTION = "@chief Prepare me for Friday's call with Halden."


def play(upstream, asks, broken=()):
    """Colleagues run at the same time, so each reply is chosen by who is asking."""

    def reply(body):
        text = json.dumps(body, ensure_ascii=False)
        if "Prepare short briefs for leadership" not in text:
            who = next(a.handle for a in company.AGENTS if a.instructions[:40] in text)
            if who in broken:
                return 400, {"error": {"code": 400, "message": "bad", "status": "INVALID_ARGUMENT"}}
            if "functionResponse" not in text:
                return 200, call_reply("search_knowledge", {"query": "Halden"})
            return 200, call_reply("submit_answer", {"content": f"finding of {who}"})
        if "functionResponse" not in text:
            return 200, call_reply("ask_agents", {"asks": [{"agent": a, "task": f"Part for {a}"} for a in asks]})
        return 200, call_reply("submit_answer", {"content": "The brief"})

    upstream.queue.extend([reply] * 20)


def new_chat(client, who):
    return client.post(f"{BASE}/conversations", json={"title": "Halden"}, headers=viewing(who)).json()["id"]


def ask(client, who, chat, text=QUESTION):
    url = f"{BASE}/conversations/{chat}"
    assert client.post(f"{url}/messages", json={"message": text}, headers=viewing(who)).status_code == 202
    return client.get(url, headers=viewing(who)).json()["messages"][-1]


def events(message, name):
    return {s["handle"]: s for s in message["steps"] if s["event"] == name}


def test_the_brief_shows_what_each_colleague_added(demo, upstream):  # noqa: F811
    play(upstream, ["support", "@engHelp", "salesanalyst"])
    chat = new_chat(demo, "claire")
    message = ask(demo, "claire", chat)
    assert (message["status"], message["content"]) == ("ok", "The brief")
    assert list(events(message, "colleague_started")) == ["support", "enghelp", "salesanalyst"]
    answered = events(message, "colleague_answered")
    assert {h: s["content"] for h, s in answered.items()} == {
        h: f"finding of {h}" for h in ("support", "enghelp", "salesanalyst")
    }
    assert answered["support"]["task"] == "Part for support"
    # The brief keeps every colleague's sources, and the total includes their tokens.
    cited = {s["document_id"] for a in answered.values() for s in a["sources"]}
    assert cited and cited <= {s["document_id"] for s in message["sources"]}
    assert message["usage"]["total_tokens"] > sum(a["tokens"] for a in answered.values())

    # Its own brief is still readable to the lead on the next turn.
    ask(demo, "claire", chat, "@chief Make it shorter.")
    follow_up = next(r for r in reversed(upstream.requests) if "Make it shorter" in json.dumps(r.body))
    assert "The brief" in json.dumps(follow_up.body)


def test_a_lead_only_reaches_agents_the_person_may_use(demo, upstream, db):  # noqa: F811
    from backend.agents.models import AgentConfiguration

    chief = db.query(AgentConfiguration).filter_by(handle="chief").one()
    chief.team_id = None  # everyone may use the lead
    db.commit()
    play(upstream, ["salesanalyst", "localization"])
    message = ask(demo, "ines", new_chat(demo, "ines"))
    assert set(events(message, "colleague_answered")) == {"localization"}
    assert "salesanalyst" not in json.dumps(upstream.requests[0].body).lower()


def test_one_colleague_failing_keeps_the_others(demo, upstream):  # noqa: F811
    play(upstream, ["support", "enghelp"], broken=("enghelp",))
    message = ask(demo, "claire", new_chat(demo, "claire"))
    assert message["status"] == "ok"
    assert set(events(message, "colleague_answered")) == {"support"}
    assert events(message, "colleague_failed")["enghelp"]["error_code"] == "agent_execution_failed"


def test_colleagues_cannot_ask_colleagues(demo, upstream):  # noqa: F811
    play(upstream, ["support"])
    ask(demo, "claire", new_chat(demo, "claire"))
    declared = [
        {f["name"] for t in r.body.get("tools", []) for f in t.get("functionDeclarations", [])}
        for r in upstream.requests
    ]
    assert "ask_agents" in declared[0]
    assert all("ask_agents" not in names for names in declared if names != declared[0])


@pytest.mark.parametrize(("who", "finished"), [("claire", 1), ("marie", 0)])
def test_the_day_counts_only_what_the_person_may_open(demo, upstream, who, finished):  # noqa: F811
    play(upstream, ["support"])
    ask(demo, "claire", new_chat(demo, "claire"))
    day = demo.get(f"{BASE}/activity", headers=viewing(who)).json()
    assert (day["finished"], len(day["items"]), day["failed"]) == (finished, finished, 0)
    assert (day["cost_usd"] > 0) == bool(finished) and not day["cost_is_partial"]
    if finished:
        assert day["items"][0]["helpers"] == ["support"]
        assert day["items"][0]["request"] == QUESTION
        assert day["agents"][0]["handle"] == "chief"
    assert demo.get(f"{BASE}/activity?days=31", headers=viewing(who)).status_code == 422


def test_the_drawing_step_asks_for_a_drawing(demo, upstream):  # noqa: F811
    step = next(s for s in demo.get("/api/demo").json()["steps"] if s["output"] == "diagram")
    upstream.reply_call("submit_answer", {"content": "drawn"})
    body = {"message": step["prompt"], "output_kind": "diagram"}
    assert demo.post(f"{ROOM}/messages", json=body, headers={"X-User-Id": step["person_id"]}).status_code == 202
    assert "edges" in json.dumps(upstream.requests[-1].body)
