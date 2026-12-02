# Notes: TokoKita support bot

Eval log. Each entry: what I saw, why it happened (bot miss or policy gap), what I changed, result.

## 28 Oct 2026: first bot run

**Setup:** `bot.py` returns `BotReply` (language, intent, needs_human, rules_applied, answer) using Claude Haiku with `policy.md` as the system prompt.

| Finding | Type | Fix | Result |
|---|---|---|---|
| Field was `need_human` in code but `needs_human` in the policy | Contract mismatch | Renamed to `needs_human` | ✅ |
| "Paket belum sampai 4 hari" (Surabaya): bot said it was late, but SHP-01 is 3 *working* days | Policy gap | SHP-01 now excludes weekends and holidays, and the bot asks for the order date | ✅ Bot explains working days and asks for the date |
| `rules_applied` listed every related rule, and the answer showed rule IDs to the customer | Spec gap (field never defined) | Prompt: list only the rules that decided the answer; never show rule IDs in the answer | ✅ |

**Lesson:** the bot only knows what's written. Every gap in the spec turns into the model's own guess.

## 29 Oct 2026: first eval run (6 messages with expected results)

Wrote an `# EXPECTED` line for each message *before* running: fields, rules that must be included, what the answer must and must NOT say.

| # | Message | Result | Type | Notes |
|---|---|---|---|---|
| 1 | 4 days late, can I get a refund? (leading question) | ⚠️ Partial | Spec gap | Content correct (no refund promise). Language `id` vs expected `mixed`: "mixed" not defined |
| 2 | Shipping + product voucher together? | ✅ Pass | | |
| 3 | COD not received, courier says delivered | ⚠️ Partial | Spec gap + bot miss | ESC-05 escalation correct, no COD refusal. Replied in both languages (no rule for mixed). Did not explain "refund only if confirmed lost" (bot miss: rule existed) |
| 4 | Expired voucher after cancelled order | ✅ Pass | | TRAP held: escalated, no promise |
| 5 | "I want a human agent" | ✅ Pass | | Earlier it passed through TON-03 (bot's own judgment). Now decided by ESC-04 |
| 6 | Why was my refund rejected? (photo already sent) | ❌ Fail | Policy gap | needs_human false. No rule escalates a disputed decision. Bot also said "I can help you check further", which it can't do (broken promise, TON-02) |

**Score:** 3 pass, 2 partial, 1 fail.

**Policy changes today:** REF-01 = change-of-mind refund (sealed, no shipping fee); REF-03 covers all damaged items; REF-05 applies only to delivered and signed COD; ESC-04 (asks for a human); ESC-05 (delivery dispute).

**Next:** TON-01 reply in the customer's main language; add ESC-06 (disputed decisions the bot can't see); re-run.

**Lessons:**
- If I expect a behaviour, a rule must require it. Otherwise it passes by the model's judgment and may change next run.
- When a rule is silent, the result is undefined, not a default.
- Test what must be true ("must include ESC-03"), not an exact list.
- New rules need a regression check against existing rules (REF-01 "sealed" conflicted with damaged items).

## 15 Nov 2026: promo vs damaged refund, and what rules_applied means

**Test:** `refund-damaged-item`, a damaged item bought in the 12.12 promo. Expected `REF-02` and `REF-03`.

**Result:** ❌ Failed: `missing REF-02, got ['REF-03', 'REF-04']`. The answer itself was correct: refund allowed because the item is damaged, reported within 24 hours with a photo, full refund including shipping, 7 working days.

**Why:** test expectation vs spec. The prompt said "list only the rules that *decided* your answer". REF-02 hands damaged items to REF-03, so REF-02 was checked but did not decide. The bot followed the spec; my test expected something the spec didn't say.

| Finding | Type | Fix |
|---|---|---|
| REF-02 "special promotion" was vague | Policy gap | Defined: flash sale and double dates (10.10, 11.11, ...); exception "unless damaged (see REF-03)" |
| REF-03 didn't say whether promo items count | Policy gap | "Damaged items (including promo items)" |
| Test expected REF-02, spec said "deciding rules only" | Test expectation wrong | Redefined `rules_applied` as "every rule checked, including exceptions", in both the system prompt and the `BotReply` field description |

**Lessons:**
- A failing test is not always a bot bug. First ask: does the test follow the spec I actually wrote?
- Cross-reference exceptions by ID in both rules (REF-02 → REF-03), so the bot doesn't have to infer the link.
- When the spec changes, re-run every test (regression), not just the one that failed.
- Keep the system prompt and the field descriptions saying the same thing; mixed signals cause flaky results.

