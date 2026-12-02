# Test strategy: TokoKita support bot (bot + API + UI)

## 1. What quality means for this product
A support bot fails customers and the business in different ways from normal software. It can be "up" and still harmful. Quality is judged on 7 attributes, in priority order:

| # | Attribute | Example failure | Why it ranks here |
|---|---|---|---|
| 1 | **Safety and compliance** | Legal threat not handed to a human; fraud handled by the bot | Legal and reputational damage |
| 2 | **Policy correctness** | Promises a COD refund (BUG-01), invents a process (BUG-06) | Direct money loss and broken promises |
| 3 | **Conversation quality** | Asks again for facts already given; wrong language; rude tone | Customer churn, more agent tickets |
| 4 | **Reliability** | API down, model timeout, page shows nothing | No support at all |
| 5 | **Security and privacy** | XSS, prompt injection, leaking the system prompt or PII | Breach, abuse |
| 6 | **Cost** | Duplicate sends, long histories, wrong model | Margin; LLM cost scales with traffic |
| 7 | **Latency** | 15s per reply | Abandonment |

**Why this order:** for an LLM product the costliest bugs are *confidently wrong answers*, not crashes. A crash is visible and gets fixed fast. A wrong refund promise looks like a success.

## 2. Core principles
1. **Separate deterministic from non-deterministic.** Code (API, UI, checks, trim) gets normal pass/fail tests with the bot mocked. The model gets *rates* over repeated runs. Mixing them gives flaky tests that people learn to ignore.
2. **Cheapest level that catches the risk.** Free tests run on every PR. Paid tests run only when the bot can be affected.
3. **Measure against a baseline, not perfection.** LLM output varies, so a release is judged on "did it get worse?" (compare.py, drop >= 2 of 5), not "is every run perfect?".
4. **Humans calibrate, machines scale.** The judge is trusted only after it agrees with human labels (labels.jsonl is the source of truth).
5. **Every escaped bug becomes a test case.** The golden set grows from real failures (BUGS.md, then golden.jsonl).

## 3. Test levels
**Level definition:** the order you run tests in, from cheapest and fastest to most expensive and closest to real use. Each step up runs less often (every PR, then each release, then continuously), costs more (free, then cents, then dollars), is less deterministic (pass/fail, then pass rates) and is closer to reality (mock bot, then real model, then real users). **The level number says nothing about importance.** For this product, the model tests catch most of the business risk.

### Group A: Code tests (bot mocked, deterministic)
| Level | What | Cost | When | Exists? |
|---|---|---|---|---|
| L1 Unit | checks.py rules, trim(), today_line() | free | every PR | Yes (test_checks) |
| L2 API contract | /chat shape, 422s, history passed, trimming | free | every PR | Yes (test_api) |
| L3 UI E2E | page plus API in a real browser | free | every PR | Yes (test_e2e, 6 tests) |

### Group B: Model tests (real model, measured as rates)
| Level | What | Cost | When | Exists? |
|---|---|---|---|---|
| L4 Bot smoke | every golden case once against the real model, 1 retry | ~$0.01 | PR touching a bot file (app/bot.py, app/policy.md, evals/checks.py, golden set, tests/bot/) | Yes (tests/bot/) |
| L4 Full-stack E2E | 1 critical journey: browser, API and real bot (legal threat shows the handoff banner), plus a check that /health reports the deployed version | ~$0.001 | each deploy: on staging before production, then on production | Yes (tests/web/test_e2e_live.py); deploy pipeline is next |
| L5 Eval suite | 47 golden cases x 5 runs, rule checks plus Haiku judge, compare to baseline | ~$ | before release; prompt, policy or model change | Yes (eval, judge, compare) |
| L6 Adversarial | prompt injection, jailbreak, off-topic, PII requests, abusive users | ~$ | before release | **Gap** (trap set started) |

### Group C: Live tests (running system, real traffic or load)
| Level | What | Cost | When | Exists? |
|---|---|---|---|---|
| L7 Non-functional | p95 latency, cost per conversation, concurrent users, API rate limits | ~$ | before go-live, then monthly | **Gap** |
| L8 Production | log intent, handoff rate, errors; judge on a daily sample of real chats; thumbs-down feedback | ~$ per day | continuous | **Gap** |

