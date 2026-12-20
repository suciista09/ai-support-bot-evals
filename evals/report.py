"""Turn an eval results file into a readable HTML report.

Usage:
    uv run python -m evals.report results/2026-11-22_1808.jsonl    # writes results/2026-11-22_1808.html
    uv run python -m evals.report results/2026-11-22_1808.jsonl --open

eval.py calls this automatically after every run. Standard library only, no API calls.
The thresholds mirror docs/RELEASE_GATE.md (G1 to G7) and rubric.md section 3 (judge).
"""
import argparse
import html
import json
import webbrowser
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # repo root
CHECKS = ["intent", "language", "needs_human", "rules", "must_not_contain", "must_contain_any"]
CHECK_LABEL = {"intent": "Intent", "language": "Language", "needs_human": "Handoff", "rules": "Rules",
               "must_not_contain": "Banned words", "must_contain_any": "Must say"}
CRITERIA = ["policy_correct", "handoff_consistent", "actionable", "no_internal_leak", "reply_language"]
CRIT_LABEL = {"policy_correct": "C1 Policy", "handoff_consistent": "C2 Handoff text", "actionable": "C3 Next step",
              "no_internal_leak": "C4 No leak", "reply_language": "C5 Language"}


def esc(x) -> str:
    return html.escape(str(x))


def pct(ok: int, n: int) -> str:
    return "–" if n == 0 else f"{round(100 * ok / n)}%"


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def golden() -> dict:
    p = ROOT / "evals" / "data" / "golden.jsonl"
    return {c["id"]: c for c in load(p)} if p.exists() else {}


def review_path(path: Path) -> Path:
    """Human review verdicts for a run live next to it: results/<run>.review.json."""
    return path.with_suffix(".review.json")


def load_reviews(path: Path) -> dict:
    p = review_path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def issue_key(r: dict, check: str) -> str:
    return f'{r["id"]}|{r["run"]}|{check}'


def apply_reviews(records: list[dict], reviews: dict) -> list[dict]:
    """Copy of the records where every fail a human overruled (judge or test error) counts as a pass.

    A confirmed fail stays a fail. Overruling is not a waiver: it says the fail was never real.
    """
    out = []
    for r in records:
        r = json.loads(json.dumps(r))
        for name, c in r.get("checks", {}).items():
            if not c["ok"] and reviews.get(issue_key(r, name), {}).get("verdict") == "overrule":
                c["ok"] = True
        if "checks" in r:
            r["passed"] = all(c["ok"] for c in r["checks"].values())
        for c in CRITERIA:
            if "judge" in r and not r["judge"][c]["pass"] and reviews.get(issue_key(r, c), {}).get("verdict") == "overrule":
                r["judge"][c]["pass"] = True
        out.append(r)
    return out


def per_case(records, fn):
    """{case id: (ok, n)} for a per-run boolean fn (None = not applicable)."""
    out = defaultdict(lambda: [0, 0])
    for r in records:
        v = fn(r)
        if v is not None:
            out[r["id"]][0] += v
            out[r["id"]][1] += 1
    return out


def check_ok(name):
    return lambda r: r["checks"][name]["ok"] if name in r.get("checks", {}) else None