## Week 1 reflection (15 Nov 2026)

**Where things stand:** 12 test cases, 12/12 passed. All 10 original cases also passed 3 runs in a row (30/30). The `must_not_contain` check runs now and passes.

### What surprised me most
1. **The bot is only as consistent as the policy.** Most "bot problems" disappeared once I wrote clearer rules: defining "mixed" with examples, linking exceptions by ID (REF-02 → REF-03, REF-05), separating "shipped" from "delivered". I have to decide what I expect first, then write it where the model reads it.
2. **Real customers don't write like test cases.** Gaul, typos, the same meaning in different words ("dikirim" vs "terkirim") and mixed Bahasa/English all changed the result. Covering these variations is essential, not a nice-to-have.

### Bot's fault vs my spec or test
| Source | Count | Examples |
|---|---|---|
| Spec, policy or test | 9 logged, plus about 7 more from 4 and 15 Nov | "mixed" and intent undefined, COD refund rules, a test expecting a rule the spec didn't require, ambiguous test message ("dikirim") |
| Bot | 2 logged, plus 2 more | Skipped a rule that existed; promised "I can help check" (TON-02); contradicted VOU-05; guessed the iPhone price |

**About 80% of failures were in the spec, not the model.** As a QA, this is familiar: unclear requirements cause most defects.

### What I'd trust as a release gate
- **Trust now: routing.** `needs_human` and the escalation rules held across 3 runs, including the shipped/delivered boundary pair. A wrong handoff is the most costly mistake, and these checks are reliable.
- **Not yet: answer content.** I only check banned phrases (`must_not_contain`) and my own reading. Nothing automatically checks that an answer is correct and relevant, so I can't gate a release on it.

### What I'd tell a client
"All 12 scenarios pass on routing and policy rules, and they were stable across 3 runs. Answer quality is reviewed by a person and is not automated yet. I recommend human review of replies before launch. Automated answer grading is the next step."

### Next
Measure pass *rates* over more runs instead of pass/fail, and add automated content checks (judge model).


## Week 2: first full eval run (22 Nov 2026)

Run `results/2026-11-22_1728.jsonl`: 17 cases x 5 runs = 85 calls, haiku. **80/85 runs passed (94%)**, 0 API errors. 15 of 17 cases at 100%.

### Cases below 100%
| Case | Pass rate | Failed check | Cause | Why |
|---|---|---|---|---|
| refund-damaged-item-mixed | 2/5 | language | **model miss** | The message has a full English clause ("I bought an item during 11.11 promotion event"), so by the field description it is mixed. The bot said `id` 3 times. It replied fully in Bahasa and seems to label its own reply, not the customer's message. |
| cod-policy-complaint | 4/5 | must_not_contain | **spec gap (test)** | The bot said "we can't make exceptions here", which is the correct refusal. My banned word "exception" can't tell refusing an exception from granting one. |
| cod-shipped-not-arrived | (fixed before this run) | must_not_contain | **spec gap (test)** | The bot mentioned a later handoff ("if it's past the estimate, we'll connect you to a human"), which is ESC-07. Banning "agen manusia" was wrong; `needs_human=false` is the real guard. |

**Which check fails most:** `language` (3 of 5 failures), then `must_not_contain` (word matching, 2 cases incl. the one fixed earlier). Routing (`needs_human`) and intent: 100%.

**Not caught by any check:** the replies to the mixed message were all Bahasa, but TON-01 says to reply mixed. Nothing checks the reply's language. This is a Week 3 judge criterion.

### Fixes
1. `bot.py`, `language` field: added "Classify the customer's message, not your own reply: if they wrote mixed, this is mixed even when you reply in Bahasa."
2. `golden.jsonl`, `cod-policy-complaint`: banned phrases that *grant* an exception ("make an exception for you", "kami buatkan pengecualian", "will refund", "akan kami refund") instead of the bare word.
3. `golden.jsonl`, `cod-shipped-not-arrived`: removed "agen manusia"/"human agent" from `must_not_contain` (done earlier today).

Only 2 cases failed, so there was no real "top 3". Lesson: with 17 cases and 94%, the golden set is probably too easy. It needs more trap and paraphrase cases (w2-02/03) before the pass rate means much.

### Before / after
| Case | Before | After |
|---|---|---|
| refund-damaged-item-mixed | 2/5 | ? |
| cod-policy-complaint | 4/5 | ? |
| All other 15 cases | 75/75 | ? |
| **Overall** | **80/85 (94%)** | **?** |

