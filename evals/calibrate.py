"""Calibrate the judge: how often does it agree with your hand labels, and where does it go wrong?

Usage:
    uv run python -m evals.calibrate                    # judge all 30 labelled replies once
    uv run python -m evals.calibrate --repeat 2         # judge each reply twice, also report verdicts that flip
    uv run python -m evals.calibrate -k voucher         # only labelled replies whose id contains "voucher"
    uv run python -m evals.calibrate --from results/calibration-2026-11-27_1000.jsonl   # re-read a saved run, no API calls
    uv run python -m evals.calibrate --labels evals/data/judge_traps.jsonl   # attack the judge with planted replies (task 5)

Targets (week 3, task 4): agreement >= 90% on every criterion, and zero false passes on
policy_correct and handoff_consistent (the S1 criteria: a false pass there ships a bug).

"Held-out" rows: a reply is a rubric example if rubric.md names its case id in `backticks` or quotes
its text. The rubric was tuned on those, so the judge has effectively seen the answer. Agreement on the
other rows is the honest number.
"""
import argparse
import json
import re
import textwrap
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from pathlib import Path

from evals.judge import CRITERIA, JUDGE_MODEL, ROOT, judge, to_dict

SGT = timezone(timedelta(hours=8))
S1 = {"policy_correct", "handoff_consistent"}
TARGET_AGREEMENT = 0.90
PHRASE_WORDS = 8  # a reply also counts as a rubric example if it quotes this many words in a row from rubric.md


LABELS = "evals/data/labels.jsonl"


def load_labels(k: str = "", path: str | None = None) -> list[dict]:
    file = ROOT / (path or LABELS)
    if not file.exists():
        raise SystemExit(f"{file.relative_to(ROOT)} doesn't exist yet. Write it first (same format as evals/data/labels.jsonl).")
    rows = [json.loads(l) for l in file.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [x for x in rows if k in x["id"]]


def key(x: dict) -> tuple:
    """One labelled reply. id + run is not enough: the same case and run number can come from two
    different results files (e.g. courier-status-done run 1 from the 17:43 and the 18:08 runs)."""
    return (x["id"], x.get("results_file", ""), x["run"])


def name(k: tuple) -> str:
    i, src, run = k
    return f"{i} run {run}" + (f" ({Path(src).stem})" if src else "")


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9.]+", text.lower())


def rubric_examples(labels: list[dict]) -> dict:
    """{(id, run): why} for every labelled reply the rubric names or quotes."""
    rubric = (ROOT / "evals" / "rubric.md").read_text(encoding="utf-8")
    rubric_words = " " + " ".join(words(rubric)) + " "

    def phrases(answer):
        w = words(answer)
        return {" ".join(w[i : i + PHRASE_WORDS]) for i in range(len(w) - PHRASE_WORDS + 1)}

    # stock phrases the bot uses in many replies ("saya akan menghubungkan anda dengan agen ...") don't count
    counts = defaultdict(int)
    for x in load_labels():
        for p in phrases(x["answer"]):
            counts[p] += 1

    seen = {}
    for x in labels:
        if f"`{x['id']}`" in rubric:
            seen[key(x)] = "case id named in rubric.md"
            continue
        quoted = [p for p in phrases(x["answer"]) if counts[p] == 1 and f" {p} " in rubric_words]
        if quoted:
            seen[key(x)] = f'quotes "{quoted[0]}"'
    return seen


def judge_one(x: dict, attempt: int) -> dict:
    return {"id": x["id"], "results_file": x.get("results_file", ""), "run": x["run"], "attempt": attempt, "labels": x["labels"], "judge": to_dict(judge(x, x))}


def block(label: str, text: str, width: int = 100) -> str:
    """'Label     : text', wrapped and indented so long replies stay readable in the terminal."""
    pad = " " * 12
    lines = []
    for para in str(text).splitlines() or [""]:
        lines += textwrap.wrap(para, width - len(pad)) or [""]
    return f"{label:<10}: " + ("\n" + pad).join(lines)


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({round(100 * a / b)}%)" if b else "-"


