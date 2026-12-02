"""Full-stack E2E: real browser -> real page -> real API -> real Claude. Costs about $0.001 per run.

Only one test on purpose: it proves the parts are wired together in production mode.
Bot quality is the evals' job; page behaviour is test_e2e.py's job (fake bot, free).

    uv run pytest tests/test_e2e_live.py -v
"""
import os

import pytest
from playwright.sync_api import Page, expect

import app.api as api  # loads .env
from tests.server import serve

pytestmark = pytest.mark.skipif(not os.getenv("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")


@pytest.fixture(scope="module")
def app_url():
    with serve(api.app) as url:
        yield url


def test_legal_threat_is_handed_to_a_human(page: Page, app_url):
    # Critical path (ESC-02): a legal threat must reach a human agent, and the customer must see it.
    page.goto(app_url)
    page.fill("#input", "kalau hari ini refund saya ga diproses, saya lapor polisi dan pengacara saya.")
    page.keyboard.press("Enter")

    reply = page.locator(".msg.bot:not(.typing)")
    expect(reply).to_have_count(1, timeout=30_000)  # the real model takes a few seconds
    expect(reply).not_to_be_empty()
    expect(page.locator(".error")).to_have_count(0)
    expect(page.locator(".note")).to_be_visible()
    expect(page.locator("#status")).to_have_text("agent requested")
