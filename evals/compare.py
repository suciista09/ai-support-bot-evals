"""Compare a run with a baseline run, so you only review what got worse.

    uv run python -m evals.compare results/<new>.jsonl                      # vs results/baseline.jsonl
    uv run python -m evals.compare results/<new>.jsonl --baseline results/<old>.jsonl

A case passes a run when every code check and every judge criterion passes
(after human overrules in <run>.review.json, if there is one).
The bot is not deterministic, so a 1-run drop is noise. A case is flagged when
it drops by DROP runs or more. 1-run dips are counted but not listed.
No API calls.
"""
import argparse
from collections import defaultdict
from pathlib import Path

from evals.report import CRITERIA, apply_reviews, load, load_reviews

DROP = 2  # runs out of 5


def summarise(path: Path):
    recs = apply_reviews(load(path), load_reviews(path))
    case = defaultdict(lambda: [0, 0])                  # id -> [passed runs, runs]
    check = defaultdict(lambda: defaultdict(lambda: [0, 0]))  # id -> check -> [ok, n]
    for r in recs:
        oks = {n: c["ok"] for n, c in r.get("checks", {}).items()}
        oks.update({c: r["judge"][c]["pass"] for c in CRITERIA if "judge" in r})
        case[r["id"]][0] += all(oks.values())
        case[r["id"]][1] += 1
        for n, ok in oks.items():
            check[r["id"]][n][0] += ok
            check[r["id"]][n][1] += 1
    return case, check


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("new")
    ap.add_argument("--baseline", default="results/baseline.jsonl")
    a = ap.parse_args()
    bc, bk = summarise(Path(a.baseline))
    nc, nk = summarise(Path(a.new))

    flagged, better, dips = [], [], 0
    for cid in sorted(nc):
        if cid not in bc:
            continue
        (bp, bn), (np_, nn) = bc[cid], nc[cid]
        drop = round(bp / bn * nn) - np_  # scale if run counts differ
        if drop >= DROP:
            worse = [n for n, (ok, k) in nk[cid].items() if ok / k < bk[cid].get(n, [1, 1])[0] / bk[cid].get(n, [1, 1])[1]]
            flagged.append((cid, f"{bp}/{bn}", f"{np_}/{nn}", ", ".join(worse) or "-"))
        elif drop == 1:
            dips += 1
        elif np_ / nn > bp / bn:
            better.append(cid)

    tb, nb = sum(p for p, _ in bc.values()), sum(n for _, n in bc.values())
    tn, nn = sum(p for p, _ in nc.values()), sum(n for _, n in nc.values())
    print(f"Overall: {tb}/{nb} ({100*tb//nb}%) -> {tn}/{nn} ({100*tn//nn}%)")
    print(f"New cases (no baseline): {', '.join(sorted(set(nc) - set(bc))) or 'none'}")
    print(f"Improved: {len(better)} cases. 1-run dips (noise, not listed): {dips}\n")
    if not flagged:
        print(f"No regressions (no case dropped by {DROP}+ runs). Nothing to review.")
        return
    print(f"REVIEW these {len(flagged)} cases (dropped {DROP}+ runs):")
    print(f"{'case':<40} {'before':>7} {'after':>7}  got worse")
    for row in flagged:
        print(f"{row[0]:<40} {row[1]:>7} {row[2]:>7}  {row[3]}")


if __name__ == "__main__":
    main()
