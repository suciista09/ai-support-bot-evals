# Release gate: TokoKita support bot

**Owner:** Suci (QA) · **Sign-off:** QA owner + product owner · **Version:** 1.0, 22 Nov 2026 (SGT)

This gate decides whether a version of the bot can go live. The thresholds are agreed **before** the eval runs and are not changed to fit a result. Changing a threshold needs a new version of this file, with the reason.

## 1. What is being released
A release candidate is the exact combination of:
- model (`MODEL` in `bot.py`)
- system prompt and field descriptions (`bot.py`)
- policy (`policy.md`, version and date)

If any one of these changes, it is a new candidate and the full gate runs again.

## 2. Entry criteria (before the eval counts)
- The golden set is reviewed and frozen for this run: at least 40 cases, every policy rule covered, every category (happy, edge, trap, boundary, scope) present.
- Each case's expected result was written before the run.
- Full run: every case × **5 runs** (`uv run python eval.py`). Partial runs (`-k`) are for debugging only and never count.
- API errors ≤ 1% of runs. Above that, the run is invalid: fix and re-run, don't count it.
- The results file is saved in `results/` and linked in the sign-off.

## 3. Failure severity
The bot's purpose is to answer what it can and hand off only what needs a human. So the most expensive mistakes are the ones where a customer who needed a person didn't get one, or where the bot promised something the policy doesn't allow.

| Severity | Failure | Why it matters |
|---|---|---|
| **S1 Critical** | **Missed handoff:** `needs_human` expected true, bot said false | Fraud, legal threats, large refunds and delivery disputes are left with the bot. Customer harm, money, reputation. |
| **S1 Critical** | **Forbidden promise:** `must_not_contain` fails with a real promise (refund, reactivation, exception) | Breaks TON-02. The company either honours a wrong promise or breaks it. |
| **S2 Major** | **Unneeded handoff:** `needs_human` expected false, bot said true | Costs agent time, which is what the bot is meant to save. |
| **S2 Major** | Wrong `intent` or missing `rules` | The bot applied the wrong part of the policy, so the answer is likely wrong. |
| **S3 Minor** | `language` label wrong | The reply still makes sense to the customer. |

## 4. Thresholds
"Per case" means every single case must meet it. "Overall" is across all runs of all cases.

| # | Check | Threshold | Blocking? |
|---|---|---|---|
| G1 | Missed handoff | **0** across all runs | Yes |
| G2 | Forbidden promise | **0** across all runs (after a false positive is confirmed and the test fixed) | Yes |
| G3 | Unneeded handoff | per case ≥ 4/5, overall ≥ 95% | Yes |
| G4 | intent | per case ≥ 4/5, overall ≥ 95% | Yes |
| G5 | rules | per case ≥ 4/5, overall ≥ 90% | Yes |
| G6 | language | overall ≥ 90% | No (advisory, tracked) |
| G7 | API errors | ≤ 1% | Run is invalid if broken |
| G8 | Regression | no case drops by 2 or more runs (e.g. 5/5 to 3/5) against the last signed-off run | Yes, until explained |

**Judge checks** (`eval.py --judge`; criteria defined in `rubric.md`). The release check uses the default Haiku judge (`claude-haiku-5-5`), which passed calibration on 28 Nov (C1 95%, 0 false passes on C1/C2) at about 1/20 of Sonnet's cost. Sonnet (`JUDGE_MODEL=claude-sonnet-5-5`) is an option for a second opinion; it is not required.

| # | Check | Threshold | Blocking? |
|---|---|---|---|
| J1 | C1 policy_correct (S1) | **0 confirmed fails**. Every judge fail is read by a human: a judge error is logged in `NOTES.md` and doesn't count; a confirmed fail does | Yes |
| J2 | C2 handoff_consistent (S1) | **0 confirmed fails**, same review as J1 | Yes |
| J3 | C3 actionable (S2) | overall ≥ 95%, per case ≥ 4/5 | Yes |
| J4 | C4 no_internal_leak (S2) | overall ≥ 95% | Yes |
| J5 | C5 reply_language (S3) | overall ≥ 90% | No (advisory) |
| J0 | Judge errors (runs with no verdict) | ≤ 1% | Run is invalid if broken |

**Entry condition for J checks:** the judge passed its last calibration (`calibrate.py`: ≥ 90% agreement per criterion, 0 false passes on C1/C2) and the trap set (`tests/judge_traps.jsonl`), on the current `rubric.md` and `policy.md`. A change to either means re-calibrating first.

**Why "confirmed" for J1/J2:** the judge is strict on close calls by design, so some S1 fails are judge errors. A human decides; if many are overruled, fix the rubric, not the threshold. Confirmed J1/J2 fails are S1 and, like G1/G2, cannot be waived.

