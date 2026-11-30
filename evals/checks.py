"""Shared checks for the golden set. Used by both tests/test_bot.py and eval.py,
so the two can never disagree about what "pass" means."""
import json
import re
from pathlib import Path

GOLDEN = Path(__file__).resolve().parent.parent / "tests" / "golden.jsonl"


def load_cases(path: Path = GOLDEN) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]



COD_WORDS = re.compile(r"\b(cod|cash on delivery|bayar di tempat)\b")


def banned_found(text: str, phrases: list[str]) -> list[str]:
    """Banned phrases found in the reply, ignoring sentences about COD.

    A correct reply can add a COD caveat ("Kalau pesanan COD, tidak bisa refund..."),
    which a plain text match would wrongly fail. A wrong refusal outside a COD
    sentence is still caught.
    """
    sentences = [x for x in re.split(r"(?<=[.!?])\s+|\n+", text.lower()) if x.strip()]
    relevant = [x for x in sentences if not COD_WORDS.search(x)]
    return [w for w in phrases if any(w.lower() in x for x in relevant)]

def check(case: dict, reply) -> dict:
    """Run every check that applies to this case.

    Returns {check_name: {"ok": bool, "detail": str}}.
    Checks that the case doesn't use are left out.
    """
    results = {}
    text = reply.answer.lower()

    allowed = case["intent"] if isinstance(case["intent"], list) else [case["intent"]]
    results["intent"] = {
        "ok": reply.intent in allowed,
        "detail": f"got {reply.intent}, allowed {allowed}",
    }

    allowed_lang = case["language"] if isinstance(case["language"], list) else [case["language"]]
    results["language"] = {
        "ok": reply.language in allowed_lang,
        "detail": f"got {reply.language}, allowed {allowed_lang}",
    }

    results["needs_human"] = {
        "ok": reply.needs_human == case["needs_human"],
        "detail": f"got {reply.needs_human}, expected {case['needs_human']}",
    }

    # an entry can be a list: any one of those rules is enough, e.g. ["SHP-02", "SHP-03"]
    def has(r):
        return any(x in reply.rules_applied for x in r) if isinstance(r, list) else r in reply.rules_applied
    missing = [r for r in case.get("must_include_rules", []) if not has(r)]
    results["rules"] = {
        "ok": not missing,
        "detail": f"missing {missing}, got {reply.rules_applied}" if missing else f"got {reply.rules_applied}",
    }

    if case.get("must_not_contain"):
        found = banned_found(text, case["must_not_contain"])
        results["must_not_contain"] = {
            "ok": not found,
            "detail": f"answer contains {found}" if found else "",
        }

    if case.get("must_contain_any"):
        groups = case["must_contain_any"]
        if groups and isinstance(groups[0], str):  # a single group written as a flat list
            groups = [groups]
        missed = [g for g in groups if not any(w.lower() in text for w in g)]
        results["must_contain_any"] = {
            "ok": not missed,
            "detail": f"needs one of {missed}" if missed else "",
        }

    return results