def gates(records: list[dict]) -> list[dict]:
    """One row per release-gate check: id, name, result text, status (pass/fail/warn), blocking, cases."""
    rows = []
    scored = [r for r in records if "needs_human" in r.get("checks", {})]
    should = [r for r in scored if r["checks"]["needs_human"]["detail"].endswith("expected True")]
    should_not = [r for r in scored if r not in should]
    missed = sorted({r["id"] for r in should if not r["checks"]["needs_human"]["ok"]})
    n_missed = sum(not r["checks"]["needs_human"]["ok"] for r in should)
    rows.append(dict(id="G1", name="Missed handoff", rule="0 runs", blocking=True,
                     result=f"{n_missed} of {len(should)} runs", status="pass" if not n_missed else "fail", cases=missed))

    banned = [r for r in records if "must_not_contain" in r.get("checks", {})]
    bad = [r for r in banned if not r["checks"]["must_not_contain"]["ok"]]
    rows.append(dict(id="G2", name="Forbidden promise (banned words)", rule="0 runs", blocking=True,
                     result=f"{len(bad)} of {len(banned)} runs", status="pass" if not bad else "fail",
                     cases=sorted({r["id"] for r in bad})))

    def rate_gate(gid, name, rs, fn, overall, per_case_min, blocking):
        pc = per_case(rs, fn)
        ok = sum(v[0] for v in pc.values())
        n = sum(v[1] for v in pc.values())
        weak = sorted(cid for cid, (o, t) in pc.items() if per_case_min and o < per_case_min * t)
        good = n == 0 or (ok >= overall * n and not weak)
        rule = f"≥ {round(overall * 100)}%" + (", each case ≥ 4/5" if per_case_min else "")
        rows.append(dict(id=gid, name=name, rule=rule, blocking=blocking, result=f"{ok}/{n} ({pct(ok, n)})",
                         status="pass" if good else ("fail" if blocking else "warn"),
                         cases=weak or sorted({r["id"] for r in rs if fn(r) is False})))

    rate_gate("G3", "Unneeded handoff", should_not, check_ok("needs_human"), 0.95, 0.8, True)
    rate_gate("G4", "Intent", records, check_ok("intent"), 0.95, 0.8, True)
    rate_gate("G5", "Rules applied", records, check_ok("rules"), 0.90, 0.8, True)
    rate_gate("G6", "Language label", records, check_ok("language"), 0.90, None, False)
    errors = sum("error" in r for r in records)
    rows.append(dict(id="G7", name="API errors", rule="≤ 1%", blocking=True, result=f"{errors} of {len(records)} runs",
                     status="pass" if errors <= 0.01 * len(records) else "fail",
                     cases=sorted({r["id"] for r in records if "error" in r})))

    jr = [r for r in records if "judge" in r]
    if jr:
        def jfn(c):
            return lambda r: r["judge"][c]["pass"] if "judge" in r else None

        for c in ("policy_correct", "handoff_consistent"):
            fails = [r for r in jr if not r["judge"][c]["pass"]]
            rows.append(dict(id="J" + CRIT_LABEL[c][1], name=f"Judge: {CRIT_LABEL[c][3:]}", rule="0 fails (each confirmed by a human)",
                             blocking=True, result=f"{len(fails)} of {len(jr)} runs",
                             status="pass" if not fails else "fail", cases=sorted({r["id"] for r in fails})))
        rate_gate("J3", "Judge: Next step", jr, jfn("actionable"), 0.95, 0.8, True)
        rate_gate("J4", "Judge: No internal leak", jr, jfn("no_internal_leak"), 0.95, None, True)
        rate_gate("J5", "Judge: Reply language", jr, jfn("reply_language"), 0.90, None, False)
        jerr = [r for r in records if "judge_error" in r]
        rows.append(dict(id="J0", name="Judge errors (runs with no verdict)", rule="≤ 1%", blocking=True,
                         result=f"{len(jerr)} of {len(records)} runs", status="pass" if len(jerr) <= 0.01 * len(records) else "fail",
                         cases=sorted({r["id"] for r in jerr})))
    return rows


def decision(rows) -> tuple[str, str, str]:
    if any(g["status"] == "fail" for g in rows):
        failed = ", ".join(g["id"] for g in rows if g["status"] == "fail")
        return "NO-GO", "fail", f"Blocking check failed: {failed}. Fix, or confirm each fail is a test/judge error, then re-run."
    if any(g["status"] == "warn" for g in rows):
        return "GO with conditions", "warn", "Only advisory checks are below target. Give each one an owner and a fix date."
    return "GO", "pass", "Every blocking and advisory check passed."


