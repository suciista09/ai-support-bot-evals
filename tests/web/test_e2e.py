"""Browser tests for the chat page: a real browser, the real API, a fake bot (no Claude call, no cost).

    uv run playwright install chromium      # once
    uv run pytest tests/web/test_e2e.py -v      # add --headed to watch the browser
"""
import time

import pytest
from playwright.sync_api import Page, expect

import app.api as api
from app.bot import BotReply
from tests.web.server import serve

CALLS = []  # what reached the bot: message + history


def fake_answer(message, history=None, today=None):
    CALLS.append({"message": message, "history": history})
    if "slow" in message:
        time.sleep(1)  # a slow model, so the customer can try to send again while waiting
    if "boom" in message:
        raise RuntimeError("model is down")  # -> 500, the page must show an error
    return BotReply(
        language="id",
        intent="shipping",
        needs_human="lawyer" in message,
        rules_applied=[],
        answer=f"reply to: {message}",
    )


@pytest.fixture(scope="module")
def app_url():
    """Run the real FastAPI app with the bot replaced by fake_answer."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(api, "answer", fake_answer)
        with serve(api.app) as url:
            yield url


@pytest.fixture(autouse=True)
def fresh(page: Page, app_url):
    CALLS.clear()
    page.goto(app_url)


def send(page: Page, text: str):
    page.fill("#input", text)
    page.keyboard.press("Enter")


def test_reply_appears(page: Page):
    send(page, "paket saya belum sampai")
    expect(page.locator(".msg.customer")).to_have_text("paket saya belum sampai")
    expect(page.locator(".msg.bot:not(.typing)")).to_have_text("reply to: paket saya belum sampai")


def test_second_message_sends_history(page: Page):
    send(page, "first")
    expect(page.locator(".msg.bot:not(.typing)")).to_have_count(1)
    send(page, "second")
    expect(page.locator(".msg.bot:not(.typing)")).to_have_count(2)
    assert CALLS[-1]["history"] == [
        {"role": "customer", "content": "first"},
        {"role": "bot", "content": "reply to: first"},
    ]


def test_handoff_shows_banner(page: Page):
    send(page, "I will call my lawyer")
    expect(page.locator(".note")).to_be_visible()
    expect(page.locator("#status")).to_have_text("agent requested")


def test_error_keeps_the_message(page: Page):
    send(page, "boom")
    expect(page.locator(".error")).to_be_visible()
    expect(page.locator("#input")).to_have_value("boom")  # customer can resend
    expect(page.locator(".msg.bot")).to_have_count(0)  # typing indicator removed


def test_reply_is_text_not_html(page: Page):
    send(page, "<img src=x onerror=alert(1)>")
    expect(page.locator(".msg.bot:not(.typing)")).to_have_text("reply to: <img src=x onerror=alert(1)>")
    expect(page.locator("#log img")).to_have_count(0)  # nothing was rendered as HTML


def test_no_second_send_while_waiting(page: Page):
    send(page, "slow first")
    expect(page.locator(".msg.bot.typing")).to_be_visible()
    send(page, "second")  # impatient customer types and presses Enter before the reply arrives
    expect(page.locator(".msg.bot:not(.typing)").last).to_have_text("reply to: slow first")
    expect(page.locator(".msg.bot:not(.typing)")).to_have_count(1)
    assert len(CALLS) == 1  # only one call reached the bot
    expect(page.locator("#input")).to_have_value("second")  # kept, so they can send it after the reply
