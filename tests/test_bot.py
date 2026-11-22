import pytest

from bot import answer
from checks import check, load_cases

CASES = load_cases()


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_bot(case):
    reply = answer(case["message"])
    print(f"Test case {case['id']}. Reply: {reply.answer}")

    failed = {name: r["detail"] for name, r in check(case, reply).items() if not r["ok"]}
    assert not failed, f"failed checks: {failed}\nanswer: {reply.answer}"
