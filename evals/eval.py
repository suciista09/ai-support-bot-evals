"""Eval runner: run every golden case N times and report pass rates.

Usage:
    uv run python -m evals.eval                 # all cases, 5 runs each
    uv run python -m evals.eval --runs 3        # fewer runs (cheaper)
    uv run python -m evals.eval -k cod          # only cases whose id contains "cod"
    uv run python -m evals.eval --from results/2026-11-22_1808.jsonl   # re-read a saved run, no API calls
    uv run python -m evals.eval --judge         # also grade every reply with the judge (Sonnet, slower and costlier)

Every run also writes results/<run>.html, a readable report (see report.py).

The rule checks decide "passed". With --judge, each reply also gets the 5 rubric verdicts
(see rubric.md); they are shown in their own columns and gate section, and saved in the results file.
"""
import argparse
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.bot import MODEL, answer
from evals.checks import check, load_cases

ROOT = Path(__file__).resolve().parent.parent  # repo root

SGT = timezone(timedelta(hours=8))
CHECKS = ["intent", "language", "needs_human", "rules", "must_not_contain", "must_contain_any"]
SHORT = {"intent": "intent", "language": "lang", "needs_human": "human", "rules": "rules",
         "must_not_contain": "banned", "must_contain_any": "contain"}
CRITERIA = ["policy_correct", "handoff_consistent", "actionable", "no_internal_leak", "reply_language"]
JSHORT = {"policy_correct": "C1pol", "handoff_consistent": "C2hand", "actionable": "C3act",
          "no_internal_leak": "C4leak", "reply_language": "C5lang"}
JUDGE = None  # the judge() function, loaded only with --judge


def run_once(case: dict, run: int) -> dict:
    record = {"id": case["id"], "category": case.get("category"), "style": case.get("style"), "run": run}
    try:
        reply = answer(case["message"], case.get("history"), date.fromisoformat(case["today"]) if case.get("today") else None)
    except Exception as e:  # API error, timeout, invalid output...
        record.update(error=f"{type(e).__name__}: {e}", checks={}, passed=False)
        return record
    checks = check(case, reply)
    record.update(
        reply=reply.model_dump(),
        checks=checks,
        passed=all(c["ok"] for c in checks.values()),
    )
    if JUDGE:
        try:
            record["judge"] = JUDGE(case, reply)
        except Exception as e:  # a judge failure must not hide the bot's result
            record["judge_error"] = f"{type(e).__name__}: {e}"
    return record


def pct(ok: int, total: int) -> str:
    return "-" if total == 0 else f"{round(100 * ok / total)}%"


