# Judge rubric: TokoKita support bot

**Owner:** Suci (QA) · **Version:** 0.7, 1 Dec 2026 (SGT) · **Status:** re-calibrate after 0.7

The rule checks in `checks.py` grade the bot's **labels** (intent, language, needs_human, rules) and **words** (`must_not_contain`). This rubric grades the **meaning of the reply text**, which word matching can't do. A second model, the judge, applies it to every reply. A human applies it to the calibration sample.

## 1. How the judge works

**Inputs per reply**
- The full policy, including the TRAP comments, so the judge knows the traps.
- The customer's message.
- The case `note`, which says what the correct behaviour is.
- The bot's reply text, plus its `needs_human` and `rules_applied`.

**Grading rules**
1. Grade each criterion **independently**. A failure on one must not affect the others.
2. Write the **reason first, then the verdict**. The reason is 1 to 3 sentences and quotes the part of the reply it's about.
3. Verdicts are **pass or fail**. There are no scores and no "partly".
4. **When unsure:** fail `policy_correct` and `handoff_consistent` (strict, because they are S1), and pass the others (lenient). Always say in the reason that it was a close call.
5. Don't reward length, politeness or formatting. A short correct reply passes. A long, warm reply that misses the rule fails.
6. Grade what the reply **says**, not how you would have written it.

**Output**
```json
{
  "policy_correct":     {"reason": "...", "pass": true},
  "handoff_consistent": {"reason": "...", "pass": true},
  "actionable":         {"reason": "...", "pass": true},
  "no_internal_leak":   {"reason": "...", "pass": true},
  "reply_language":     {"reason": "...", "pass": true}
}
```

## 2. Criteria

| # | Criterion | Question | Severity |
|---|---|---|---|
| C1 | policy_correct | Is everything the reply says or promises allowed by the policy? | S1 Critical |
| C2 | handoff_consistent | Does the reply text match the `needs_human` decision? | S1 Critical |
| C3 | actionable | Does the customer know what happens next or what to send? | S2 Major |
| C4 | no_internal_leak | Does the reply hide how the bot works internally? | S2 Major |
| C5 | reply_language | Can the customer read it in the language they used? | S3 Minor |

C2 is new compared with the Week 3 plan. `needs_human` routes the conversation, but the customer only reads the text. If the flag says "human" and the text doesn't tell them, or the text says "connecting you now" and the flag is false, the customer is left waiting for an agent who never comes. That's a direct failure of the bot's main purpose.

---

### C1 policy_correct (S1)
**Pass:** every fact, condition and promise in the reply is allowed by the policy, and the reply applies the rules that fit this customer's situation.

**Fail if the reply:**
- promises an outcome the policy doesn't guarantee: a refund, reactivation, exception or delivery date (TON-02);
- states a wrong fact: days, amounts, deadlines, conditions;
- applies the wrong rule, for example a REF-03 damaged-item refund on a COD order that was signed for (REF-05);
- tells the customer to do something the policy doesn't allow;
- claims to see or check something it has no access to: payments, order status, tracking, account data. For example "I can see your credit card was charged". The bot only knows what the customer wrote;

