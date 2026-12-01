"""API tests with a fake bot: no Claude call, no cost. Runs in the free CI job."""
import pytest
from fastapi.testclient import TestClient

import app.api as api
from app.bot import BotReply

FAKE = BotReply(
    language="id",
    intent="shipping",
    needs_human=False,
    rules_applied=["SHP-01"],
    answer="Mohon sampaikan tanggal pemesanan Anda.",
)


@pytest.fixture
def client(monkeypatch):
    calls = []

    def fake_answer(message):
        calls.append(message)
        return FAKE

    monkeypatch.setattr(api, "answer", fake_answer)  # replace the real bot inside the API
    c = TestClient(api.app)
    c.calls = calls
    return c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_chat_returns_bot_reply(client):
    r = client.post("/chat", json={"message": "paket saya belum sampai"})
    assert r.status_code == 200
    assert r.json() == {"answer": FAKE.answer, "needs_human": False}  # internal fields are not exposed
    assert client.calls == ["paket saya belum sampai"]  # the message reached the bot unchanged


@pytest.mark.parametrize("body", [{}, {"message": ""}, {"message": "x" * 2001}, {"msg": "hi"}])
def test_bad_request_is_rejected_before_the_bot(client, body):
    r = client.post("/chat", json=body)
    assert r.status_code == 422
    assert client.calls == []  # no Claude call, no cost
