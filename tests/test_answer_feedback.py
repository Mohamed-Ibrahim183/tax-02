import pytest

from app import main


@pytest.fixture
def feedback_pilot(monkeypatch, tmp_path):
    monkeypatch.setenv("TAX_AI_FEEDBACK_ENABLED", "1")
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", "100")
    monkeypatch.setattr(main, "CONVERSATION_PILOT_STOP", tmp_path / "pilot-off")


def test_feedback_is_scoped_to_the_reply_and_reviewed_without_transcripts(client, feedback_pilot, monkeypatch):
    question = "What is property tax in Egypt?"
    reply = client.post("/api/chat", json={"message": question, "lang": "en"}).json()
    turn = reply["feedback"]["turn_id"]
    headers = {"X-Chat-Session": reply["session_id"]}
    url = f"/api/chat/turns/{turn}/feedback"
    assert client.put(url, json={"vote": "not_helpful"}).status_code == 404
    other = client.post("/api/chat", json={"message": "Hello"}).json()
    assert "feedback" not in other
    assert client.put(url, headers={"X-Chat-Session": other["session_id"]}, json={"vote": "not_helpful"}).status_code == 404
    assert client.put(url, headers=headers, json={"vote": "not_helpful", "reason": "misheard"}).status_code == 404
    assert client.put(url, headers=headers, json={"vote": "helpful", "reason": "source_issue"}).status_code == 422
    assert client.put(url, headers=headers, json={"vote": "not_helpful"}).json()["reason"] is None

    queue = "/api/admin/answer-feedback"
    assert client.get(queue).status_code == 401
    assert client.get(queue, headers={"X-Role-Token": "demo:support"}).status_code == 403
    editor = {"X-Role-Token": "demo:admin"}
    row = next(item for item in client.get(queue, headers=editor).json()["items"] if item["turn_id"] == turn)
    assert question not in str(row) and reply["session_id"] not in str(row)
    negative = {"vote": "not_helpful", "reason": "lost_context"}
    for _ in range(2):
        assert client.put(url, headers=headers, json=negative).json() == negative
    history = client.get("/api/chat/history", headers=headers).json()["messages"][-1]
    assert history["feedback"] == {**negative, "voice": False, "turn_id": turn}
    assert "_feedback" not in history["display"]
    assert client.patch(f"{queue}/{turn}", headers=editor,
                        json={"status": "fixed", "revision": row["revision"]}).status_code == 409
    assert client.patch(f"{queue}/{turn}", headers=editor,
                        json={"status": "fixed", "revision": row["revision"] + 1}).status_code == 200
    assert any(item["turn_id"] == turn for item in client.get(queue + "?status=fixed", headers=editor).json()["items"])

    monkeypatch.setenv("TAX_AI_FEEDBACK_ENABLED", "0")
    assert client.put(url, headers=headers, json=negative).status_code == 404
    assert "feedback" not in client.get("/api/chat/history", headers=headers).json()["messages"][-1]
    assert client.delete(f"/api/chat/turns/{reply['user_turn_id']}", headers=headers).status_code == 200
    assert all(item["turn_id"] != turn for item in client.get(queue + "?status=fixed", headers=editor).json()["items"])


@pytest.mark.parametrize("transport", ("http", "websocket"))
def test_voice_can_report_recognition_on_an_enrolled_reply(client, feedback_pilot, transport):
    question = "ما هي الضريبة العقارية؟"
    if transport == "http":
        answer = client.post("/api/voice/turn", data={"lang": "ar", "text": question}).json()["response"]
    else:
        with client.websocket_connect("/api/voice/ws") as ws:
            assert ws.receive_json()["type"] == "ready"
            ws.send_json({"type": "start", "lang": "ar"})
            ws.send_json({"type": "text", "text": question})
            event = ws.receive_json()
            while event["type"] != "answer":
                assert event["type"] != "error"
                event = ws.receive_json()
            answer = event["response"]
            while ws.receive_json()["type"] != "turn_end":
                pass
    target = answer["feedback"]
    assert target["voice"]
    assert client.put(f"/api/chat/turns/{target['turn_id']}/feedback", headers={"X-Chat-Session": answer["session_id"]},
                      json={"vote": "not_helpful", "reason": "misheard"}).status_code == 200


def test_feedback_unavailable_outside_enrollment(client, feedback_pilot, monkeypatch):
    monkeypatch.setattr(main.conversation_state, "pilot_admits", lambda *_: False)
    assert "feedback" not in client.post("/api/chat", json={"message": "الضريبة العقارية"}).json()


def test_delete_chat_erases_history_context_and_feedback(client, feedback_pilot):
    chat_path = "/api/chat/history"
    reply = client.post("/api/chat", json={"message": "What is property tax in Egypt?", "lang": "en"}).json()
    session_id = reply["session_id"]
    headers = {"X-Chat-Session": session_id}
    turn_id = reply["feedback"]["turn_id"]
    feedback_path = f"/api/chat/turns/{turn_id}/feedback"
    assert client.put(feedback_path, headers=headers, json={"vote": "not_helpful"}).status_code == 200
    revision, context = main.store.chat_context(session_id)
    question, answer = main.store.get_turns(session_id)
    assert revision > 0

    ticket, receipt, _ = main.store.create_ticket(session_id=session_id, reason="test", lang="en", mode="external",
        channel="chat", question="Support question", summary="Support request", request_key=None)
    other = client.post("/api/chat", json={"message": "Hello"}).json()
    other_headers = {"X-Chat-Session": other["session_id"]}
    assert client.delete(chat_path).status_code == 404
    assert client.delete(chat_path + "?mode=internal", headers=headers).status_code == 401
    assert client.delete(chat_path + "?mode=internal", headers={**headers, "X-Role-Token": "demo:admin"}).status_code == 404
    assert client.delete(chat_path, headers=headers).status_code == 204
    assert client.delete(chat_path, headers=headers).status_code == 404
    assert client.get(chat_path, headers=headers).status_code == 404
    assert client.get(chat_path, headers=other_headers).status_code == 200
    assert main.store.get_turns(session_id) == []
    assert main.store.chat_context(session_id) == (0, {})
    assert all(event.session_id != session_id for event in main.store.list_events())
    assert not main.store.record_chat_exchange(question, answer, revision, context)
    queue = client.get("/api/admin/answer-feedback", headers={"X-Role-Token": "demo:admin"}).json()["items"]
    assert all(report["turn_id"] != turn_id for report in queue)
    assert main.store.ticket_by_receipt(ticket.id, receipt) == ticket
