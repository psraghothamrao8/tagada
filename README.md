# Tagada

**The polite, persistent receivables agent for Indian MSMEs.**

*Tagada* (तगादा) is what an Indian supplier calls the follow-up for money they are owed. Every small manufacturer
does it by hand: scrolling WhatsApp, matching UPI and NEFT narrations to invoices, remembering who promised what,
and deciding whether to nudge, wait, call, or hold the next dispatch. Indian MSMEs have lakhs of crores stuck in
delayed payments, and most of that chasing is done by the owner, from memory, in four languages.

Tagada reads the same paper the owner reads (invoices, purchase orders, debit notes, accounts emails, WhatsApp
exports, the bank statement and the factory's own dispatch and final-inspection log), rebuilds the books, and every
morning gives the owner a short queue: what to send, to whom, in which language, and why. When the evidence is weak
it asks the owner a question instead of guessing. The owner approves; nothing is sent without them.

![Tagada morning queue](docs/img/queue.png)

Built for **Infer-a-thon with Superlinked**, Track 1: Agentic Businesses in India.

**Guided online demo (5 steps, no install):** https://psraghothamrao8.github.io/tagada/ · **Demo video (2 min, captions):** https://youtu.be/Pu9_oXqEaBg · **Deck:** [docs/Tagada_deck.pdf](docs/Tagada_deck.pdf)

## What it handles (all in the sample data)

| Buyer | Situation | What Tagada does |
| --- | --- | --- |
| Patil Auto (Marathi) | Promised "सोमवार ७ डिसेंबरला RTGS"; a debit note rejects 120 bushes for oversize OD | Waits on the promise. Matches the rejected lot to our final-inspection log (within spec, calibrated gauge), checks the 15-day objection clock, offers a joint check and asks only for the undisputed ₹2,28,920. |
| Sharma Engg (Hinglish) | Broke a promise, paid ₹50,000 by UPI, now says "15 tarikh tak" | Thanks for the part payment, states the exact ₹1,27,000 balance, locks 15 Dec in writing. |
| Lakshmi Tools (Tamil) | Post-dated cheque bounced, two messages unanswered | Owner should call; gives a Tamil call script. Legal options stay in a private note. |
| Rao Fabricators (Kannada) | Good payer, invoice due in 3 days, sent an advance for a different PO | Thanks for the advance (kept against RF-0915, not this invoice) and a courteous pre-due note. |
| Mehta Traders (Gujarati) | "200 નંગ ઓછા આવ્યા છે" (200 pieces short), 47 days after delivery | Stops chasing the disputed ₹14,160, shares our dispatch record (40 sealed boxes of 50), asks for the GRN and the undisputed ₹1,27,440. |
| Bharat Pumps Ltd (email) | AP says "invoice not found", 70+ days overdue | Formal email resending invoice with PO and GRN refs, a gentle MSMED Act / s.43B(h) reminder. |
| Singh Agro (Hindi) | Overdue, and a new urgent PO would cross the credit limit | Warm ask for the overdue amount before dispatch; tells dispatch to hold. |
| Deshmukh Electricals (Marathi) | One NEFT for two invoices, ₹2,180 short with no reason | Allocates the lump sum oldest first, asks the owner "ask them or write it off?", and drafts a polite query. |

## How it works

```
documents, chats, bank  ──►  small models on SIE (read)  ──►  ledger + promise book (code)
                                                              │
                                             rules engine: which actions are even allowed
                                                              │
                                    LLM: choose among allowed actions, draft in buyer's language
                                                              │
                         guardrails on SIE + code: numbers match books, invoices exist, tone polite
                                                              │
                                              owner's morning queue (approve / WhatsApp / email)
```

Small models served by the **Superlinked Inference Engine (SIE)**, running on a CPU laptop (8 GB RAM; `run_day.ps1`
loads one model at a time so they fit):

| Job | SIE primitive | Model |
| --- | --- | --- |
| Pull invoice numbers, totals, dates, PO refs from documents; dates, amounts and quantities from chats in any script | Extract | `urchade/gliner_multi-v2.1` |
| Intent of each buyer message (promise, paid, part-paid, dispute, new order, advance, delay); tone guardrail on every draft | Extract (zero-shot classification) | `knowledgator/gliclass-multilang-mini` |
| Match each bank narration and document to the right buyer and invoice; document type; match a debit note to our QC lot | Score (rerank) | `jinaai/jina-reranker-v2-base-multilingual` |

The LLM (Gemini Flash) is used only for what small models cannot do: turning "next week" or "15 tarikh" into a
date, choosing between allowed actions, and writing the message. Greetings and our own messages never reach it.
A full run of the sample business makes about 9 LLM calls against roughly 100 small-model reads.

### MSME law, computed not quoted

For every invoice Tagada runs the MSMED Act 2006 clock: due 45 days (or the agreed terms, if shorter) from delivery,
which counts as deemed acceptance unless the buyer objects within 15 days (s.15); after that the buyer owes compound
interest with monthly rests at three times the RBI Bank Rate (s.16, rate configurable in `data/business.json`). The
interest is shown to the owner as an indicative figure and never sent to a buyer. For company buyers it can mention,
softly and only in a formal email, that dues unpaid past this limit are not deductible for them (Income-tax Act 1961
s.43B(h), now s.37(2)(g) of the Income-tax Act 2025).

### Why not just ask an LLM?

`python -m tagada.bench gemini-3.5-flash-lite` gives a plain LLM wrapper the same raw paper (invoices, chats, bank
statement, QC log), the same action menu, the same house voice and the same model as Tagada, and scores both with the
same deterministic checks against an answer key written from the books:

| On the 8 demo buyers | Tagada | Plain LLM wrapper |
| --- | --- | --- |
| Buyers handled right | 8 | 5 |
| Required steps missed | 0 | 2 |
| Harmful actions (nudge on a promised day, chase a dispute) | 0 | 1 |
| Invoice balances wrong (lump sums, bounced cheques, debit notes) | 0 | 2 |
| Numbers in messages that are not in the books | 0 | 2 |

Eight buyers is a small test; it is there to show where wrappers fail (arithmetic across part payments and lump sums,
dates relative to promises, disputes treated as debts), not to claim a benchmark.

### Agent behaviour the judges can check

- **Rules before reasoning.** The rules engine removes actions the facts forbid: no reminder before a promised
  date, no chasing a disputed amount, hold dispatch only when a new PO would break the credit limit, owner call only
  after a bounced cheque or a broken promise with unanswered messages.
- **Promise ledger.** Every promise is tracked as future, due today, kept or broken.
- **Guardrails.** Every number in a draft must exist in the books (Indic digits included), every invoice cited must
  exist, and a multilingual classifier must read the draft as polite. A failing draft is rewritten once, then held
  for the owner.
- **Loop.** Paste a buyer's reply in any language; Tagada reads it, updates the promise book and re-plans that buyer.
- **Questions, not guesses.** A weak bank match or an unexplained short payment becomes a question for the owner;
  the day is planned with a safe default and re-planned when the owner answers.
- **Owner in control.** Messages open in WhatsApp (wa.me) or the mail client prefilled; nothing is sent automatically.

## Run it

```bash
docker run -d --name sie -p 8080:8080 -v sie-hf-cache:/app/.cache/huggingface ghcr.io/superlinked/sie-server:latest-cpu-default
pip install -r requirements.txt
export GEMINI_API_KEY=...        # free key from Google AI Studio
python -m tagada.agent           # builds data/state.json (Windows, 8 GB: run_day.ps1)
python -m tagada.bench           # optional: Tagada vs a plain LLM wrapper
uvicorn app:app --port 8000      # open http://localhost:8000 (guided demo bar at the top)
python web/build_static.py       # rebuild the online demo page docs/index.html from the cached run
```

First run downloads the three small models (about 2 GB) and takes a few minutes on CPU; SIE and LLM results are
cached in `data/.sie_cache` and `data/.llm_cache` (committed), so the demo day replays without a key or a GPU.

## Data

All business data in `data/` is invented for the demo: the company, buyers, phone numbers, GSTIN, Udyam number
and bank details are samples. Replace `data/` with your own exports to try it on real books.

## License

MIT
