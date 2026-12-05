# Tagada

**The polite, persistent receivables agent for Indian MSMEs.**

*Tagada* (तगादा) is what an Indian supplier calls the follow-up for money they are owed. Every small manufacturer
does it by hand: scrolling WhatsApp, matching UPI and NEFT narrations to invoices, remembering who promised what,
and deciding whether to nudge, wait, call, or hold the next dispatch. Indian MSMEs have lakhs of crores stuck in
delayed payments, and most of that chasing is done by the owner, from memory, in four languages.

Tagada reads the same paper the owner reads (invoices, purchase orders, accounts emails, WhatsApp exports and the
bank statement), rebuilds the books, and every morning gives the owner a short queue: what to send, to whom, in
which language, and why. The owner approves; nothing is sent without them.

Built for **Infer-a-thon with Superlinked**, Track 1: Agentic Businesses in India.

## What it handles (all in the sample data)

| Buyer | Situation | What Tagada does |
| --- | --- | --- |
| Patil Auto (Marathi) | Promised "सोमवार ७ डिसेंबरला RTGS" | Waits. No nudge on the promised day; checks the bank tonight. |
| Sharma Engg (Hinglish) | Broke a promise, paid ₹50,000 by UPI, now says "15 tarikh tak" | Thanks for the part payment, states the exact ₹1,27,000 balance, locks 15 Dec in writing. |
| Lakshmi Tools (Tamil) | Post-dated cheque bounced, two messages unanswered | Owner should call; gives a Tamil call script. Legal options stay in a private note. |
| Rao Fabricators (Kannada) | Good payer, invoice due in 3 days, sent an advance for a different PO | Thanks for the advance (kept against RF-0915, not this invoice) and a courteous pre-due note. |
| Mehta Traders (Gujarati) | "200 નંગ ઓછા આવ્યા છે" (200 pieces short) | Stops chasing the disputed amount, proposes a credit note, asks for the GRN. |
| Bharat Pumps Ltd (email) | AP says "invoice not found", 70+ days overdue | Formal email resending invoice with PO and GRN refs, a gentle MSMED Act / s.43B(h) reminder. |
| Singh Agro (Hindi) | Overdue, and a new urgent PO would cross the credit limit | Warm ask for the overdue amount before dispatch; tells dispatch to hold. |
| Deshmukh Electricals (Marathi) | Paid in full by NEFT | Thank-you, invoice closed. |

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

Small models served by the **Superlinked Inference Engine (SIE)**, running on a CPU laptop:

| Job | SIE primitive | Model |
| --- | --- | --- |
| Pull invoice numbers, totals, dates, PO refs from documents; dates, amounts and quantities from chats in any script | Extract | `urchade/gliner_multi-v2.1` |
| Intent of each buyer message (promise, paid, part-paid, dispute, new order, advance, delay); tone guardrail on every draft | Extract (zero-shot classification) | `knowledgator/gliclass-multilang-mini` |
| Match each bank narration and document to the right buyer and invoice; document type | Score (rerank) | `jinaai/jina-reranker-v2-base-multilingual` |

The LLM (Gemini Flash) is used only for what small models cannot do: turning "next week" or "15 tarikh" into a
date, choosing between allowed actions, and writing the message. Greetings and our own messages never reach it.
A full run of the sample business makes about 9 LLM calls against roughly 100 small-model reads.

### Agent behaviour the judges can check

- **Rules before reasoning.** The rules engine removes actions the facts forbid: no reminder before a promised
  date, no chasing a disputed amount, hold dispatch only when a new PO would break the credit limit, owner call only
  after a bounced cheque or a broken promise with unanswered messages.
- **Promise ledger.** Every promise is tracked as future, due today, kept or broken.
- **Guardrails.** Every number in a draft must exist in the books (Indic digits included), every invoice cited must
  exist, and a multilingual classifier must read the draft as polite. A failing draft is rewritten once, then held
  for the owner.
- **Loop.** Paste a buyer's reply in any language; Tagada reads it, updates the promise book and re-plans that buyer.
- **Owner in control.** Messages open in WhatsApp (wa.me) or the mail client prefilled; nothing is sent automatically.

## Run it

```bash
docker run -d --name sie -p 8080:8080 -v sie-hf-cache:/app/.cache/huggingface ghcr.io/superlinked/sie-server:latest-cpu-default
pip install -r requirements.txt
export GEMINI_API_KEY=...        # free key from Google AI Studio
python -m tagada.agent           # builds data/state.json
uvicorn app:app --port 8000      # open http://localhost:8000
```

First run downloads the three small models (about 2 GB) and takes a few minutes on CPU; SIE and LLM results are
cached in `data/`, so later runs only pay for new text.

## Data

All business data in `data/` is invented for the demo: the company, buyers, phone numbers, GSTIN, Udyam number
and bank details are samples. Replace `data/` with your own exports to try it on real books.

## License

MIT
