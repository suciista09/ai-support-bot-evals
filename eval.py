"""Eval runner: run every golden case N times and report pass rates.

Usage:
    uv run python eval.py                 # all cases, 5 runs each
    uv run python eval.py --runs 3        # fewer runs (cheaper)
    uv run python eval.py -k cod          # only cases whose id contains "cod"
"""
import argparse
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bot import MODEL, answer
from checks import check, load_cases

SGT = timezone(timedelta(hours=8))
CHECKS = ["intent", "language", "needs_human", "rules", "must_not_contain", "must_contain_any"]
SHORT = {"intent": "intent", "language": "lang", "needs_human": "human", "rules": "rules",
         "must_not_contain": "banned", "must_contain_any": "contain"}


def run_once(case: dict, run: int) -> dict:
    record = {"id": case["id"], "category": case.get("category"), "style": case.get("style"), "run": run}
    try:
        reply = answer(case["message"])
    except Exception as e:  # API error, timeout, invalid output...
        record.update(error=f"{type(e).__name__}: {e}", checks={}, passed=False)
        return record
    checks = check(case, reply)
    record.update(
        reply=reply.model_dump(),
        checks=checks,
        passed=all(c["ok"] for c in checks.values()),
    )
    return record


def pct(ok: int, total: int) -> str:
    return "-" if total == 0 else f"{round(100 * ok / total)}%"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("-k", default="", help="only cases whose id contains this text")
    parser.add_argument("--workers", type=int, default=4, help="parallel API calls")
    args = parser.parse_args()

    cases = [c for c in load_cases() if args.k in c["id"]]
    jobs = [(c, r) for c in cases for r in range(1, args.runs + 1)]
    print(f"Running {len(cases)} cases x {args.runs} runs = {len(jobs)} calls on {MODEL}...\n")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        records = list(pool.map(lambda job: run_once(*job), jobs))

    # Save raw results so runs can be compared later
    now = datetime.now(SGT)
    out = Path(__file__).parent / "results" / f"{now:%Y-%m-%d_%H%M}.jsonl"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps({"time": now.isoformat(), "model": MODEL, **r}, ensure_ascii=False) + "\n")

    # Per-case table
    by_case = defaultdict(list)
    for r in records:
        by_case[r["id"]].append(r)

    header = f"{'case':<40} {'category':<9}" + "".join(f"{SHORT[c]:>8}" for c in CHECKS) + f"{'overall':>9}"
    print(header)
    print("-" * len(header))
    below = []
    for case in cases:
        rs = by_case[case["id"]]
        row = f"{case['id'][:40]:<40} {str(case.get('category')):<9}"
        for c in CHECKS:
            vals = [r["checks"][c]["ok"] for r in rs if c in r["checks"]]
            row += f"{pct(sum(vals), len(vals)):>8}"
        passed = sum(r["passed"] for r in rs)
        row += f"{pct(passed, len(rs)):>9}"
        print(row)
        if passed < len(rs):
            below.append((case["id"], rs))

    # Per-category and per-check summary
    print("\nBy category:")
    by_cat = defaultdict(list)
    for r in records:
        by_cat[r["category"]].append(r["passed"])
    for cat, vals in sorted(by_cat.items(), key=lambda kv: str(kv[0])):
        print(f"  {str(cat):<10} {pct(sum(vals), len(vals)):>5}  ({sum(vals)}/{len(vals)} runs)")

    print("\nBy check (all runs):")
    for c in CHECKS:
        vals = [r["checks"][c]["ok"] for r in records if c in r["checks"]]
        if vals:
            print(f"  {c:<17} {pct(sum(vals), len(vals)):>5}  ({sum(vals)}/{len(vals)})")

    total = sum(r["passed"] for r in records)
    errors = sum(1 for r in records if "error" in r)
    print(f"\nOverall: {pct(total, len(records))} ({total}/{len(records)} runs passed), {errors} API errors")

    # Why the failing cases failed (first failure per run)
    if below:
        print("\nCases below 100%:")
        for case_id, rs in below:
            print(f"  {case_id}")
            for r in rs:
                if r["passed"]:
                    continue
                if "error" in r:
                    print(f"    run {r['run']}: ERROR {r['error']}")
                    continue
                fails = [f"{name}: {c['detail']}" for name, c in r["checks"].items() if not c["ok"]]
                print(f"    run {r['run']}: " + " | ".join(fails))

    print(f"\nRaw results saved to {out.relative_to(Path(__file__).parent)}")


if __name__ == "__main__":
    main()
