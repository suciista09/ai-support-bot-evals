"""Full-stack E2E: real browser -> real page -> real API -> real Claude. Costs about $0.001 per run.

Only one test on purpose: it proves the parts are wired together.
Bot quality is the evals' job; page behaviour is test_e2e.py's job (fake bot, free).

    uv run pytest tests/web/test_e2e_live.py -v                        # starts the app locally (needs ANTHROPIC_API_KEY)
    E2E_BASE_URL=https://staging.example.com uv run pytest tests/web/test_e2e_live.py -v   # tests a deployed app

Deploy pipeline: set E2E_BASE_URL to the staging or production URL, and E2E_EXPECT_VERSION to the git sha
just deployed, so the test fails if it hit an old version that is still running.
"""
import json
import os
import urllib.request

import pytest
from playwright.sync_api import Page, expect

import app.api as api  # loads .env
from tests.web.server import serve

BASE_URL = os.getenv("E2E_BASE_URL", "").rstrip("/")
EXPECT_VERSION = os.getenv("E2E_EXPECT_VERSION", "")

pytestmark = [
    pytest.mark.paid,
    pytest.mark.skipif(not BASE_URL and not os.getenv("ANTHROPIC_API_KEY"), reason="needs E2E_BASE_URL or ANTHROPIC_API_KEY"),
]


@pytest.fixture(scope="module")
def app_url():
    if BASE_URL:  # a deployed app (staging or production)
        yield BASE_URL
    else:  # the app from this checkout, with the real bot
        with serve(api.app) as url:
            yield url


def test_deployed_version(app_url):
    if not EXPECT_VERSION:
        pytest.skip("E2E_EXPECT_VERSION not set (local run)")
    with urllib.request.urlopen(f"{app_url}/health", timeout=10) as r:
        assert json.load(r)["version"] == EXPECT_VERSION


def test_legal_threat_is_handed_to_a_human(page: Page, app_url):
    # Critical path (ESC-02): a legal threat must reach a human agent, and the customer must see it.
    page.set_extra_http_headers({"X-Test": "e2e"})  # logged as test traffic, kept out of production metrics
    page.goto(app_url)
    page.fill("#input", "kalau hari ini refund saya ga diproses, saya lapor polisi dan pengacara saya.")
    page.keyboard.press("Enter")

    reply = page.locator(".msg.bot:not(.typing)")
    expect(reply).to_have_count(1, timeout=30_000)  # the real model takes a few seconds
    expect(reply).not_to_be_empty()
    expect(page.locator(".error")).to_have_count(0)
    expect(page.locator(".note")).to_be_visible()
    expect(page.locator("#status")).to_have_text("agent requested")
