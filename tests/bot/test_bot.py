from datetime import date

import pytest

from app.bot import answer
from evals.checks import check, load_cases

pytestmark = pytest.mark.paid  # calls Claude: runs in the smoke job, not in checks

CASES = load_cases()


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_bot(case):
    # The bot is not deterministic: a case that misses 1 run in 5 would make CI red at random.
    # Retry once; a real regression fails both tries.
    for attempt in (1, 2):
        reply = answer(case["message"], case.get("history"), date.fromisoformat(case["today"]) if case.get("today") else None)
        print(f"Test case {case['id']} (try {attempt}). Reply: {reply.answer}")
        failed = {name: r["detail"] for name, r in check(case, reply).items() if not r["ok"]}
        if not failed:
            break
    assert not failed, f"failed checks: {failed}\nanswer: {reply.answer}"