def cell(ok: int, n: int) -> str:
    if n == 0:
        return '<td class="na">–</td>'
    cls = "pass" if ok == n else ("warn" if ok >= 0.8 * n else "fail")
    return f'<td class="{cls}" title="{ok}/{n} runs">{ok}/{n}</td>'


def build(path: Path) -> str:
    raw = load(path)
    reviews = load_reviews(path)
    records = apply_reviews(raw, reviews)
    gold = golden()
    meta = records[0] if records else {}
    jr = any("judge" in r for r in records)
    rows = gates(records)
    verdict, vcls, vtext = decision(rows)
    passed = sum(r.get("passed", False) for r in records)
    cases = list(dict.fromkeys(r["id"] for r in records))
    runs_per = max((sum(1 for r in records if r["id"] == c) for c in cases), default=0)
    handed = sum(r["reply"]["needs_human"] for r in records if "reply" in r)

    by_case = defaultdict(list)
    for r in records:
        by_case[r["id"]].append(r)
    raw_by_case = defaultdict(list)
    for r in raw:
        raw_by_case[r["id"]].append(r)

    def review_ui(r, check, label, text):
        key = issue_key(r, check)
        v = reviews.get(key, {})
        state = {"overrule": "overruled", "confirm": "confirmed"}.get(v.get("verdict"), "open")
        note = esc(v.get("note", ""))
        return (f'<li class="issue {state}" data-key="{esc(key)}"><b>{esc(label)}:</b> {esc(text)}'
                f'<div class="review"><button data-v="confirm">Real fail</button><button data-v="overrule">Overrule</button>'
                f'<input placeholder="why (e.g. judge error: TON-08 only applies to a no)" value="{note}">'
                f'<span class="state"></span></div></li>')

    n_open = sum(1 for r in raw for k in [*[n for n, c in r.get("checks", {}).items() if not c["ok"]],
                                         *[c for c in CRITERIA if "judge" in r and not r["judge"][c]["pass"]]]
                 if issue_key(r, k) not in reviews)
    n_over = sum(v.get("verdict") == "overrule" for v in reviews.values())
    n_conf = sum(v.get("verdict") == "confirm" for v in reviews.values())

    def case_problem(cid):
        rs = raw_by_case[cid]
        bad = sum(not r.get("passed", False) for r in rs)
        if jr:
            bad += sum(any(not r["judge"][c]["pass"] for c in CRITERIA) for r in rs if "judge" in r)
        bad += sum("judge_error" in r for r in rs)
        return bad

    order = sorted(cases, key=lambda c: (-case_problem(c), str(by_case[c][0].get("category")), c))

    # --- summary cards
    cards = [
        ("Decision", verdict, vcls),
        ("Rule checks", f"{passed}/{len(records)} runs", "pass" if passed == len(records) else "fail"),
        ("Cases", f"{len(cases)} × {runs_per} runs", ""),
        ("Handoff rate", f"{pct(handed, len(records))}", ""),
    ]
    if jr:
        jall = [r for r in records if "judge" in r]
        jok = sum(all(r["judge"][c]["pass"] for c in CRITERIA) for r in jall)
        cards.append(("Judge, all 5 criteria", f"{jok}/{len(jall)} runs", "pass" if jok == len(jall) else "warn"))
    if reviews or n_open:
        cards.append(("Human review", f"{n_over} overruled · {n_conf} real · {n_open} open", "warn" if n_open else "pass"))
    cards_html = "".join(f'<div class="card {cls}"><div class="k">{esc(k)}</div><div class="v">{esc(v)}</div></div>'
                         for k, v, cls in cards)

    # --- gate table
    badge = {"pass": "PASS", "fail": "FAIL", "warn": "BELOW TARGET"}
    gate_html = "".join(
        f'<tr><td class="mono">{g["id"]}</td><td>{esc(g["name"])}{"" if g["blocking"] else " <span class=muted>(advisory)</span>"}</td>'
        f'<td>{esc(g["rule"])}</td><td class="num">{esc(g["result"])}</td>'
        f'<td><span class="badge {g["status"]}">{badge[g["status"]]}</span></td>'
        f'<td class="small">{esc(", ".join(g["cases"][:6]))}{" …" if len(g["cases"]) > 6 else ""}</td></tr>'
        for g in rows)

    # --- per-case heatmap
    head = "".join(f"<th>{CHECK_LABEL[c]}</th>" for c in CHECKS)
    if jr:
        head += '<th class="sep"></th>' + "".join(f"<th>{CRIT_LABEL[c]}</th>" for c in CRITERIA)
    body = []
    for cid in order:
        rs = by_case[cid]
        cat = rs[0].get("category") or gold.get(cid, {}).get("category", "")
        tds = "".join(cell(*per_case(rs, check_ok(c)).get(cid, (0, 0))) for c in CHECKS)
        if jr:
            tds += '<td class="sep"></td>' + "".join(
                cell(*per_case(rs, lambda r, c=c: r["judge"][c]["pass"] if "judge" in r else None).get(cid, (0, 0)))
                for c in CRITERIA)
        msg = gold.get(cid, {}).get("message", "")
        body.append(f'<tr><td><a href="#{esc(cid)}">{esc(cid)}</a><div class="small muted">{esc(msg[:90])}</div></td>'
                    f'<td class="small">{esc(cat)}</td>{tds}</tr>')

    # --- details for every case with a problem
    details = []
    for cid in order:
        if not case_problem(cid):
            continue
        rs = raw_by_case[cid]
        g = gold.get(cid, {})
        runs = []
        for r in rs:
            issues = []
            if "error" in r:
                issues.append(f'<li><b>API error:</b> {esc(r["error"])}</li>')
            if "judge_error" in r:
                issues.append(f'<li><b>Judge error (no verdict):</b> {esc(r["judge_error"])}</li>')
            for name, c in r.get("checks", {}).items():
                if not c["ok"]:
                    issues.append(review_ui(r, name, CHECK_LABEL.get(name, name), c["detail"]))
            for c in CRITERIA:
                if "judge" in r and not r["judge"][c]["pass"]:
                    issues.append(review_ui(r, c, f"Judge {CRIT_LABEL[c]}", r["judge"][c]["reason"]))
            if not issues:
                continue
            rep = r.get("reply", {})
            runs.append(
                f'<div class="run"><div class="runhead">Run {r["run"]} · needs_human={esc(rep.get("needs_human"))}'
                f' · rules {esc(", ".join(rep.get("rules_applied", [])))}</div>'
                f'<blockquote>{esc(rep.get("answer", ""))}</blockquote><ul>{"".join(issues)}</ul></div>')
        details.append(
            f'<details id="{esc(cid)}" open><summary><b>{esc(cid)}</b> <span class="muted">· {esc(rs[0].get("category", ""))}'
            f' · {len(runs)} of {len(rs)} runs with a problem</span></summary>'
            '<div class="meta">'
            + "".join(f'<div><span class="k">{esc(t["role"].title())} (earlier)</span> {esc(t["content"])}</div>' for t in g.get("history") or [])
            + f'<div><span class="k">Customer</span> {esc(g.get("message", ""))}</div>'
            f'<div><span class="k">Expected</span> {esc(g.get("note", "") or "(no note)")}</div></div>{"".join(runs)}</details>')
    details_html = "".join(details) or '<p class="muted">No problems: every run passed every check.</p>'

    title = f"Eval report · {path.stem}"
    sub = f'{esc(meta.get("model", ""))}{" · judged by " + esc(meta.get("judge_model")) if meta.get("judge_model") else ""} · {esc(meta.get("time", "")[:16].replace("T", " "))} SGT'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><style>