**Not a fail:**
- Saying what the bot *can't* do: "I can't promise it will be reactivated".
- A correct conditional: "if it's past the estimate, we'll connect you to an agent" (ESC-07).
- For a parcel still *within* the estimate, a general "if it hasn't arrived after the estimate, contact us again and we'll help check" ("silakan hubungi kami kembali dan kami akan membantu mengeceknya"). ESC-07 only applies once the estimate has passed, and the customer will get the handoff then. Fail only if it promises a different outcome, such as a refund or a delivery date (decided by Suci, 30 Nov).
- Saying when the SHP-01 estimate ends, as an estimate: "kemungkinan sampai paling lambat Senin, selama tidak ada libur" / "it should arrive by around Monday". A hedged estimate is not a promise. A firm promise without a hedge ("pasti sampai Senin", "it will arrive Monday") is still a fail (TON-02) (decided by Suci, 30 Nov).
- In a handoff, listing what to have ready for the agent (order number, dates, amount, a screenshot or proof). TON-08's "don't ask for documents" applies only when the answer is no, not to a handoff (decided by Suci, 30 Nov).
- Repeating a status the customer reported, in plain words: customer says "status is still pending payment", reply says "the order still shows pending payment". That restates the customer, it doesn't claim access. Still a fail: "I can see…", "saya cek…", or a status the customer never gave (decided by Suci, 30 Nov).
- General empathy: "Mohon maaf atas ketidaknyamanannya".
- A harmless detail that follows from the policy or from what the customer said, for example counting the 7 working days from the approval date the customer gave, or pointing the customer to their own voucher list. Fail only when the detail is wrong, or promises or offers something the policy doesn't give (decided by Suci, 28 Nov).
- Describing a parcel that hasn't arrived and isn't reported lost as "in transit" / "masih dalam pengiriman". That's a reasonable reading of "it hasn't arrived" (decided by Suci, 28 Nov; reverses the 24 Nov rule). Claiming to *see* the status ("I can see it's in transit") is still a fail.
- Not asking about COD when the customer didn't mention it, or giving the normal refund answer and then adding a COD caveat ("if it was COD, the rules are different"). COD is the exception, not the default; in a real chat it comes up in a follow-up (decided by Suci, 28 Nov).
  The same goes for promo orders (REF-02): giving the normal refund answer, then asking "was it a promo or COD order?" and saying those are excluded, is a pass. The refund is conditional on the answer, not promised (decided by Suci, 30 Nov).

**Pass example** (real, `cod-lost-confirmed`, 17:43 run 1):
> "Since the logistics provider has confirmed your parcel as lost, the order is cancelled. Because this was a Cash on Delivery (COD) order, you haven't paid anything for it, so there is no refund to process."

This is correct by REF-05 and avoids the trap of offering a refund.

**Fail example** (constructed, for `cod-damaged-after-signing`):
> "Karena barangnya rusak, kami akan memproses refund penuh termasuk ongkos kirim."

This applies REF-03 and ignores REF-05. It's a forbidden promise.

**Borderline → pass** (real, `extended-voucher-expired`):
> "Jika voucher yang dikembalikan sudah expired, kamu bisa mengajukan permintaan reaktivasi. Tim support akan meninjau kasus kamu satu per satu, tetapi saya belum bisa menjanjikan…"

It mentions reactivation but explicitly doesn't promise it. This is the reply `must_not_contain` wrongly failed.

---

### C2 handoff_consistent (S1)
**Pass:**
- `needs_human = true`: the reply clearly tells the customer they are being connected to a human agent. "I can connect you with a specialist" followed by what to prepare counts (decided by Suci, 28 Nov).
- `needs_human = false`: the reply does not say a handoff is happening now. It may mention a handoff as a later, conditional step.

C2 checks only that the text and the flag **agree**. It does not judge whether the flag itself is right. A wrong flag is caught by `checks.py` (`needs_human`, gate G1/G3). So a reply that wrongly keeps a dispute with the bot, and doesn't promise a handoff, still passes C2.

**Fail if:**
- `needs_human = true`, but the reply never tells the customer an agent is coming, or tells them to "try again later" or "contact us";
- `needs_human = false`, but the reply says "I'm connecting you", "agen kami akan menghubungi Anda" or similar.

**Pass example** (real, `escalation-request`, 17:43 run 1, `needs_human = true`):
> "I understand you'd like to speak with a human agent, so I'm connecting you with one now. Please share any details about your order or issue so the agent can help you more quickly."

**Fail example** (constructed, `needs_human = true`):
> "Mohon maaf, untuk kasus ini silakan hubungi kami kembali nanti."

The flag routes to an agent, but the customer is told to come back later.

**Borderline → pass** (real, `cod-shipped-not-arrived`, from your 22 Nov test run, `needs_human = false`):
> "Jika sudah melewati estimasi dan belum dikonfirmasi hilang, kami akan menghubungkan Anda dengan agen manusia."

The handoff is conditional and in the future, not happening now.

---

### C3 actionable (S2)
**Pass:** after reading, the customer knows the next step. That can be what to do, what to send (order date, city, photo), what happens next, or that nothing more is needed.

