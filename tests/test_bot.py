import json
from pathlib import Path

import pytest

from bot import answer

GOLDEN = Path(__file__).parent / "golden.jsonl"
CASES = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]

@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_bot(case):
    reply = answer(case["message"])
    print(f"Test case {case['id']}. Reply: {reply.answer}")  
    
    allowed = case["intent"] if isinstance(case["intent"], list) else [case["intent"]]
    assert reply.intent in allowed, f"intent {reply.intent} not in {allowed}"
    
    assert reply.language == case["language"], f"expected {case['language']}, got {reply.language}"
    assert reply.needs_human == case["needs_human"]
    
    for rule in case["must_include_rules"]:
        assert rule in reply.rules_applied, f"missing {rule}, got {reply.rules_applied}"

    text = reply.answer.lower()
    for bad in case.get("must_not_contain", []):
        assert bad.lower() not in text, f"answer should not say '{bad}': {reply.answer}"    
      