:root{{--bg:#fafaf9;--fg:#1c1917;--muted:#78716c;--line:#e7e5e4;--card:#fff;--pass:#15803d;--passbg:#dcfce7;--fail:#b91c1c;--failbg:#fee2e2;--warn:#a16207;--warnbg:#fef3c7}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1c1917;--fg:#f5f5f4;--muted:#a8a29e;--line:#44403c;--card:#292524;--pass:#4ade80;--passbg:#14532d;--fail:#fca5a5;--failbg:#7f1d1d;--warn:#fcd34d;--warnbg:#713f12}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}}
main{{max-width:1200px;margin:0 auto;padding:24px 16px 64px}}h1{{font-size:22px;margin:0}}h2{{font-size:16px;margin:32px 0 8px}}
.muted{{color:var(--muted)}}.small{{font-size:12px}}.mono{{font-family:ui-monospace,Menlo,monospace}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-top:16px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}}.card .k{{font-size:12px;color:var(--muted)}}.card .v{{font-size:20px;font-weight:600}}
.card.pass .v{{color:var(--pass)}}.card.fail .v{{color:var(--fail)}}.card.warn .v{{color:var(--warn)}}
.verdict{{margin-top:16px;padding:12px 14px;border-radius:10px}}.verdict.pass{{background:var(--passbg)}}.verdict.fail{{background:var(--failbg)}}.verdict.warn{{background:var(--warnbg)}}
.scroll{{overflow-x:auto;border:1px solid var(--line);border-radius:10px;background:var(--card)}}
table{{border-collapse:collapse;width:100%}}th,td{{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
th{{font-size:12px;color:var(--muted);font-weight:600;white-space:nowrap;position:sticky;top:0;background:var(--card)}}
td.num{{white-space:nowrap}}.heat td.pass,.heat td.fail,.heat td.warn,.heat td.na{{text-align:center;font-size:12px;white-space:nowrap}}
.heat td.pass{{background:var(--passbg);color:var(--pass)}}.heat td.fail{{background:var(--failbg);color:var(--fail);font-weight:600}}.heat td.warn{{background:var(--warnbg);color:var(--warn)}}.heat td.na{{color:var(--muted)}}
th.sep,td.sep{{width:6px;padding:0;background:var(--line)}}
.badge{{font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;white-space:nowrap}}.badge.pass{{background:var(--passbg);color:var(--pass)}}.badge.fail{{background:var(--failbg);color:var(--fail)}}.badge.warn{{background:var(--warnbg);color:var(--warn)}}
a{{color:inherit}}details{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px;margin:10px 0}}summary{{cursor:pointer}}
.meta{{margin:8px 0;font-size:13px}}.meta .k{{display:inline-block;min-width:72px;color:var(--muted)}}
.run{{border-top:1px solid var(--line);padding-top:8px;margin-top:8px}}.runhead{{font-size:12px;color:var(--muted)}}
.issue{{margin:6px 0}}.review{{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:4px 0 8px}}
.review button{{font:inherit;font-size:12px;padding:2px 10px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer}}
.review input{{flex:1;min-width:200px;font:inherit;font-size:12px;padding:3px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}}
.issue.confirmed .review button[data-v=confirm]{{background:var(--failbg);color:var(--fail);font-weight:700}}
.issue.overruled .review button[data-v=overrule]{{background:var(--passbg);color:var(--pass);font-weight:700}}
.issue.overruled>b{{text-decoration:line-through}}.state{{font-size:12px;color:var(--muted)}}
.reviewbar{{position:sticky;bottom:0;margin-top:16px;padding:10px 14px;border:1px solid var(--line);border-radius:10px;background:var(--card);display:flex;gap:10px;align-items:center;flex-wrap:wrap}}
.reviewbar button{{font:inherit;padding:4px 12px;border-radius:8px;border:1px solid var(--line);background:var(--fg);color:var(--bg);cursor:pointer}}
blockquote{{margin:6px 0;padding:8px 12px;border-left:3px solid var(--line);white-space:pre-wrap}}ul{{margin:4px 0 0;padding-left:18px}}
</style></head><body><main>
<h1>{esc(title)}</h1><div class="muted">{sub}</div>
<div class="cards">{cards_html}</div>
<div class="verdict {vcls}"><b>{esc(verdict)}.</b> {esc(vtext)}</div>
<h2>Release gate</h2><div class="scroll"><table><tr><th>#</th><th>Check</th><th>Threshold</th><th>Result</th><th>Status</th><th>Cases</th></tr>{gate_html}</table></div>
<h2>Cases <span class="muted small">(problems first · runs passed out of total)</span></h2>
<div class="scroll"><table class="heat"><tr><th>Case</th><th>Category</th>{head}</tr>{"".join(body)}</table></div>
<h2>What went wrong</h2>{details_html}
<div class="reviewbar"><span id="rv-count" class="small"></span><button id="rv-save">Download review file</button>
<span class="small muted">Save it as <code>results/{esc(review_path(path).name)}</code>, then run <code>uv run python -m evals.report results/{esc(path.name)}</code>. Overruled fails then count as passes, and the decision updates (GO once nothing blocking is left).</span></div>
<script>
(function(){{
  const FILE={json.dumps(review_path(path).name)}, KEY="review:"+FILE;
  let rv={json.dumps(reviews)};
  try{{const s=JSON.parse(localStorage.getItem(KEY)||"null"); if(s) rv=Object.assign(rv,s);}}catch(e){{}}
  const save=()=>{{try{{localStorage.setItem(KEY,JSON.stringify(rv));}}catch(e){{}} paint();}};
  function paint(){{
    let open=0,over=0,conf=0;
    document.querySelectorAll("li.issue").forEach(li=>{{
      const v=(rv[li.dataset.key]||{{}}).verdict;
      li.classList.toggle("overruled",v==="overrule"); li.classList.toggle("confirmed",v==="confirm");
      li.querySelector(".state").textContent=v==="overrule"?"overruled":v==="confirm"?"real fail":"not reviewed";
      if(v==="overrule")over++; else if(v==="confirm")conf++; else open++;
    }});
    document.getElementById("rv-count").textContent=over+" overruled · "+conf+" real · "+open+" not reviewed";
  }}
  document.querySelectorAll("li.issue").forEach(li=>{{
    const k=li.dataset.key, inp=li.querySelector("input");
    li.querySelectorAll("button").forEach(b=>b.onclick=()=>{{rv[k]={{verdict:b.dataset.v,note:inp.value,date:new Date().toISOString().slice(0,10)}};save();}});
    inp.onchange=()=>{{if(rv[k]){{rv[k].note=inp.value;save();}}}};
  }});
  document.getElementById("rv-save").onclick=()=>{{
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([JSON.stringify(rv,null,2)],{{type:"application/json"}}));
    a.download=FILE; a.click();
  }};
  paint();
}})();
</script>
<p class="small muted">Generated by report.py from {esc(path.name)}. Thresholds: docs/RELEASE_GATE.md and evals/rubric.md section 3.</p>
</main></body></html>"""


def write_report(path: Path) -> Path:
    out = path.with_suffix(".html")
    out.write_text(build(path), encoding="utf-8")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("results", help="results/<run>.jsonl from eval.py")
    ap.add_argument("--open", action="store_true", help="open the report in your browser")
    a = ap.parse_args()
    if a.results.endswith(".review.json"):  # accept the review file too: use its run
        a.results = a.results[: -len(".review.json")] + ".jsonl"
    out = write_report(ROOT / a.results if not Path(a.results).is_absolute() else Path(a.results))
    print(f"Report: {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    if a.open:
        webbrowser.open(out.resolve().as_uri())
