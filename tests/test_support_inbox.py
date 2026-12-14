import sqlite3
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import asr, tts
from app.store import Store
from test_llm_voice import wav_bytes


def auth(token):
    return {"X-Role-Token": token}


@pytest.fixture()
def support_team(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "editor-inbox-test")
    monkeypatch.setenv("SUPERADMIN_TOKEN", "supervisor-inbox-test")
    monkeypatch.delenv("SUPPORT_APPROVED_FOLLOWUP", raising=False)
    supervisor = auth("supervisor-inbox-test")
    agents = []
    for name in ("Test Support One", "Test Support Two"):
        response = client.post("/api/support/accounts", headers=supervisor, json={"name": name, "role": "support"})
        assert response.status_code == 201 and response.headers["cache-control"] == "no-store"
        agents.append(response.json())
    yield supervisor, auth("editor-inbox-test"), *agents
    for agent in agents:
        client.post(f"/api/support/accounts/{agent['account']['id']}/disable", headers=supervisor)


def test_chat_and_both_voice_transports_deliver_to_support_only(client, support_team, monkeypatch):
    supervisor, editor, agent, second_agent = support_team
    support = auth(agent["access_token"])
    assert client.get("/api/auth/check?role=support", headers=support).json()["staff"] == {
        "id": agent["account"]["id"], "name": agent["account"]["name"],
    }
    assert client.get("/api/auth/check?role=support", headers=editor).status_code == 403
    assert client.get("/api/stats", headers=support).status_code == 403
    assert client.get("/api/knowledge", headers=support).status_code == 403

    request = {"message": "I want to talk to a human agent", "request_id": str(uuid.uuid4())}
    chat = client.post("/api/chat", json=request).json()
    assert chat["ticket"]["status"] == "new"
    retried = client.post("/api/chat", json=request).json()
    assert retried["ticket"] == chat["ticket"] and retried["session_id"] == chat["session_id"]

    monkeypatch.setattr(asr, "transcribe_detailed", lambda *args: {
        "text": "عايز أكلم موظف من فضلك", "language": "ar", "provider": "test", "model": "fixture",
    })
    monkeypatch.setenv("TTS_PROVIDER", "browser")
    monkeypatch.setattr(tts, "synthesize", lambda *args: {"engine": "test", "model": "fixture", "format": "wav", "audio": wav_bytes()})
    ids = {"call_id": str(uuid.uuid4()), "turn_id": str(uuid.uuid4())}
    audio = wav_bytes()
    with client.websocket_connect("/api/voice/ws") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type": "start", "lang": "ar", "mime": "audio/wav", **ids})
        ws.send_bytes(audio)
        ws.send_json({"type": "end", "turn_id": ids["turn_id"]})
        events = []
        while (event := ws.receive_json())["type"] != "turn_end":
            events.append(event)
    voice = next(event["response"] for event in events if event["type"] == "answer")
    assert any(event["type"] == "audio" for event in events)
    fallback = client.post("/api/voice/turn", data={"lang": "ar", **ids}, files={"file": ("utterance.wav", audio, "audio/wav")}).json()
    assert fallback["response"]["ticket"] == voice["ticket"]
    http = client.post("/api/voice/turn", data={"lang": "ar", "turn_id": str(uuid.uuid4())},
                       files={"file": ("utterance.wav", audio, "audio/wav")}).json()
    assert http["response"]["ticket"]["id"] != voice["ticket"]["id"]

    inbox = client.get("/api/escalations", headers=support).json()
    assert [(next(item["channel"] for item in inbox["tickets"] if item["id"] == response["ticket"]["id"]))
            for response in (chat, voice, http["response"])] == ["chat", "voice", "voice"]
    assert sum(item["id"] == voice["ticket"]["id"] for item in inbox["tickets"]) == 1

    ticket = chat["ticket"]
    path = "/api/escalations/" + ticket["id"]
    assert client.get("/api/escalations", headers=editor).status_code == 403
    for suffix in ("", "/workspace", "/download"):
        assert client.get(path + suffix, headers=editor).status_code == 403
        assert client.get(path + suffix).status_code == 401
    assert client.patch(path + "/workspace", headers=editor, json={"action": "claim", "version": 0}).status_code == 403
    assert client.post(path + "/handoff", headers=editor).status_code == 403
    assert client.get(path + "/receipt", headers=editor).status_code == 404
    receipt = client.get(path + "/receipt", headers={"X-Ticket-Receipt": ticket["receipt"]})
    assert set(receipt.json()) == {"id", "status", "created_at", "updated_at", "lang"}

    def claim(key):
        return client.patch(path + "/workspace", headers=auth(key), json={"version": 0, "action": "claim"})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, (agent["access_token"], second_agent["access_token"])))
    assert sorted(result.status_code for result in results) in ([200, 404], [200, 409])
    winner = results.index(next(result for result in results if result.status_code == 200))
    winner_agent, loser = (agent, second_agent) if winner == 0 else (second_agent, agent)
    winner_headers = auth(winner_agent["access_token"])
    assert client.get(path, headers=auth(loser["access_token"])).status_code == 404
    workspace = client.get(path + "/workspace", headers=winner_headers).json()
    assert workspace["activity"][-1]["actor_id"] == winner_agent["account"]["id"]
    assert workspace["ticket"]["status"] == "in_progress"
    assert client.patch(path + "/workspace", headers=winner_headers, json={"version": 1, "action": "wait"}).status_code == 409
    flagged = client.patch(path + "/workspace", headers=winner_headers,
                           json={"version": 1, "action": "flag", "category": "missing_guidance"})
    assert flagged.status_code == 200
    gaps = client.get("/api/support/knowledge-gaps", headers=editor).json()["categories"]
    assert any(item["category"] == "missing_guidance" and set(item) == {"category", "count"} for item in gaps)
    resolved = client.patch(path + "/workspace", headers=winner_headers,
                             json={"version": 2, "action": "resolve", "note": "Explained the next steps"})
    assert resolved.json()["ticket"]["status"] == "resolved"
    assert client.get(path + "/receipt", headers={"X-Ticket-Receipt": ticket["receipt"]}).json()["status"] == "resolved"
    reopened = client.patch(path + "/workspace", headers=supervisor, json={"version": 3, "action": "reopen"}).json()
    assert reopened["ticket"]["status"] == "new" and reopened["ticket"]["owner_id"] is None
    assigned = client.patch(path + "/workspace", headers=supervisor,
                            json={"version": 4, "action": "assign", "assignee": loser["account"]["id"]})
    assert assigned.json()["ticket"]["owner_id"] == loser["account"]["id"]
    reassigned = client.patch(path + "/workspace", headers=supervisor,
                              json={"version": 5, "action": "assign", "assignee": winner_agent["account"]["id"]})
    assert reassigned.status_code == 200
    assert client.get(path, headers=auth(loser["access_token"])).status_code == 404
    monkeypatch.setenv("SUPPORT_APPROVED_FOLLOWUP", "1")
    waiting = client.patch(path + "/workspace", headers=winner_headers, json={"version": 6, "action": "wait"}).json()
    assert waiting["ticket"]["status"] == "waiting"