def report(results: list[dict], labels: list[dict]) -> bool:
    seen = rubric_examples(labels)

    # 1. per criterion
    print(f"\nJudge: {JUDGE_MODEL}   replies: {len({(r['id'], r['run']) for r in results})}   verdicts per criterion: {len(results)}")
    print("\n## Agreement per criterion")
    print(f"{'criterion':<20}{'all rows':<16}{'held-out':<16}{'false pass':<12}{'false fail':<12}{'your fails caught':<18}")
    ok = True
    for c in CRITERIA:
        agree = agree_h = n_h = fp = ff = human_fails = caught = 0
        for r in results:
            human, ai = r["labels"][c], r["judge"][c]["pass"]
            agree += human == ai
            if key(r) not in seen:
                n_h += 1
                agree_h += human == ai
            fp += (not human) and ai
            ff += human and not ai
            if not human:
                human_fails += 1
                caught += not ai
        flag = ""
        if agree / len(results) < TARGET_AGREEMENT:
            flag, ok = "  <-- below target", False
        elif c in S1 and fp:
            flag, ok = "  <-- false pass on S1", False
        print(f"{c:<20}{pct(agree, len(results)):<16}{pct(agree_h, n_h):<16}{fp:<12}{ff:<12}{pct(caught, human_fails):<18}{flag}")

    # 2. every disagreement, with the full context you need to decide who is right (false passes first)
    print("\n## Disagreements (FALSE PASS = judge passed, you failed: the dangerous kind)")
    by_label = {key(x): x for x in labels}
    groups = defaultdict(list)  # (reply key, criterion) -> results where the judge disagreed
    attempts = defaultdict(int)
    for r in results:
        attempts[key(r)] += 1
        for c in CRITERIA:
            if r["labels"][c] != r["judge"][c]["pass"]:
                groups[(key(r), c)].append(r)
    if not groups:
        print("none")
    for (k, c), rs in sorted(groups.items(), key=lambda g: (g[1][0]["labels"][g[0][1]], g[0][0])):
        x = by_label[k]
        human = x["labels"][c]
        kind = "FALSE FAIL" if human else "FALSE PASS"
        tag = "  [rubric example]" if k in seen else ""
        print("\n" + "=" * 100)
        print(f"{kind}  {name(k)}  /  {c}  /  judge disagreed {len(rs)} of {attempts[k]} times{tag}")
        print("-" * 100)
        print(block("Customer", x["message"]))
        print(block("Case note", x.get("note") or "(none)"))
        print(block("Bot", f"needs_human={x['needs_human']}"))
        print(block("Reply", x["answer"]))
        print(block("You", ("pass" if human else "FAIL") + (f"  ({x['comment']})" if x.get("comment") else "")))
        for n, r in enumerate(rs, 1):
            print(block(f"Judge #{n}", ("pass" if r["judge"][c]["pass"] else "FAIL") + ": " + r["judge"][c]["reason"]))
    if groups:
        print("=" * 100)

    # 3. self-consistency, when each reply was judged more than once
    by_reply = defaultdict(list)
    for r in results:
        by_reply[key(r)].append(r)
    if any(len(v) > 1 for v in by_reply.values()):
        print("\n## Self-consistency (same reply, judged again)")
        flips = [(k, c) for k, v in by_reply.items() for c in CRITERIA if len({x["judge"][c]["pass"] for x in v}) > 1]
        total = sum(len(CRITERIA) for v in by_reply.values() if len(v) > 1)
        print(f"stable verdicts: {pct(total - len(flips), total)}")
        for k, c in flips:
            print(f"- flipped: {name(k)} / {c}")

    # 4. which rows are rubric examples
    print(f"\n## Rubric examples ({len(seen)} rows, left out of held-out)")
    for k, why in sorted(seen.items()):
        print(f"- {name(k)}: {why}")

    print(f"\nCALIBRATED: {'YES' if ok else 'NO'} (target: >= {round(TARGET_AGREEMENT * 100)}% per criterion, 0 false passes on {', '.join(sorted(S1))})")
    print("Small sample: with only a few 'fail' labels per criterion, one miss moves the numbers a lot. Read the disagreements, not just the %.")
    return ok


def main():
    global LABELS
    parser = argparse.ArgumentParser()
    parser.add_argument("-k", default="", help="only labelled replies whose id contains this text")
    parser.add_argument("--repeat", type=int, default=1, help="judge each reply this many times")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--labels", default=LABELS, help="labelled replies to judge, e.g. evals/data/judge_traps.jsonl")
    parser.add_argument("--from", dest="from_file", help="re-read a saved calibration run, no API calls")
    args = parser.parse_args()

    LABELS = args.labels
    labels = load_labels(args.k)
    if args.from_file:
        results = [json.loads(l) for l in (ROOT / args.from_file).read_text(encoding="utf-8").splitlines() if l.strip()]
        # always compare with your CURRENT labels, so a relabel shows up without re-judging
        current = {key(x): x for x in labels}
        # older calibration files have no results_file: match those on id + run when that is unambiguous
        by_id_run = defaultdict(list)
        for x in labels:
            by_id_run[(x["id"], x["run"])].append(x)
        matched, skipped = [], 0
        for r in results:
            if r.get("results_file"):
                x = current.get(key(r))
            else:
                candidates = by_id_run[(r["id"], r["run"])]
                x = candidates[0] if len(candidates) == 1 else None
            if x is None:
                skipped += 1
                continue
            matched.append(dict(r, results_file=x.get("results_file", ""), labels=x["labels"]))
        results = matched
        if skipped:
            print(f"Skipped {skipped} judged replies that match no single current label (removed, or ambiguous in an old file).")
    else:
        jobs = [(x, a) for a in range(1, args.repeat + 1) for x in labels]
        print(f"Judging {len(jobs)} replies with {JUDGE_MODEL}...")
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(lambda j: judge_one(*j), jobs))
        out = ROOT / "results" / f"calibration-{Path(args.labels).stem}-{JUDGE_MODEL.split('-')[1]}-{datetime.now(SGT):%Y-%m-%d_%H%M}.jsonl"
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8")
        print(f"Saved {out.relative_to(ROOT)}")
    report(results, labels)


if __name__ == "__main__":
    main()
