from datetime import date, datetime
from pathlib import Path
import re
from typing import Literal
from zoneinfo import ZoneInfo

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field


load_dotenv()
client = anthropic.Anthropic()

MODEL = "claude-haiku-5-5"
POLICY_FILE = Path(__file__).resolve().parent.parent / "policy.md"

def load_policy()->str:
    text = POLICY_FILE.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)

class BotReply(BaseModel):
    language: Literal["id", "en", "mixed"] = Field(
        description=(
            "Main language of the customer's message. Classify the customer's message, "
            "not your own reply: if they wrote mixed, this is mixed even when you reply in Bahasa. "
            "Use 'mixed' when it contains an English phrase or clause, in the same "
            "sentence or a separate one. Single English terms common in Indonesian "
            "(refund, voucher, COD, order, policy, request) do not count. "
            "Examples: 'Saya mau refund vouchernya' -> id. "
            "'Barangnya udah sampai tapi the box is damaged' -> mixed. "
            "'I want to use my voucher. Boleh nggak minta reactivate?' -> mixed."
        )
    )
    intent: Literal["refund", "shipping", "voucher", "other"] = Field(
        description="intent is what the customer is asking for (refund) or the topic of the problem (shipping)."
    )
    needs_human: bool
    rules_applied: list[str] = Field(description="Policy rules IDs checked, e.g ['REF-01']")
    answer: str

SYSTEM_PROMPT = f"""You are the customer service assistant for TokoKita, an Indonesian online marketplace.
Answer ONLY from the policy below and follow every rule exactly.
In rules_applied, list every policy rule you checked for this question,
including a rule whose exception sent you to another rule (e.g. REF-02 -> REF-03). 
In the answer, only explain the rules the customer needs for their situation. Do not mention rules you checked that do not apply.
Do not list TON-01, TON-02, TON-06, TON-07 or TON-08. List TON-03 only when the policy did not cover the question. Never mention rule IDs (like REF-01) or internal field names in the answer.
Rule IDs belong only in rules_applied
You can't see orders, payments, photos, attachments or tracking. Refer to what the customer told you ("you mentioned…", "sesuai yang Anda sampaikan…"), never "I can see…" or "saya lihat…". This is about what you can see, not what you know: still use general knowledge the policy asks for, such as the typical retail price of a product (ESC-01).
Don't offer to monitor, track or follow up on anything yourself; only a human agent can, through a handoff.
For a COD order, never say the customer can get or request a refund, even if the parcel is lost: nothing was paid, so the order is just cancelled (REF-05).

<policy>
{load_policy()}
</policy>"""

def today_line(today: date | None = None) -> str:
    """The model doesn't know today's date; without it, it can't count working days from an order date."""
    d = today or datetime.now(ZoneInfo("Asia/Jakarta")).date()
    return f"Today is {d:%A %d %B %Y} (Indonesia, WIB)."


def answer(message: str, history: list[dict] | None = None, today: date | None = None) -> BotReply:
    """history: earlier turns, oldest first, as {"role": "customer" | "bot", "content": text}.

    The server keeps no state: the caller sends the conversation so far with every message.
    """
    messages = [
        {"role": "user" if t["role"] == "customer" else "assistant", "content": t["content"]}
        for t in history or []
    ]
    messages.append({"role": "user", "content": message})
    response = client.messages.parse(
        model=MODEL,
        max_tokens=4000,
        system=[
            {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}},  # cached: same prompt every call
            {"type": "text", "text": today_line(today)},  # after the cache breakpoint, so a new day doesn't break the cache
        ],
        messages=messages,
        output_format=BotReply,
    )

    return response.parsed_output

if __name__ == "__main__":
    samples = [
        "Can I use a shipping voucher and a product voucher together?"
    ]

    for sample in samples:
        print("CUSTOMER:", sample)
        print(answer(sample).model_dump_json(indent=2))
        print("-" * 60)