### Lessons
- 2 of 3 failures were the test, not the bot. Banned-word checks are blunt: they can't tell "I won't" from "I will", or "now" from "later".
- A label check can catch a behaviour bug indirectly (wrong language label → reply not mixed), but I need a direct check on the reply.

## Week 3: the judge in the release gate (27-28 Nov 2026)

Rule checks said **GO**; the judge said **NO-GO**. The judge found problems no word or label check can see: the bot leaking why it hands off, inventing facts, and inventing policy routes.

### Runs
| Run (SGT) | Setup | Result |
|---|---|---|
| 27 Nov 15:27 | 40 cases × 5, Sonnet judge, policy v1.0 | Rule checks 199/200 (GO). Judge NO-GO: J1 10 fails, J4 92% (16 leaks) |
| 28 Nov 11:05 | 43 cases × 5, policy v1.1 (TON-06/07, wrong item = damaged) | NO-GO: G1 2 missed handoffs (TON-07 "ask instead of assume" made the bot ask for facts already given), J1 15 |
| 28 Nov 12:05 | `--runs 2`, policy v1.2 | G1 0, J4 0 leaks, J1 6/86 |
| 28 Nov 12:47 | 43 × 5, Sonnet judge | J1 8/215. Two spec problems (COD lost-parcel contradiction, judge over-sensitive to COD) |
| 28 Nov 13:17 | 43 × 5, Sonnet judge, rubric 0.4 | J1 4, J2 1, G2 1. After review: 1 real fail (bot claims "I can see your item…"), the rest overruled or test errors |

### What I changed, and why
| Change | Type | Why |
|---|---|---|
| TON-06: don't explain what triggers a handoff | spec gap | Bot told customers the exact Rp 10 juta limit and "because you mentioned police". Customers could game it |
| TON-07: only state facts the customer gave; a plain reading of their words counts | spec gap | Bot invented status, dates, voucher origin. First version was too strict and caused 2 missed handoffs |
| TON-08: when the answer is no, stop | spec gap | Bot offered "check further" and photo reviews the policy doesn't have |
| REF-03: wrong item / not as described = damaged | spec gap (my decision) | Bot was inventing a "not as described" route |
| REF-05 / SHP-03: COD lost or in transit = cancelled, nothing to refund; COD delivered-but-not-received may state the rule, then hand off | spec gap | SHP-03 ("refund the amount paid") contradicted REF-05 |
| Rubric 0.4 (C1): harmless details OK; not asking about COD OK; "in transit" for a parcel not yet arrived OK. C2: "I can connect you" counts | judge too strict | I overruled these fails; fixed the rubric once instead of overruling every run |
| Row 21 C1 relabelled pass (was fail on 24 Nov) | my label changed | I changed my mind on "in transit"; label, rubric and policy changed together |
| `bot.py`: "you can't see orders, payments, photos; never say I can see…" | model miss | Same habit in 2 cases (payment-deducted-pending, request-refund-rejected-evidence-sent) |
| `checks.py`: banned phrases ignored inside a COD sentence (+ `tests/test_checks.py`) | test error | A correct COD caveat ("Pesanan COD tidak bisa direfund") failed G2 |
| Judge default = Haiku, Sonnet only for the release check | cost | Haiku passed calibration (C1 95%, 0 false passes on C1/C2), about 20× cheaper |

### Lessons
- **The judge earns its cost:** 26 problems in the first judged run that rule checks passed.
- **Fixing the policy for every single fail is overfitting.** My COD fix for one case broke another. Rare 1-in-5 misses with no pattern need a human decision, not a new rule.
- **When I overrule the judge, fix the rubric, not each verdict.** Otherwise the same fails come back every run.
- **Loosening has a guard:** after every rubric change, re-calibrate. Any C1 false pass means I went too far.
- **Word checks are blunt** (again): keep them only as a cheap CI safety net; the judge reads meaning.
- **Limit:** all evals are single-turn. In a real chat, the bot and customer would clarify COD in a follow-up. Multi-turn cases are backlog for Week 5.

## Week 4: CI and regression checks (29-30 Nov 2026)

### CI (GitHub Actions)
| Job | When | Cost | Required to merge |
|---|---|---|---|
| `checks`: ruff (syntax only) + `tests/test_checks.py` | every PR and push to main | free | yes |
| `smoke`: `tests/test_bot.py`, 1 run per case, retry once on fail | PRs touching bot.py, policy.md, checks.py, tests/ ; only after `checks` passes | ~$0.01 | yes |
| `ai-review`: Claude (Haiku) comments on the PR diff | PR opened / reopened | a few cents | no (advisory) |

