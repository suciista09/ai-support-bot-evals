"""HTTP API for the support bot.

    uv run uvicorn app.api:app --reload      # chat page: http://localhost:8000  ·  API docs: /docs
"""
import logging
import os
from typing import Literal
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.bot import MODEL, BotReply, answer

log = logging.getLogger("uvicorn.error")  # shows up in the uvicorn console
app = FastAPI(title="TokoKita support bot")
VERSION = os.getenv("APP_VERSION", "dev")  # the git sha, set by the deploy; lets a post-deploy test check it hit the new code


MAX_HISTORY = 20  # turns the bot sees: about 10 exchanges; also caps tokens per message


class Turn(BaseModel):
    role: Literal["customer", "bot"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000, description="What the customer wrote now")
    history: list[Turn] = Field(
        default=[],
        max_length=200,  # hard guard against abuse; normal long chats are trimmed, not rejected
        description=f"Earlier turns, oldest first. The server keeps no state, so the caller sends them each time. Only the latest {MAX_HISTORY} are used.",
    )


class ChatResponse(BaseModel):
    """What the caller (a chat widget, an app) gets. Internal signals stay in our logs."""
    answer: str
    needs_human: bool = Field(description="True: route this conversation to a human agent")


def trim(history: list[dict]) -> list[dict]:
    """Keep the latest MAX_HISTORY turns. Claude needs the conversation to start with the customer,
    so if the cut lands on a bot turn, drop that one too."""
    kept = history[-MAX_HISTORY:]
    while kept and kept[0]["role"] != "customer":
        kept = kept[1:]
    return kept


@app.get("/", include_in_schema=False)
def chat_page():
    """The demo chat page. It calls POST /chat and keeps the conversation in the browser."""
    return FileResponse(Path(__file__).parent / "web" / "index.html")


@app.get("/health")
def health():
    """Is the service up? Used by monitoring and deploy checks. No API call."""
    return {"status": "ok", "model": MODEL, "version": VERSION}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest, request: Request) -> ChatResponse:
    # plain `def`, not `async def`: answer() blocks while it waits for Claude,
    # so FastAPI runs it in a worker thread and other requests aren't held up.
    history = trim([t.model_dump() for t in req.history])
    reply: BotReply = answer(req.message, history)
    # intent, language and rules_applied are for us (monitoring, evals), not for the customer's app
    # X-Test: e2e marks our own test traffic, so it can be filtered out of production metrics
    test = request.headers.get("x-test", "")
    log.info("chat test=%s turns=%d intent=%s lang=%s human=%s rules=%s", test or "-", len(history) + 1, reply.intent, reply.language, reply.needs_human, reply.rules_applied)
    return ChatResponse(answer=reply.answer, needs_human=reply.needs_human)