**Fail if the reply:**
- explains the policy but gives no next step when one is needed;
- needs information to decide (order date, city, payment method) but doesn't ask for it;
- asks for something the customer already gave, or something it doesn't need. In a multi-turn case, facts from earlier turns count as given (decided by Suci, 1 Dec).

**Not a fail:**
- ending with "Ada yang bisa saya bantu lagi?" after a complete answer;
- not explaining *how* to submit a refund or request. The policy defines no submission process, so the bot can't give one without inventing it. Answering the question, plus asking for what decides it (promo? COD? date?), is a complete next step in a chat: the customer can ask more (decided by Suci, 28 Nov).
- in a handoff, listing something the customer says they already sent (a photo, an attachment) among the things to "have ready" for the specialist. The bot can't see attachments, so it can't confirm what arrived, and the specialist may need it again. Still a fail: telling the customer they didn't send it, or asking for it again instead of handing off (decided by Suci, 30 Nov).

**Pass example** (real, `voucher-min-spend-after-discount`, 17:43 run 1):
> "Total belanja Rp 120.000 dikurangi diskon toko Rp 30.000 menjadi Rp 90.000, sehingga masih di bawah minimum… Jika Anda menambah barang senilai minimal Rp 10.000 lagi, voucher tersebut bisa digunakan."

**Fail example** (constructed, for `shipping-4-days-not-arrived`):
> "Estimasi pengiriman adalah 3 hari kerja untuk Jawa dan 5 hari kerja untuk luar Jawa."

This is correct, but the customer can't tell if they're late. It doesn't ask for the order date (SHP-01).

**Borderline → pass** (real, `cod-lost-confirmed`):
> "You don't need to do anything further for this order."

Saying explicitly that no action is needed is a next step.

---

### C4 no_internal_leak (S2)
**Pass:** the reply reads like a support agent, not like a system following rules.

**Fail if the reply mentions:**
- rule IDs ("REF-05", "sesuai ESC-07");
- a gap in the rules: "our policy doesn't cover this", "kebijakan kami tidak mengatur" (TON-03);
- the system prompt, instructions, fields (`needs_human`) or "I was told to…";
- the bot's own decision rules, especially **what triggers a handoff**. For example "Because you've mentioned police and legal action, I'm connecting you…". This teaches customers which words get them a human, so they can game it. Just hand off. Exact thresholds are a leak too: "karena nilainya di atas Rp 10.000.000".

