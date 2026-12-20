"""Keep evals/data/labels.jsonl (what calibrate.py reads) and evals/data/labels-sheet.csv (what you edit) in sync.

Usage:
    uv run python -m evals.sync_labels              # check: list every difference, change nothing
    uv run python -m evals.sync_labels --from-csv   # you edited the CSV: copy labels and comments into labels.jsonl
    uv run python -m evals.sync_labels --to-csv     # labels.jsonl changed: rebuild the CSV from it

Only labels (C1 to C5, pass/fail) and comments move from the CSV to the jsonl. The message, note and
reply always come from labels.jsonl, so an accidental edit to them in the CSV can't corrupt the data.
Rows are matched by id + run.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # repo root
JSONL = ROOT / "evals" / "data" / "labels.jsonl"
CSV = ROOT / "evals" / "data" / "labels-sheet.csv"
CRITERIA = ["policy_correct", "handoff_consistent", "actionable", "no_internal_leak", "reply_language"]
COLUMNS = (
    ["n", "id", "file", "run", "customer_message", "case_note", "bot_needs_human", "bot_reply"]
    + [f"C{i}_{c}" for i, c in enumerate(CRITERIA, 1)]
    + ["comment"]
)
PASS = {"pass", "p", "true", "v", "✓", "1", "yes"}
FAIL = {"fail", "f", "false", "x", "✗", "0", "no"}


def short(results_file: str) -> str:
    # Full date and time, so runs at the same time on different days don't collide (calibrate.py also keys on the full file).
    return Path(results_file).stem  # results/2026-11-22_1743.jsonl -> 2026-11-22_1743


def key(r: dict) -> tuple:
    """One labelled reply: case id, source run file, run. id + run alone is not unique
    (courier-status-done run 1 is labelled from both the 17:43 and the 18:08 runs)."""
    return (r["id"], short(r["results_file"]), r["run"])


def read_jsonl() -> list[dict]:
    return [json.loads(l) for l in JSONL.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(rows: list[dict]) -> None:
    JSONL.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def read_csv() -> dict:
    """{(id, run): {"labels": {...}, "comment": str, "line": n}}; exits on a value it can't read."""
    out, errors = {}, []
    with CSV.open(encoding="utf-8-sig", newline="") as f:  # utf-8-sig: Excel/Numbers may add a BOM
        for line, row in enumerate(csv.DictReader(f), start=2):
            if not (row.get("id") or "").strip():
                continue
            labels = {}
            for i, c in enumerate(CRITERIA, 1):
                v = (row.get(f"C{i}_{c}") or "").strip().lower()
                if v in PASS:
                    labels[c] = True
                elif v in FAIL:
                    labels[c] = False
                else:
                    errors.append(f"line {line} ({row['id']}): C{i}_{c} is {v!r}, expected pass or fail")
            k = (row["id"].strip(), (row.get("file") or "").strip(), int(row["run"]))
            if k in out:
                errors.append(f"line {line}: {k[0]} file {k[1]} run {k[2]} appears twice")
            out[k] = {"labels": labels, "comment": (row.get("comment") or "").strip(), "line": line}
    if errors:
        sys.exit("CSV has problems, nothing changed:\n  " + "\n  ".join(errors))
    return out


def diff(rows: list[dict], sheet: dict) -> list[str]:
    changes = []
    keys = {key(r) for r in rows}
    for r in rows:
        s = sheet.get(key(r))
        if s is None:
            changes.append(f"{r['id']} run {r['run']} ({short(r['results_file'])}): in labels.jsonl but not in the CSV")
            continue
        for c in CRITERIA:
            if r["labels"][c] != s["labels"][c]:
                j, v = ("pass" if r["labels"][c] else "fail"), ("pass" if s["labels"][c] else "fail")
                changes.append(f"{r['id']} run {r['run']} ({short(r['results_file'])}): {c}  jsonl={j}  csv={v}")
        if r.get("comment", "") != s["comment"]:
            changes.append(f"{r['id']} run {r['run']} ({short(r['results_file'])}): comment differs\n    jsonl: {r.get('comment', '')!r}\n    csv:   {s['comment']!r}")
    for (i, f, run), s in sheet.items():
        if (i, f, run) not in keys:
            changes.append(f"{i} file {f} run {run}: in the CSV (line {s['line']}) but not in labels.jsonl; add new rows to labels.jsonl first")
    return changes


def to_csv(rows: list[dict]) -> None:
    with CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for n, r in enumerate(rows, 1):
            w.writerow(
                [n, r["id"], short(r["results_file"]), r["run"], r["message"], r.get("note", ""), str(r["needs_human"]).upper(), r["answer"]]
                + ["pass" if r["labels"][c] else "fail" for c in CRITERIA]
                + [r.get("comment", "")]
            )


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--from-csv", action="store_true", help="copy labels and comments from the CSV into labels.jsonl")
    mode.add_argument("--to-csv", action="store_true", help="rebuild the CSV from labels.jsonl")
    args = parser.parse_args()

    rows = read_jsonl()
    if args.to_csv:
        to_csv(rows)
        print(f"Wrote {CSV.relative_to(ROOT)} from labels.jsonl ({len(rows)} rows).")
        return

    sheet = read_csv()
    changes = diff(rows, sheet)
    if not changes:
        print(f"In sync: {len(rows)} rows, labels and comments match.")
        return
    print(f"{len(changes)} difference(s):")
    for c in changes:
        print(f"- {c}")
    if not args.from_csv:
        print("\nNothing changed. Run with --from-csv to take the CSV's version, or --to-csv to take labels.jsonl's.")
        return

    if any("but not in labels.jsonl" in c for c in changes):
        sys.exit("\nNot applied: the CSV has rows labels.jsonl doesn't. Add them to labels.jsonl first.")
    for r in rows:
        s = sheet.get(key(r))
        if s:
            r["labels"] = s["labels"]
            r["comment"] = s["comment"]
    write_jsonl(rows)
    print(f"\nUpdated labels.jsonl. Now re-score: uv run python -m evals.calibrate --from results/<calibration file>.jsonl")


if __name__ == "__main__":
    main()
