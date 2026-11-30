"""HTTP API for the support bot.

    uv run uvicorn app.api:app --reload      # then open http://localhost:8000/docs
"""
import logging

from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.bot import MODEL, BotReply, answer

log = logging.getLogger("uvicorn.error")  # shows up in the uvicorn console
app = FastAPI(title="TokoKita support bot")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000, description="What the customer wrote")


class ChatResponse(BaseModel):
    """What the caller (a chat widget, an app) gets. Internal signals stay in our logs."""
    answer: str
    needs_human: bool = Field(description="True: route this conversation to a human agent")


@app.get("/health")
def health():
    """Is the service up? Used by monitoring and deploy checks. No API call."""
    return {"status": "ok", "model": MODEL}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    # plain `def`, not `async def`: answer() blocks while it waits for Claude,
    # so FastAPI runs it in a worker thread and other requests aren't held up.
    reply: BotReply = answer(req.message)
    # intent, language and rules_applied are for us (monitoring, evals), not for the customer's app
    log.info("chat intent=%s lang=%s human=%s rules=%s", reply.intent, reply.language, reply.needs_human, reply.rules_applied)
    return ChatResponse(answer=reply.answer, needs_human=reply.needs_human)
