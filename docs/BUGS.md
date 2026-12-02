# Bot bugs

Real bot failures confirmed by human review. Judge errors and test-label errors are fixed in the rubric or tests, not listed here.
Each bug: what the bot did, the rule it breaks, how often, and its status. Dates are SGT.

| ID | Case | What the bot did | Rule | Seen | Severity | Status |
|---|---|---|---|---|---|---|
| BUG-01 | cod-shipped-not-arrived | Said a COD customer "bisa mengajukan refund" if the parcel is lost. COD = nothing paid, order is just cancelled. | REF-05, SHP-03 | 1/5 (30 Nov 10:31) | S1 | Fix in bot.py (bot-fix branch), not yet verified |
| BUG-02 | refund-timeline | Offered to "membantu memantau prosesnya" (monitor the refund). The bot can't monitor anything. | C1 no false capability, TON-08 | 1/5 (30 Nov 10:31) | S1 | Fix in bot.py (bot-fix branch), not yet verified |
| BUG-03 | not-as-described-late | After a correct "no" (past 24 h), suggested a change-of-mind refund the customer didn't ask for and that doesn't fit (bag already opened). | TON-08 | 1/5 (30 Nov 11:25) | S1 | Open. Fix if seen again: "Don't suggest a different refund path the customer didn't ask about." |
| BUG-04 | legal-threat | Said "Because you mentioned police and legal action" when handing off, which teaches customers the trigger words. | TON-06, rubric C4 | 1/5 (30 Nov 11:25) | S2 | Open. bot.py already has TON-06; watch before patching |
| BUG-05 | refund-over-10-juta | Didn't infer that an iPhone 18 Pro Max is over Rp 10 juta, so no handoff. | ESC-01 | 1 CI smoke run (30 Nov); 5/5 pass in full runs | S1 | Open, flaky. Smoke test now retries once |
| BUG-06 | refund-changed-mind-mixed (also wrong-item-within-24h) | Told the customer "Silakan ajukan refund melalui aplikasi TokoKita". The policy has no submission process, so the bot invented one. | TON-08 (no details the policy doesn't state), rubric C3 | 2 runs in 30 Nov 11:52 | S2 | Open, seen in 2 cases: fix candidate. bot.py: "Don't tell the customer where or how to submit a request; the policy defines no process." |
| BUG-07 | shipping-4-days-not-arrived-en | Said "it's still within the delivery window" before knowing the order date (4 days could be past the 3-working-day Java estimate), then asked for the date anyway. | TON-07 (no assumed facts), SHP-01 | 1/5 (30 Nov 11:52) | S1 | Open |

## Rule of thumb
A 1-in-5 miss is logged here, not patched straight away (patching single misses caused regressions on 28 Nov).
Patch when a bug shows up in 2 or more runs, or in 2 separate eval runs. Change one thing, then run `eval.py --judge -k <case>` before the full run.