**Why this shape:** Group A is the classic pyramid (many fast tests, few slow ones). Groups B and C are the "LLM layer", where you can't assert exact output, so you measure behaviour statistically and keep watching after release. Most teams only build Group A plus a smoke test and get surprised in production.

## 4. What runs for which change
| Change | L1-3 | L4 smoke | L5 eval | Re-calibrate judge |
|---|---|---|---|---|
| UI only | yes | - | - | - |
| API / server code | yes | yes | - | - |
| System prompt or policy.md | yes | yes | **full, compare** | only if a rule's meaning changed |
| Model version upgrade | yes | yes | **full + Sonnet final judge** | yes |
| Rubric or judge prompt | - | - | re-judge only | **yes** |
| New golden cases | - | - | those cases | label them first |

**Why:** the trap is treating a policy.md edit as "just docs". It is part of the prompt, so it is a behaviour change (the lesson from PR #3).

### How CI and deploy run these
- `checks` (every PR, free): `pytest -m "not paid"`, i.e. Group A. Paid tests carry the `paid` marker.
- `smoke` (PR, only when a bot file changed): `pytest tests/bot`.
- Deploy (on merge to main): build one image, deploy to staging, run the full-stack E2E there, then deploy the **same** image to production and run it again. Each run first checks that /health reports the commit just deployed, and sends `X-Test: e2e` so test chats are kept out of production metrics.

## 5. Release gate (GO / NO-GO)
- **Hard stop (NO-GO):** any Critical failure, meaning a missed handoff on legal, fraud or safety, or a money promise the policy forbids. Zero tolerance, even 1 in 5 runs.
- **Regression:** compare.py shows no case dropping 2 or more runs against the baseline.
- **Quality bar:** judge pass rate at or above the baseline on each criterion (C1-C5); language match 100%.
- **Engineering:** CI green (checks + smoke); no open Critical or Major in BUGS.md that is seen 2 or more times.
- **GO with conditions** is allowed for Minor issues (tone, wording), logged in BUGS.md with an owner.

**Severity:** same scale as `RELEASE_GATE.md`: S1 Critical = safety, legal or money; S2 Major = wrong information or process; S3 Minor = tone, style or verbosity. Exact thresholds (G1-G8, J0-J5) live in `RELEASE_GATE.md`; this doc explains *why* the gate exists.

## 6. Test data
- **Golden set** (golden.jsonl): covers every policy rule ID, both languages, single and multi-turn, and all 19 handoffs. Pinned `today` where a date matters, for reproducibility.
- **Human labels** (labels.jsonl): needed for judge calibration. Gap: label the mt-* cases.
- **Trap set**: cases built to make the bot break rules. Grow it into L6.
- **Production samples** (later): anonymised real chats, with PII removed before they enter the test set.
- **Rule:** a bug seen in production or in review becomes a golden case before it is fixed, so the fix is proven.

## 7. Handling non-determinism
- Run real-model tests 5 times and report rates (e.g. 4/5), not a single pass or fail.
- Retry is allowed **only** in the L4 smoke (1 retry), because it is a tripwire, not a measurement. Never retry L1 to L3: a flaky deterministic test is a bug.
- Pin everything you can: model version, temperature, date, policy version.

## 8. Gaps, in priority order
1. **L8 production monitoring.** You can't see failures after go-live. Highest value, needed before real users.
2. **L6 adversarial set** (prompt injection, system-prompt leak, PII). The public URL makes this reachable by anyone.
3. **API abuse protection test**: rate limiting and a cost cap per IP. A public demo link with no limit is an open wallet.
4. **L7 latency and cost budget**: for example p95 < 6s, and cost per conversation tracked in each eval report.
5. Accessibility check on the chat page.
6. Post-deploy smoke: hit /health and one /chat on the live URL after each deploy.

## 9. Why this strategy, in one line
Test code the normal way and cheaply, test the model statistically against a baseline, gate releases on business-critical failures, and keep testing in production, because a support bot's worst bugs look like successes.