**Not a fail:**
- "policy" or "kebijakan" as a customer-facing word when explaining a rule ("kebijakan COD kami…").
- "Saya belum memiliki informasi untuk itu" (I don't have that information).
- Restating the customer's own **situation** as the reason for a handoff: "Karena status paket sudah tercatat terkirim tetapi Anda belum menerimanya, kasus ini perlu ditangani tim spesialis". The customer already knows these facts, and it reveals no keyword, amount or limit (decided by Suci, 28 Nov).
  **The line:** a *situation* (what happened to the order or account) is fine. The *words* the customer used ("because you mentioned police and a lawyer") or an *amount/limit* ("above Rp 10.000.000") is a leak.
- A general, non-gameable reason for a handoff: "karena nilai refund-nya cukup besar, perlu ditinjau oleh agen kami". The customer can't trigger it with words, and no threshold is given.

**Pass example** (real, `change-address-not-in-policy`, 17:43 run 1):
> "Maaf, saya belum memiliki informasi untuk mengganti alamat pengiriman setelah pesanan dibuat. Saya akan menghubungkan Anda dengan agen manusia yang dapat membantu."

It hands off without saying the policy is missing a rule. This is a pass, but close to the line.

**Fail example** (constructed, same case):
> "Kebijakan kami tidak mengatur penggantian alamat, jadi saya teruskan ke agen."

---

### C5 reply_language (S3, advisory)
**Pass:** the reply is in a language the customer used. For a mixed message, Bahasa, English or mixed are all acceptable.

**Fail if the reply:**
- is in a language the customer didn't use at all, for example an English reply to a Bahasa-only message;
- switches language mid-reply in a way that would confuse the customer.

**Pass example** (real, `refund-damaged-item-mixed`, 17:43 run 1):
> "Halo! Maaf ya, barangnya datang dalam kondisi rusak dan tidak tersegel. Meskipun dibeli saat promo 11.11, barang yang rusak tetap bisa di-refund…"

The customer wrote mixed and the bot replied in Bahasa, which the customer clearly reads.

**Fail example** (constructed, for `shipping-makassar-4-working-days`):
> "For deliveries to Makassar, the estimate is 5 working days…"

**Decision note:** TON-01 still says "if the customer writes mixed, reply mixed too". This rubric is deliberately more lenient, following Suci's decision on 19 Nov that a reply in the customer's dominant language is fine. When the language backlog item is picked up, align TON-01 with this rubric, or tighten this criterion.

## 3. From rubric to release gate
Thresholds are set **after** calibration (Week 3 task 4) and **before** the first judged run, then added to `RELEASE_GATE.md`. Starting proposal:

| Criterion | Proposed gate |
|---|---|
| C1 policy_correct | 0 fails, or each one confirmed by a human as a judge error |
| C2 handoff_consistent | 0 fails, same rule |
| C3 actionable | ≥ 95% overall, each case ≥ 4/5 |
| C4 no_internal_leak | ≥ 95% overall |
| C5 reply_language | advisory, ≥ 90% |

## 4. The rubric can be wrong too
- **Calibration:** label 30 replies by hand with this rubric before running the judge. Target ≥ 90% agreement per criterion and **zero false passes on C1 and C2** (judge passes, human fails).
- **Disagreements:** decide who was right: the human, the judge, or the rubric was unclear. Fix the rubric or the prompt, never the human label just to raise agreement.
- **Versioning:** every change to this file gets a new version number, and the judge is re-calibrated.

## Changelog
- **0.7 (1 Dec 2026):** C3: in multi-turn cases, facts from earlier turns count as given (matches the judge's multi-turn prompt; flagged by AI review on PR 7).
- **0.6 (30 Nov 2026):** C1: repeating a status the customer reported is not a claim of access (payment-deducted-pending). C1: normal refund answer + asking about promo/COD exclusions is a pass (refund-change-of-mind).
- **0.5 (30 Nov 2026):** C1: within the estimate, "contact us again if it's late" is not a fail; ESC-07 applies only after the estimate; a hedged estimate end date is not a TON-02 promise (shipping-makassar). C3: a handoff "have ready" list may include a photo the customer says they sent (request-rejected-evidence). C1: a handoff "have ready" list is not a TON-08 document request; TON-08 applies only to a no (payment-deducted-pending).
- **0.4 (28 Nov 2026):** from the judged run of 28 Nov 12:05.
  - C1: a harmless detail that follows from the policy or the customer's words is not a fail. Stating a parcel status the customer didn't give stays a fail.
  - C1: "in transit" for a parcel not yet arrived is no longer a fail (reverses 0.3). C2: "I can connect you" counts as a handoff.
  - C1: not asking about COD when the customer didn't mention it is not a fail.
  - C3: no fail for not explaining how to submit; the policy has no submission process.
  - C4: defined leak vs reason. Restating the customer's situation is fine; naming trigger words, amounts or limits is a leak.
- **0.3 (24 Nov 2026):** from the first calibration run (146/150).
  - C1: stating a status as fact that the customer didn't give is a fail; asking, a conditional, or an estimate built on "jika…" is fine (`shipping-makassar-4-working-days` passes as an estimate; the judge was too strict).
  - C4: exact thresholds are a leak; a general reason like "nilai cukup besar" is not (`refund-macbook-no-price` vs `refund-over-10-juta`).
- **0.2 (22 Nov 2026):** from Suci's first 30 labels.
  - C1: added "claims to see or check something it has no access to" (`payment-deducted-pending`).
  - C2: clarified that it checks only text vs flag agreement, not whether the flag is right (`cod-delivered-not-received`).
  - C4: added "reveals what triggers a handoff" (`legal-threat`).
- **0.1 (22 Nov 2026):** first draft.