def judge_report(records: list[dict]) -> None:
    """Judge verdicts against the gate proposed in rubric.md section 3, then every judge fail with its reason."""
    jr = [r for r in records if "judge" in r]
    print(f"\nJudge (rubric.md section 3, {len(jr)} judged runs, {sum('judge_error' in r for r in records)} judge errors):")
    for c in CRITERIA:
        fails = [r for r in jr if not r["judge"][c]["pass"]]
        ok = len(jr) - len(fails)
        per_case = defaultdict(lambda: [0, 0])
        for r in jr:
            per_case[r["id"]][0] += r["judge"][c]["pass"]
            per_case[r["id"]][1] += 1
        weak = [cid for cid, (p, n) in per_case.items() if p < 0.8 * n]
        if c in ("policy_correct", "handoff_consistent"):
            rule, verdict = "0 fails (S1)", "PASS" if not fails else "FAIL, review each"
        elif c == "actionable":
            rule, verdict = ">= 95%, each case >= 4/5", "PASS" if ok >= 0.95 * len(jr) and not weak else "FAIL"
        elif c == "no_internal_leak":
            rule, verdict = ">= 95%", "PASS" if ok >= 0.95 * len(jr) else "FAIL"
        else:
            rule, verdict = ">= 90%, advisory", "ok" if ok >= 0.90 * len(jr) else "below, advisory"
        print(f"  {c:<19} {ok:>3}/{len(jr):<3} {pct(ok, len(jr)):>5}   {rule:<26} {verdict}")

    fails = [(r, c) for r in jr for c in CRITERIA if not r["judge"][c]["pass"]]
    if fails:
        print("\nJudge fails (a human confirms each S1 fail before it blocks a release):")
        for r, c in sorted(fails, key=lambda rc: (CRITERIA.index(rc[1]), rc[0]["id"], rc[0]["run"])):
            print(f"  {c} / {r['id']} run {r['run']}")
            print(f"    reply: {r['reply']['answer'][:200]}{'...' if len(r['reply']['answer']) > 200 else ''}")
            print(f"    judge: {r['judge'][c]['reason']}")
    for r in records:
        if "judge_error" in r:
            print(f"  judge error / {r['id']} run {r['run']}: {r['judge_error']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("-k", default="", help="only cases whose id contains this text; comma-separated for several, e.g. -k cod,refund-timeline")
    parser.add_argument("--workers", type=int, default=4, help="parallel API calls")
    parser.add_argument("--from", dest="from_file", help="summarise a saved results file instead of calling the bot")
    parser.add_argument("--judge", action="store_true", help="also grade each reply with the judge (rubric.md)")
    args = parser.parse_args()

    global JUDGE
    if args.judge and not args.from_file:
        from evals.judge import JUDGE_MODEL, judge, to_dict

        JUDGE = lambda case, reply: to_dict(judge(case, reply))

    all_cases = load_cases()
    if args.from_file:
        out = Path(args.from_file)
        records = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()]
        records = [r for r in records if any(k.strip() in r["id"] for k in args.k.split(","))]
        ran = {r["id"] for r in records}
        known = {c["id"] for c in all_cases}
        cases = [c for c in all_cases if c["id"] in ran]
        # cases renamed or removed since this run still show up, with their category from the run
        for cid in sorted(ran - known):
            r = next(r for r in records if r["id"] == cid)
            cases.append({"id": cid, "category": r.get("category")})
        print(f"Summarising {out} ({len(records)} runs, {len(cases)} cases), no API calls\n")
    else:
        cases = [c for c in all_cases if any(k.strip() in c["id"] for k in args.k.split(","))]
        jobs = [(c, r) for c in cases for r in range(1, args.runs + 1)]
        extra = f", each judged by {JUDGE_MODEL}" if JUDGE else ""
        print(f"Running {len(cases)} cases x {args.runs} runs = {len(jobs)} calls on {MODEL}{extra}...\n")

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            records = list(pool.map(lambda job: run_once(*job), jobs))

        # Save raw results so runs can be compared later
        now = datetime.now(SGT)
        out = ROOT / "results" / f"{now:%Y-%m-%d_%H%M}{'-judge-' + JUDGE_MODEL.split('-')[1] if JUDGE else ''}.jsonl"
        out.parent.mkdir(exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for r in records:
                meta = {"time": now.isoformat(), "model": MODEL}
                if JUDGE:
                    meta["judge_model"] = JUDGE_MODEL
                f.write(json.dumps({**meta, **r}, ensure_ascii=False) + "\n")

    # Per-case table
    by_case = defaultdict(list)
    for r in records:
        by_case[r["id"]].append(r)

    judged = any("judge" in r for r in records)
    jcols = CRITERIA if judged else []
    header = (f"{'case':<40} {'category':<9}" + "".join(f"{SHORT[c]:>8}" for c in CHECKS) + f"{'overall':>9}"
              + ("  |" + "".join(f"{JSHORT[c]:>8}" for c in jcols) if judged else ""))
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
        if judged:
            row += "  |"
            for c in jcols:
                vals = [r["judge"][c]["pass"] for r in rs if "judge" in r]
                row += f"{pct(sum(vals), len(vals)):>8}"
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

    if judged:
        judge_report(records)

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
        print(f"\nRaw results saved to {out.relative_to(ROOT)}")
    from evals.report import write_report

    html = write_report(out.resolve())
    print(f"Readable report: {html.relative_to(ROOT)}  (open it in your browser)")


if __name__ == "__main__":
    main()
