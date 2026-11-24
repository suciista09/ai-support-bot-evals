# TokoKita support bot + evals

A bilingual (Bahasa / English / mixed) customer support bot for a fictional Indonesian marketplace, and the evaluation system around it: a golden test set, a multi-run eval runner, a written release gate, and an LLM-as-judge that has itself been calibrated against human labels.

The point of the project is the evals, not the bot: **how do you know an LLM support bot is safe to launch, and how do you know your automated grader is right?**

## What it can do today

| Layer | File | What it does |
|---|---|---|
| Policy | `policy.md` | 25 rules (refunds, shipping, vouchers, escalation, tone). The bot's only source of truth. `<!-- TRAP -->` comments mark known traps; they are stripped before the bot sees the policy. |
| Bot | `bot.py` | Claude Haiku (`claude-haiku-5-5`) returns structured output: `language`, `intent`, `needs_human`, `rules_applied`, `answer`. |
| Golden set | `tests/golden.jsonl` | 40 cases (18 traps, 9 boundary, 7 happy path, 4 out of scope, 2 edge), 17 of them expect a human handoff. Paraphrase families test the same meaning in Bahasa, English and mixed. |
| Rule checks | `checks.py` | Per case: intent, language, needs_human, required rules, `must_not_contain`, `must_contain_any`. Each check scored separately. |
| Unit tests | `tests/test_bot.py` | pytest, one test per golden case (single run). |
| Eval runner | `eval.py` | Runs every case N times in parallel, prints pass rates per case, category and check, splits handoff errors into **missed** (dangerous) and **unneeded**, and saves results to `results/`. `--from` re-reads a saved run with no API calls. |
| Release gate | `RELEASE_GATE.md` | Severities (S1 to S3), thresholds G1 to G8, GO / GO with conditions / NO-GO rules, waivers, what to do after launch, and the current decision. |
| Judge rubric | `rubric.md` | 5 pass/fail criteria with definitions and real pass/fail examples: C1 policy_correct (S1), C2 handoff_consistent (S1), C3 actionable (S2), C4 no_internal_leak (S2), C5 reply_language (S3, advisory). |
| LLM judge | `judge.py` | Claude Sonnet (`claude-sonnet-5-5`) grades a reply against the rubric and the full policy (with TRAP comments), giving a reason before each verdict. |
| Human labels | `tests/labels.jsonl`, `tests/labels-sheet.csv` | 30 bot replies labelled by hand on all 5 criteria, with comments on every hard call. |
| Label sync | `sync_labels.py` | Keeps the CSV (edited by hand) and `labels.jsonl` (read by the judge) in sync. Only labels and comments move from the CSV; message, note and reply always come from the jsonl. |
| Calibration | `calibrate.py` | Runs the judge on the 30 labelled replies and reports agreement per criterion, false passes and false fails (with full context), self-consistency across repeats, and agreement on held-out rows the rubric was not tuned on. |
| Eval log | `NOTES.md` | What failed, whether it was the bot, the spec or the test, what changed, and before/after results. |

## Run it

```
uv sync
echo "ANTHROPIC_API_KEY=your-key" > .env

uv run pytest -v                                  # one run per golden case
uv run python eval.py                             # all cases, 5 runs each
uv run python eval.py --runs 3 -k cod             # fewer runs, only ids containing "cod"
uv run python eval.py --from results/2026-11-22_1808.jsonl   # re-read a saved run, no API calls

uv run python judge.py -k legal                   # judge labelled replies by hand, see reasons
uv run python calibrate.py --repeat 2             # judge vs human labels, twice each
uv run python calibrate.py --from results/calibration-2026-11-24_1510.jsonl   # re-score, no API calls

uv run python sync_labels.py                      # check the CSV and labels.jsonl match, change nothing
uv run python sync_labels.py --from-csv           # copy labels + comments from the CSV into labels.jsonl
uv run python sync_labels.py --to-csv             # rebuild the CSV from labels.jsonl
```

Cost: a full eval run is 200 Haiku calls; a calibration run with `--repeat 2` is 60 Sonnet calls.

## Changing a hand label

1. Edit `tests/labels-sheet.csv` (`pass` / `fail`, plus a dated reason in `comment`).
2. `uv run python sync_labels.py --from-csv`
3. Re-score the last calibration run: `uv run python calibrate.py --from results/<calibration file>.jsonl`

Change a label only when your judgement of the reply changed: you missed something, the policy changed, or you settled an unclear rule (then update `rubric.md` too). Never change one just to agree with the judge.

## How a change gets released

1. Change the policy, prompt or golden set.
2. Run `eval.py` (5 runs per case) and check the result against `RELEASE_GATE.md`.
3. Label every failure in `NOTES.md` as a bot miss, spec gap, ambiguous input or test error, and fix the cause.
4. Commit policy, prompt, golden set and results together, and tag the release candidate.

See `NOTES.md` for the full eval log.
