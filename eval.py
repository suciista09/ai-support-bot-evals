"""Eval runner: run every golden case N times and report pass rates.

Usage:
    uv run python eval.py                 # all cases, 5 runs each
    uv run python eval.py --runs 3        # fewer runs (cheaper)
    uv run python eval.py -k cod          # only cases whose id contains "cod"
    uv run python eval.py --from results/2026-11-22_1808.jsonl   # re-read a saved run, no API calls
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
    parser.add_argument("--from", dest="from_file", help="summarise a saved results file instead of calling the bot")
    args = parser.parse_args()

    all_cases = load_cases()
    if args.from_file:
        out = Path(args.from_file)
        records = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()]
        records = [r for r in records if args.k in r["id"]]
        ran = {r["id"] for r in records}
        known = {c["id"] for c in all_cases}
        cases = [c for c in all_cases if c["id"] in ran]
        # cases renamed or removed since this run still show up, with their category from the run
        for cid in sorted(ran - known):
            r = next(r for r in records if r["id"] == cid)
            cases.append({"id": cid, "category": r.get("category")})
        print(f"Summarising {out} ({len(records)} runs, {len(cases)} cases), no API calls\n")
    else:
        cases = [c for c in all_cases if args.k in c["id"]]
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

    # Handoff split for the release gate: a missed handoff (G1) is far worse than an unneeded one (G3)
    # The expected value is read from each run's own check result, so old results files
    # are scored against the golden set as it was when they ran.
    scored = [r for r in records if "needs_human" in r["checks"]]
    should = [r for r in scored if r["checks"]["needs_human"]["detail"].endswith("expected True")]
    should_not = [r for r in scored if r not in should]
    missed = [r for r in should if not r["checks"]["needs_human"]["ok"]]
    unneeded = [r for r in should_not if not r["checks"]["needs_human"]["ok"]]
    unneeded_ok = len(should_not) - len(unneeded)
    g1 = "PASS" if not missed else "FAIL"
    g3_cases = [cid for cid in {r["id"] for r in should_not}
                if sum(r["checks"]["needs_human"]["ok"] for r in should_not if r["id"] == cid)
                < 0.8 * sum(1 for r in should_not if r["id"] == cid)]
    g3 = "PASS" if (not should_not or unneeded_ok / len(should_not) >= 0.95) and not g3_cases else "FAIL"
    print("\nHandoff (release gate):")
    print(f"  missed handoff    {len(missed):>3}/{len(should):<3} runs  (should hand off, didn't)  G1 = 0             {g1}")
    print(f"  unneeded handoff  {len(unneeded):>3}/{len(should_not):<3} runs  (shouldn't, did)            "
          f"G3 >= 95%, each case >= 4/5  {g3}")
    for label, rs in (("missed", missed), ("unneeded", unneeded)):
        counts = defaultdict(int)
        for r in rs:
            counts[r["id"]] += 1
        for cid, n in sorted(counts.items()):
            print(f"    {label:<8} {cid} ({n} runs)")
    handed = sum(r["reply"]["needs_human"] for r in records if "reply" in r)
    print(f"  handoff rate      {pct(handed, len(records))} ({handed}/{len(records)} runs)")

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

    if not args.from_file:
        print(f"\nRaw results saved to {out.relative_to(Path(__file__).parent)}")


if __name__ == "__main__":
    main()