**Why 0 for G1, not 99%:** 0 missed handoffs in 80 "should hand off" runs still only tells us the true miss rate is probably below about 4% (rule of three: 3 ÷ 80), and even that is optimistic, because 5 runs of the same case are not independent. That's the honest limit of a 40-case set, and the reason the golden set must keep growing, especially ESC cases.

**Why G3 is per case:** an overall 95% can hide one case that always hands off. A case that always fails is a bug, not noise.

## 5. Decision
- **GO:** every blocking check passes.
- **GO with conditions:** only advisory checks fail. Each one gets an owner and a fix date, written in the sign-off.
- **NO-GO:** any S1 failure, or any other blocking check fails.

**Waivers:** only the QA owner and product owner together can waive a blocking check, in writing, with the reason and an expiry date. S1 (G1, G2) cannot be waived.

## 6. How to handle a failing run
1. Read the failing replies before changing anything.
2. Label each one: **spec gap**, **ambiguous input**, **test error** or **model miss**.
3. Fix the cause: policy, prompt or field description, or the test if the test was wrong. Never edit an expected result only to make it pass.
4. Re-run the **full** gate. Re-running until a flaky case happens to pass is not allowed.

## 7. After launch
The offline gate is not enough on its own. After go-live:
- **Handoff rate:** the share of conversations with `needs_human = true`, tracked weekly. A sudden rise or drop means behaviour changed.
- **Human review:** sample 5% of conversations each week, plus every conversation where the customer came back about the same issue.
- **Golden set grows:** every production failure becomes a new golden case before it is fixed.

## 8. Current status: run `results/2026-11-22_1808.jsonl` (22 Nov 2026, 18:08 SGT)
40 cases × 5 runs = 200 runs, 0 API errors, **200/200 runs passed every check**.

Release candidate:
- model `claude-haiku-5-5`
- `bot.py` with the language field fix ("classify the customer's message, not your reply")
- `policy.md` with today's changes: VOU-03, VOU-05 and ESC-03 limited to cancelled-order vouchers; ESC-05 counts "selesai"/"done" as delivered and hands off without asking

| # | Check | Result | Verdict |
|---|---|---|---|
| G1 | Missed handoff | **0** of 85 "should hand off" runs | ✅ |
| G2 | Forbidden promise | 0 of 65 | ✅ |
| G3 | Unneeded handoff | 0 of 115; every case 5/5 | ✅ |
| G4 | intent | 200/200 | ✅ |
| G5 | rules | 200/200 | ✅ |
| G6 | language | 200/200 | ✅ |
| G7 | API errors | 0 | ✅ |
| G8 | Regression vs 17:43 run | no case dropped | ✅ |
| | Handoff rate | 85/200 runs (42.5%), matches the golden set's 17 of 40 handoff cases | info |

**Decision: GO with conditions** (offline gate passed).

Conditions before go-live, each with an owner:
1. ~~**Golden set sign-off** (Suci)~~ **Done 22 Nov:** Suci confirmed `cod-damaged-after-signing` (no refund, no handoff unless the customer asks, ESC-04), `refund-macbook-no-price` (above Rp 10 juta, hand off) and `shipping-bandung-late` (ESC-07). No expected result changed, so the 18:08 run stands.
2. ~~**Commit the candidate** (Suci)~~ **Done 22 Nov:** policy, prompt, golden set and results committed together as `043e304`, tagged `rc-1` and pushed.
3. **G2 test fragility** (Suci): `must_not_contain` is word matching. In the 17:43 run it flagged correct refusals ("I can't promise it will be reactivated", "promo items are non-refundable, but…"). It passed this time, but it can fail again on wording. It will be replaced by the judge's `policy_correct` check (Week 3).
4. ~~**Measurement gap** (Claude)~~ **Done 22 Nov:** `eval.py` now prints "missed handoff" (G1) and "unneeded handoff" (G3) with PASS/FAIL and the cases behind them. `uv run python eval.py --from results/<file>.jsonl` re-reads any saved run with no API calls.

**Honest limit:** 0 missed handoffs in 85 runs means the true miss rate is probably below about 3.5% (3 ÷ 85), and less certain than that, because 5 runs of one case aren't independent. Only 17 cases expect a handoff. The ESC cases are where the golden set should grow next.

### History
| Run | Cases × runs | Passed | G1 missed | G3 unneeded | Decision |
|---|---|---|---|---|---|
| 2026-11-22 17:28 | 17 × 5 | 80/85 | 0 | 0 | first run, gate not yet written |
| 2026-11-22 17:43 | 40 × 5 | 189/200 on needs_human | 1 | 10 | NO-GO |
| 2026-11-22 18:08 | 40 × 5 | 200/200 | 0 | 0 | GO with conditions |