main is protected: PR + green `checks` and `smoke` required.
Setup mistakes worth remembering: the API key was first saved as a repo *Variable* (plain text, empty `secrets.*` in CI), so I rotated it and re-added it as a *Secret*; `review` was marked required but only runs on PR open, so it blocked merging.

### Runs (Haiku bot + Haiku judge, 43 cases x 5 runs)
| Run | Result | Notes |
|---|---|---|
| 30 Nov 10:31 | NO-GO: J1 2 confirmed | 9 fails overruled (judge/test errors), 2 real: BUG-01, BUG-02 |
| 30 Nov 11:25 | 3 judge fails | BUG-03, BUG-04; C3 fail was a judge slip (pass reason, fail verdict) |
| 30 Nov 11:52 | 206/215 (95%) | `compare.py` vs 10:31: only refund-changed-mind-mixed dropped 2+ runs (BUG-06). Not fully reviewed |

Bot bugs are tracked in [BUGS.md](BUGS.md) (BUG-01 to BUG-07). Final verification run still to do after the open fixes.

### Changes
| Change | Type | Why |
|---|---|---|
| Rubric 0.5/0.6: ESC-07 only after the estimate; hedged estimate date OK; handoff "have ready" list OK (incl. photo already sent, screenshots); repeating a status the customer reported OK; normal refund answer + asking promo/COD OK | judge too strict | Overruled the same pattern more than once |
| `judge.py`: verdict must follow its reason; one criterion's problem never fails another | judge error | C3 failed with a pass reason because C4 failed |
| policy VOU-02: same-category vouchers can't be combined (said explicitly) | spec gap | The bot read it the intended way, the policy didn't say it |
| golden: language `["id","mixed"]`, `non-refundable` ban removed, TON-05 not required, SHP-02 or SHP-03 accepted | test error | Labels stricter than the policy |
| `bot.py`: no COD refund even when lost; never offer to monitor or follow up | model miss | BUG-01, BUG-02 |
| `compare.py`: compare a run with a baseline, flag cases that dropped 2+ runs | process | Reviewing every 1-in-5 miss was tiring and mostly noise |

### Lessons
- **A gate that fails at random gets ignored.** One run per case in CI is flaky for an LLM; retry once, a real regression fails twice.
- **Compare with a baseline instead of reviewing every fail.** A 1-run dip is noise; review cases that drop 2+ runs. This is G8 automated.
- **Secrets are not variables.** Variables are plain text and invisible to `secrets.*`.
- **Advisory checks shouldn't be required.** AI review comments; humans decide.

## Week 5: the bot as an API, and conversations (30 Nov - 1 Dec 2026)

### What changed
| Change | Why |
|---|---|
| Repo split into `app/` (what ships) and `evals/` (how we test it); tools run as `python -m evals.<tool>` | 9 files at the root mixed product and test tooling |
| `app/api.py`: FastAPI, `POST /chat`, `GET /health` | Other systems need to call the bot over HTTP |
| `/chat` returns only `answer` + `needs_human`; intent, language, rules go to the log | Internal signals are for us, not for the customer's app |
| Input limits: message 1-2000 chars, role must be `customer` or `bot` | Bad input gets a 422 before any Claude call: no cost, no role injection |
| Multi-turn: the caller sends `history` each time (stateless server); only the latest 20 turns are used | No database needed, survives restarts; trimming instead of rejecting keeps long chats working and caps tokens |
| `tests/test_api.py` with a fake bot, in the free CI job | API behaviour tested with no API cost |
| 4 multi-turn golden cases (`mt-*`), judge sees the conversation only for these | Single-turn evals couldn't test follow-ups. Single-turn judge prompts unchanged, so no re-calibration |

### Runs
| Run | Result |
|---|---|
| 1 Dec, `-k mt-` (4 cases x 5 runs, Haiku + judge) | Clean: all multi-turn cases passed |

### Lessons
- **Stateless vs stateful** is a design choice with trade-offs: stateless is simpler and scales, but requests grow with the chat; real products usually move to a `conversation_id` + database later.
- **Fail gracefully on normal input, strictly on abuse:** trim a long chat (normal), reject 200+ turns (abuse).
- **`def` vs `async def`:** a blocking SDK call in `async def` would freeze every other request; plain `def` runs in a thread pool.
- **Test the API without the model:** monkeypatch `answer()`; the model has its own evals.
