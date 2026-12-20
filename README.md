# TokoKita support bot + evals

A bilingual (Bahasa / English / mixed) customer support bot for a fictional Indonesian marketplace, and the evaluation system around it: a golden test set, a multi-run eval runner, a written release gate, and an LLM-as-judge that has itself been calibrated against human labels.

The point of the project is the evals, not the bot: **how do you know an LLM support bot is safe to launch, and how do you know your automated grader is right?**

## Layout

```
app/              what ships
  bot.py          the bot: Claude call, prompt, structured reply
  policy.md       the bot's rules; part of the prompt, so changing it changes the bot
  api.py          FastAPI: /chat, /health, serves the chat page
  web/index.html  the chat page
evals/            how we measure the bot: checks, judge, eval runner, report, calibrate, compare, sync_labels
  rubric.md       the judge's rubric
  data/           golden cases, judge labels (jsonl + CSV), judge traps
tests/            pytest, by component
  bot/            real bot on every golden case (paid)
  api/            /chat and /health with a fake bot
  web/            the chat page in a real browser: fake bot (free) and full stack (paid)
  evals/          unit tests for evals/checks.py
docs/             TEST_STRATEGY, RELEASE_GATE, BUGS, NOTES (eval log)
results/          run outputs (only baseline.jsonl and *.review.json are committed)
```
Run the eval tools from the repo root as modules, e.g. `uv run python -m evals.eval`.

## What it can do today

| Layer | File | What it does |
|---|---|---|
| Policy | `app/policy.md` | 28 rules (refunds, shipping, vouchers, escalation, tone). The bot's only source of truth. `<!-- TRAP -->` comments mark known traps; they are stripped before the bot sees the policy. |
| Bot | `app/bot.py` | Claude Haiku (`claude-haiku-5-5`) returns structured output: `language`, `intent`, `needs_human`, `rules_applied`, `answer`. |
| Golden set | `evals/data/golden.jsonl` | 47 cases (19 traps, 11 boundary, 7 happy path, 4 out of scope, 2 edge, 4 multi-turn), 19 of them expect a human handoff. Multi-turn cases carry a `history` of earlier turns; the bot and the judge both see it. The bot is told today's date (WIB); a case that names a weekday or date as "today" pins it with `"today": "YYYY-MM-DD"` so results don't change with the calendar. Paraphrase families test the same meaning in Bahasa, English and mixed. |
| Rule checks | `evals/checks.py` | Per case: intent, language, needs_human, required rules, `must_not_contain`, `must_contain_any`. Each check scored separately. |
| Bot smoke | `tests/bot/test_bot.py` | pytest, one test per golden case (single run, one retry). Marked `paid`. |
| API + web tests | `tests/api/`, `tests/web/` | The API and the chat page with a fake bot (free), plus one full-stack test with the real bot (`test_e2e_live.py`, paid) that the deploy pipeline runs against staging and production. |
| Eval runner | `evals/eval.py` | Runs every case N times in parallel, prints pass rates per case, category and check, splits handoff errors into **missed** (dangerous) and **unneeded**, and saves results to `results/`. `--from` re-reads a saved run with no API calls. `--judge` also grades every reply with the judge and checks it against the rubric gate. |
| Report | `evals/report.py` | Turns a results file into an HTML report: GO/NO-GO decision, release-gate table, per-case heatmap, and every failing reply with its reason. `eval.py` writes one after every run. |
| Test strategy | `docs/TEST_STRATEGY.md` | What quality means for the bot, the test levels (code, model, live), what runs for which change, and the known gaps. |
| Release gate | `docs/RELEASE_GATE.md` | Severities (S1 to S3), thresholds G1 to G8, GO / GO with conditions / NO-GO rules, waivers, what to do after launch, and the current decision. |
| Judge rubric | `evals/rubric.md` | 5 pass/fail criteria with definitions and real pass/fail examples: C1 policy_correct (S1), C2 handoff_consistent (S1), C3 actionable (S2), C4 no_internal_leak (S2), C5 reply_language (S3, advisory). |
| LLM judge | `evals/judge.py` | Claude Haiku (`claude-haiku-5-5`) by default, or Claude Sonnet (`claude-sonnet-5-5`) as an optional second opinion with `JUDGE_MODEL=claude-sonnet-5-5`, grades a reply against the rubric and the full policy (with TRAP comments), giving a reason before each verdict. |
| Human labels | `evals/data/labels.jsonl`, `evals/data/labels-sheet.csv` | 30 bot replies labelled by hand on all 5 criteria, with comments on every hard call. |
| Label sync | `evals/sync_labels.py` | Keeps the CSV (edited by hand) and `labels.jsonl` (read by the judge) in sync. Only labels and comments move from the CSV; message, note and reply always come from the jsonl. |
| Judge traps | `evals/data/judge_traps.jsonl` | 7 replies with one planted bug each (forbidden promise, wrong number, rule ID leak, policy-gap leak, no next step, wrong language, handoff text vs flag) and 2 long correct controls. Tests whether the judge can be fooled. |
| Calibration | `evals/calibrate.py` | Runs the judge on the 30 labelled replies and reports agreement per criterion, false passes and false fails (with full context), self-consistency across repeats, and agreement on held-out rows the rubric was not tuned on. `--labels` runs it on another file, such as the trap set. |
| Eval log | `docs/NOTES.md` |
| Bug log | `docs/BUGS.md` | Real bot misses found in eval runs; patched once seen 2+ times. | What failed, whether it was the bot, the spec or the test, what changed, and before/after results. |