def test_disabling_an_agent_returns_active_tickets_to_queue(client, support_team):
    supervisor, _, agent, _ = support_team
    case = client.post("/api/chat", json={"message": "I want to talk to a human agent"}).json()["ticket"]
    path = "/api/escalations/" + case["id"] + "/workspace"
    support = auth(agent["access_token"])
    assert client.patch(path, headers=support, json={"version": 0, "action": "claim"}).status_code == 200
    assert client.post(f"/api/support/accounts/{agent['account']['id']}/disable", headers=supervisor).status_code == 204
    assert client.get(path, headers=support).status_code == 403
    result = client.get(path, headers=supervisor).json()
    assert result["ticket"]["status"] == "new" and result["ticket"]["owner_id"] is None
    assert result["activity"][-1]["action"] == "account_disabled"


def test_older_tickets_are_backfilled_without_assigning_free_text_owners(tmp_path):
    db = tmp_path / "old.sqlite"
    with sqlite3.connect(db) as connection:
        connection.execute("""CREATE TABLE escalation_tickets (
            id TEXT PRIMARY KEY, session_id TEXT, created_at TEXT, status TEXT, reason TEXT, lang TEXT,
            mode TEXT, question TEXT, summary TEXT, crm_reference TEXT, seq INTEGER, owner TEXT NOT NULL DEFAULT '')""")
        for index, status, owner in ((1, "handed_off", "Former team"), (2, "open", ""), (3, "closed", "Former team")):
            connection.execute("INSERT INTO escalation_tickets VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (str(index), "old-session", "2025-01-01T00:00:00+00:00", status, "user_requested_human", "ar",
                 "external", "Sample question", "Sample summary", None, index, owner))
    store = Store(db)
    assert [(ticket.id, ticket.status) for ticket in store.list_tickets()] == [("3", "closed"), ("2", "new"), ("1", "new")]
    assert [(ticket.id, ticket.owner) for ticket in store.list_tickets("new-agent")] == [("2", "")]
    assert store.get_ticket("1").owner == "Former team"
    assert store.ticket_activity(store.get_ticket("1"))[-1]["status"] == "handed_off"


def test_unstaffed_instance_offers_official_contact_without_creating_a_ticket(client, monkeypatch):
    import app.main as main

    monkeypatch.setenv("ADMIN_TOKEN", "editor-without-support")
    monkeypatch.setenv("SUPERADMIN_TOKEN", "supervisor-without-support")
    isolated = Store()
    monkeypatch.setattr(main, "store", isolated)
    reply = client.post("/api/chat", json={"message": "I want to talk to a human agent", "mode": "internal"}).json()
    assert reply["ticket"] is None and not reply["escalate"] and reply["offer_support"]
    assert "16395" in reply["answer"] and "staff workspace" not in reply["answer"]
    assert not isolated.list_tickets()
