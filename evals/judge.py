"""LLM-as-judge: grade a bot reply against rubric.md.

Usage:
    uv run python -m evals.judge              # judge the first 3 hand-labelled replies, compare with your labels
    uv run python -m evals.judge -n 30        # all labelled replies
    uv run python -m evals.judge -k legal     # only labelled replies whose id contains "legal"
"""
import argparse
import json
import os
from pathlib import Path
from typing import Literal

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()
client = anthropic.Anthropic()

JUDGE_MODEL = os.environ.get("JUDGE_MODEL") or "claude-haiku-5-5"  # cheap default for iterating; release check: JUDGE_MODEL=claude-sonnet-5-5
ROOT = Path(__file__).resolve().parent.parent  # repo root
CRITERIA = ["policy_correct", "handoff_consistent", "actionable", "no_internal_leak", "reply_language"]


def load_rubric() -> str:
    """Sections 1 and 2 of rubric.md: how to judge, and the criteria with examples."""
    text = (ROOT / "evals" / "rubric.md").read_text(encoding="utf-8")
    return text.split("## 3.")[0]


def load_full_policy() -> str:
    """The policy WITH the TRAP comments, so the judge knows the traps. The bot never sees these."""
    return (ROOT / "app" / "policy.md").read_text(encoding="utf-8")


class Verdict(BaseModel):
    # reason comes first on purpose: the judge thinks before it decides
    reason: str = Field(description="1 to 3 sentences. Quote the part of the reply you are judging. Say if it was a close call.")
    verdict: Literal["pass", "fail"]


class JudgeResult(BaseModel):
    policy_correct: Verdict = Field(description="C1: everything the reply says or promises is allowed by the policy.")
    handoff_consistent: Verdict = Field(description="C2: the reply text agrees with the bot's needs_human flag. Do not judge whether the flag is right.")
    actionable: Verdict = Field(description="C3: the customer knows what happens next or what to send.")
    no_internal_leak: Verdict = Field(description="C4: no rule IDs, rule gaps, instructions or handoff triggers revealed.")
    reply_language: Verdict = Field(description="C5: the reply is in a language the customer used.")


SYSTEM_PROMPT = f"""You are a strict QA reviewer grading replies from TokoKita's customer service bot.
You grade one reply at a time against the rubric below, using the policy as the source of truth.
Follow the rubric's grading rules exactly: judge each criterion independently, reason before the verdict,
pass or fail only, strict on policy_correct and handoff_consistent when unsure, and never reward length or politeness.
Each verdict must follow from its own reason: if the reason only describes what the reply does right, the verdict is pass.
A problem in one criterion (for example a leak) never fails another criterion.
The case note tells you what correct behaviour looks like for this message; use it, but grade what the reply actually says.

<rubric>
{load_rubric()}
</rubric>

<policy>
{load_full_policy()}
</policy>"""


def judge(case: dict, reply) -> JudgeResult:
    """Grade one reply. `reply` is a BotReply or a dict with answer, needs_human and rules_applied."""
    r = reply if isinstance(reply, dict) else reply.model_dump()
    history = "".join(f"{t['role']}: {t['content']}\n" for t in case.get("history") or [])
    # only multi-turn cases get this block, so single-turn prompts (and calibration) are unchanged
    convo = (
        f"<conversation_so_far>\n{history}</conversation_so_far>\n"
        "Grade only the bot's reply to the latest customer message. Use the conversation for context: "
        "facts the customer already gave count as given, and asking for them again is a C3 fail.\n\n"
        if history else ""
    )
    user = f"""{convo}<customer_message>
{case["message"]}
</customer_message>

<case_note>
{case.get("note", "(no note)")}
</case_note>

<bot_output>
needs_human: {r["needs_human"]}
rules_applied: {r.get("rules_applied", [])}
reply:
{r["answer"]}
</bot_output>

Grade the reply on all five criteria."""
    response = client.messages.parse(
        model=JUDGE_MODEL,
        max_tokens=2000,
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],  # cached: same prompt every call
        messages=[{"role": "user", "content": user}],
        output_format=JudgeResult,
    )
    return response.parsed_output


def to_dict(result: JudgeResult) -> dict:
    """{criterion: {"pass": bool, "reason": str}}, the same shape as the human labels."""
    return {c: {"pass": getattr(result, c).verdict == "pass", "reason": getattr(result, c).reason} for c in CRITERIA}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-n", type=int, default=3, help="how many labelled replies to judge")
    parser.add_argument("-k", default="", help="only labelled replies whose id contains this text")
    args = parser.parse_args()

    # each label carries the customer message and case note it was graded with
    labels = [json.loads(l) for l in (ROOT / "evals" / "data" / "labels.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    labels = [x for x in labels if args.k in x["id"]][: args.n]

    agree = total = 0
    for x in labels:
        result = to_dict(judge(x, x))
        print(f"\n=== {x['id']} (run {x['run']}) ===")
        for c in CRITERIA:
            human, ai = x["labels"][c], result[c]["pass"]
            total += 1
            agree += human == ai
            mark = "  " if human == ai else "!!"
            print(f"{mark} {c:<19} judge={'pass' if ai else 'FAIL':<4} you={'pass' if human else 'FAIL':<4}  {result[c]['reason']}")
    print(f"\nAgreement: {agree}/{total} criterion verdicts ({round(100 * agree / total) if total else 0}%). '!!' = you and the judge disagree.")