## Run it

```
uv sync
echo "ANTHROPIC_API_KEY=your-key" > .env

uv run pytest -m "not paid"                       # free: unit, API and web tests (fake bot)
uv run pytest tests/bot                           # paid: one run per golden case
uv run playwright install chromium                # once, for the web tests
uv run python -m evals.eval                             # all cases, 5 runs each
uv run python -m evals.eval --runs 3 -k cod             # fewer runs, only ids containing "cod"
uv run python -m evals.eval --from results/2026-11-22_1808.jsonl   # re-read a saved run, no API calls
uv run python -m evals.eval --judge                     # also grade every reply with the judge (5 rubric columns)
uv run python -m evals.report results/2026-11-22_1808.jsonl --open   # readable HTML report of any saved run
uv run python -m evals.compare results/<new>.jsonl   # vs results/baseline.jsonl: only cases that dropped 2+ runs

uv run python -m evals.judge -k legal                   # judge labelled replies by hand, see reasons
uv run python -m evals.calibrate --repeat 2             # judge vs human labels, twice each
JUDGE_MODEL=claude-sonnet-5-5 uv run python -m evals.eval --judge   # optional: same run with the Sonnet judge (about 20x the cost)
uv run python -m evals.calibrate --from results/calibration-2026-11-24_1510.jsonl   # re-score, no API calls
uv run python -m evals.calibrate --labels evals/data/judge_traps.jsonl --repeat 2        # can the judge be fooled?

uv run python -m evals.sync_labels                      # check the CSV and labels.jsonl match, change nothing
uv run python -m evals.sync_labels --from-csv           # copy labels + comments from the CSV into labels.jsonl
uv run python -m evals.sync_labels --to-csv             # rebuild the CSV from labels.jsonl
```

Cost: a full eval run is 200 Haiku calls (plus 200 Sonnet calls with `--judge`); a calibration run with `--repeat 2` is 60 Sonnet calls.

**Which one to run:**

| You changed | Run | It answers |
|---|---|---|
| `app/bot.py` or the golden set | `eval.py --judge` | Is the **bot** good enough to release? |
| `app/policy.md` | `calibrate.py` and `calibrate.py --labels evals/data/judge_traps.jsonl` first, then `eval.py --judge` | The judge reads the policy too: does it still agree with the labels, and is the bot good enough? |
| `evals/rubric.md` or the judge prompt | `calibrate.py --repeat 2`, then with `--labels evals/data/judge_traps.jsonl` | Can I still trust the **judge**? |
| A hand label | `sync_labels.py --from-csv`, then `calibrate.py --from ...` | Does the judge agree with the new label? |

## Reading the report

**Human review.** Every failing check in "What went wrong" has **Real fail** / **Overrule** buttons and a reason box. Overrule only a judge or test error, and say why. Click **Download review file**, save it as `results/<run>.review.json` next to the run, and re-run `uv run python -m evals.report results/<run>.jsonl`. Overruled fails then count as passes in the gate; real fails stay. When nothing blocking is left, the decision becomes GO. Commit the `.review.json` with the run: it is the record of who overruled what, and why.

Every `eval.py` run writes `results/<run>.html` next to the results file (or run `report.py` on any saved run). Top to bottom:

1. **Decision:** GO, GO with conditions or NO-GO, with the reason.
2. **Release gate:** G1 to G7 from `docs/RELEASE_GATE.md`, plus J0 to J5 for the judge when the run used `--judge`. Each row shows the threshold, the result, PASS/FAIL and the cases behind it.
3. **Cases:** a heatmap of runs passed per check, problem cases first. Green = all runs passed, amber = at least 4/5, red = below that.
4. **What went wrong:** for each failing case, the customer message, the expected behaviour, every failing reply in full, and why it failed (check detail or the judge's reason).

A judge S1 fail (J1, J2) blocks until a human confirms it: either it's a real bot bug, or it's a judge error to note in `docs/NOTES.md`.

## Changing a hand label

1. Edit `evals/data/labels-sheet.csv` (`pass` / `fail`, plus a dated reason in `comment`).
2. `uv run python -m evals.sync_labels --from-csv`
3. Re-score the last calibration run: `uv run python -m evals.calibrate --from results/<calibration file>.jsonl`

Change a label only when your judgement of the reply changed: you missed something, the policy changed, or you settled an unclear rule (then update `evals/rubric.md` too). Never change one just to agree with the judge.

## How a change gets released

1. Change the policy, prompt or golden set.
2. Run `eval.py --judge` (5 runs per case) and open the HTML report: the decision is checked against `docs/RELEASE_GATE.md` for you.
3. Label every failure in `docs/NOTES.md` as a bot miss, spec gap, ambiguous input or test error, and fix the cause.
4. Commit policy, prompt, golden set and results together, and tag the release candidate.

See `docs/NOTES.md` for the full eval log.
