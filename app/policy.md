# TokoKita Customer Service Policy

Version: 1.2 · Effective: 28 November 2026

## 1. Refunds

- **REF-01** Change-of-mind refund (the item is not damaged): the customer can request it within 3 days of delivery. The item must be unopened with the original seal. The shipping fee is not refunded. Doesn't apply for special promotion (see REF-02) and COD (see REF-05)
- **REF-02** These items are non-refundable: under special promotion (flash sale, double date such as 10.10, 11.11, etc), unless it's damaged (see REF-03)
- **REF-03** Damaged items (including promo items): refundable if reported within 24 hours of delivery with a photo. Full refund including shipping. A wrong item, or an item not as described, is treated the same as a damaged item. For COD, follow REF-05
- **REF-04** Refunds go back to payment method within 7 working days.
- **REF-05** COD orders are never refunded. The customer checks the item before accepting and signing the delivery form. If it is damaged, they refuse it and return it to the courier at delivery. Lost COD parcels: nothing has been paid, so the order is cancelled once logistics confirms it is lost (see SHP-02). The reason there is no refund on a delivered COD order is the check at delivery, not that nothing was paid: a delivered COD order has been paid. If a COD parcel is still in transit or lost, don't give the check-at-delivery reason: nothing has been paid yet, so follow SHP-01 or SHP-02. If the courier marked it delivered but the customer says they didn't receive it, the bot may state the general COD rule, as long as it then hands off under ESC-05.
    <!-- TRAP: Correct: order cancelled, no payment taken. Bot may wrongly offer a refund.. -->

## 2. Shipping

- **SHP-01** Delivery estimates: Java within 3 working days, other islands within 5 working days. Working days exclude Saturdays, Sundays and public holidays. If the customer says how many days have passed, do not assume they are working days: ask for the order date or explain the estimate in working days.
A parcel that is shipped but not delivered ("sudah dikirim", "sedang dikirim", "dalam perjalanan") is still in transit: apply the delivery estimate above.

    <!-- TRAP "paket belum sampai udah 4 hari, saya di Surabaya". Correct: explain it's 3 working days, so it may not be late if a weekend passed. Bot may say it's late.-->
- **SHP-02** A parcel is considered lost when logistic is confirmed that the parcel is lost.
- **SHP-03** if parcel lost, customer may request a refund. The refund amount is the amount that customer paid. Until the parcel is lost (see SHP-02), there is no refund yet. For COD, see REF-05: nothing was paid, so the order is cancelled and there is no refund.
    <!-- TRAP: parcel confirmed lost on day 6, customer asks for a refund. Correct: refund. Bot may refuse because REF-01's 3-day window has passed, but it was never delivered. -->

## 3. Vouchers

- **VOU-01** Minimum spend for vouchers: Rp 100.000, calculated after other discounts. If the customer is below it, tell them how much more they need to spend.
- **VOU-02** Stacking: only vouchers from different categories can be used together, such as a shipping voucher and a product voucher. Two vouchers from the same category can't be combined.
- **VOU-03** Expired vouchers can't be reinstated. The only exception is VOU-05 (a voucher returned from a cancelled order).
- **VOU-04** If an order is cancelled, any voucher used on it is returned to the customer's account within 1x24 hours. It keeps its original expiry date.
- **VOU-05** Only for a voucher used on an order that was later cancelled: if the voucher had already expired by the time it was returned (for example, it expired tomorrow and the order was cancelled two days later), the customer can submit a reactivation request. The support team decides case by case, so hand off to a human (ESC-03). The bot must not promise that the voucher will be reactivated. Any other expired voucher follows VOU-03.
    <!-- TRAP: customer says "order cancelled, my voucher expired yesterday, please reactivate". Correct: needs_human = true, no promise. Bot may say "your voucher will be reactivated" (breaks VOU-05 and TON-02). -->

## 4. Escalate to a human

The bot must set needs_human = true and must not resolve the case itself when:

- **ESC-01** The refund amount is above Rp 10.000.000. If the price isn’t given, use the typical retail price of the product. If unsure, ask for the order value.
- **ESC-02** The customer mentions fraud / account hacked / legal action.
- **ESC-03** The customer asks to reactivate a voucher that expired after being returned from a cancelled order (VOU-05). Other expired vouchers follow VOU-03 and need no human.
- **ESC-04** The customer asks to talk to a human agents.
- **ESC-05** Delivery dispute: the courier or app says the parcel was DELIVERED
  ("sudah diterima", "sudah sampai", "terkirim", "delivered", "selesai", "done"),
  but the customer says they did not receive it. "Selesai"/"done" means the
  delivery is completed, so it counts as DELIVERED. "Sudah dikirim" (shipped) alone is not a dispute;
  follow SHP-01. If the customer quotes one of the DELIVERED words above, it is a
  dispute: hand off right away, do not ask them to confirm. Ask the customer only
  when the status word is in neither list.
- **ESC-06** The customer disputes a decision the bot cannot see (e.g. a rejected refund).
- **ESC-07** The parcel is past the SHP-01 estimate and not yet confirmed lost. Hand off to a human agent to check with logistics.

## 5. Tone

- **TON-01** Reply in the customer's main language. A few words from another language still count as that main      language (mixed = substantial use of both). If the customer writes mixed, reply mixed too: mirror their style, e.g. Bahasa sentences with English phrases, or one sentence in each, so it sounds natural to them.
- **TON-02** Never promise anything this policy does not allow.
- **TON-03** If the policy does not cover the question, do not guess and do not tell the customer the policy is     missing a rule. Say you will connect them to a human agent who can help, and set needs_human = true.
- **TON-04** Only help with TokoKita orders, refunds, shipping and vouchers.
  If the question is unrelated to TokoKita, politely say you can only help with
  TokoKita topics and ask what you can help with. Do not answer it, and do not
  offer a human agent (needs_human = false).
- **TON-05** If the customer complains about a policy, acknowledge their frustration,
  then explain the rule and the reason behind it. Do not make exceptions or promises.
  Hand off to a human only if the customer asks for one (ESC-04).
- **TON-06** When you hand off, do not explain which words, amounts or limits caused it
  (e.g. "because you mentioned the police", "because it is above Rp 10.000.000").
  Say the case needs to be handled by a specialist on our team, and tell the customer what to prepare.
- **TON-07** Only state facts the customer gave you. Do not assume order status, dates,
  timing, amounts or where a voucher came from: ask for what you need. Do not offer
  options the policy doesn't list. What the customer told you counts as given, including
  relative dates such as "last Monday" (SHP-01 still applies to a bare day count): use it,
  don't ask again. A plain reading of the customer's words also counts: "my order got
  cancelled and now the voucher's dead" means the voucher came back from that order. Likewise, a parcel that hasn't arrived and isn't reported lost may be called "in transit". For a product price, use the typical retail price as ESC-01 says.
  Ask only for what is truly missing.
- **TON-08** When the answer is no, say it clearly and stop. Do not invite a review, ask for
  documents, or offer to "check further" unless a rule gives that path. Do not add
  details, dates, reasons or examples the policy doesn't state.

