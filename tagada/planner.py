"""Decide what to do about each buyer today, draft it in their language,
and check the draft before the owner sees it."""
from __future__ import annotations

import datetime as dt
import json
import re

from . import llm, sie

ACTIONS = {
    "thank_and_close": "Payment fully received: send a short thank-you and confirm the invoice is closed.",
    "acknowledge_advance": "An advance for a future order came in: thank them and confirm it is kept against that order.",
    "pre_due_reminder": "An invoice falls due within 7 days: a courteous heads-up with the amount and date.",
    "wait_for_promise": "The buyer promised a date that is today or still ahead: send nothing, check the bank after that date.",
    "confirm_balance_and_promise": "Part payment came in: thank them, state the exact balance and get the next date in writing.",
    "resolve_dispute": ("The buyer raised a quantity or quality issue: stop chasing the disputed amount, answer with our own "
                        "evidence (dispatch count, final inspection, gauge calibration), propose a fair next step (joint "
                        "inspection, return of rejected parts, or a credit note if our records support the claim), and ask "
                        "them to release the undisputed balance."),
    "resend_documents": "The buyer's accounts team cannot process the invoice: resend it with PO and GRN references, formally.",
    "hold_dispatch": "A new order would push the buyer over the credit limit: ask, warmly, for the overdue amount or a part payment before dispatch.",
    "owner_call": "The buyer has gone silent after a bounced cheque or broken promise: the owner should call personally; give a short call script.",
    "gentle_nudge": "Overdue with no promise on record: a warm reminder that asks for a date.",
    "clarify_short_payment": "A lump-sum payment came in short with no reason: thank them for it and politely ask what the difference is for.",
}
MANDATORY = {"wait_for_promise", "thank_and_close", "acknowledge_advance", "resolve_dispute", "resend_documents", "hold_dispatch",
             "owner_call", "clarify_short_payment"}

NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
INDIC_DIGITS = str.maketrans("०१२३४५६७८९௦௧௨௩௪௫௬௭௮௯೦೧೨೩೪೫೬೭೮೯૦૧૨૩૪૫૬૭૮૯",
                             "0123456789" * 4)
TONE = [
    "A polite, respectful business reminder or thank-you note between long-time partners.",
    "A message that threatens legal action, court, police, a legal notice or public shaming.",
    "A rude, sarcastic or insulting message.",
]


def normalise_commitments(biz: dict, chats: dict) -> dict:
    """One batched LLM call: only messages SIE flagged as carrying payment
    information are sent; greetings and our own messages never reach the LLM."""
    flagged = []
    for bid, msgs in chats.items():
        for k, m in enumerate(msgs):
            if not m["ours"] and m["intent"] != "other":
                flagged.append({"id": f"{bid}:{k}", "sent_on": m["date"], "text": m["text"],
                                "intent_from_small_model": m["intent"],
                                "spans_from_small_model": [s["text"] for s in m["spans"]]})
    if not flagged:
        return {}
    prompt = f"""You read WhatsApp messages from Indian buyers to a small manufacturer
(many languages and scripts). For each message return what the buyer committed to.
Resolve relative dates ("next week", "15 tarikh", "सोमवार") against the message's sent_on date.
"Next week" means the Monday to Saturday after sent_on; use the Saturday as promised_date.
Return a JSON list of objects: id, kind (promise|paid|partial|dispute|new_order|advance|delay|none),
promised_date (YYYY-MM-DD or null), amount (number or null), invoice_refs (list of 4-digit strings),
quantity_short (number or null), english (one-line English gloss).
Messages: {json.dumps(flagged, ensure_ascii=False)}"""
    out = llm.ask_json(prompt)
    if isinstance(out, dict):
        out = next((v for v in out.values() if isinstance(v, list)), [out])
    return {o["id"]: o for o in out if isinstance(o, dict) and "id" in o}


def buyer_facts(biz: dict, b: dict, invoices: list, pos: list, emails: list, chats: dict,
                commitments: dict, bank: list, questions: list | None = None) -> dict:
    as_of = dt.date.fromisoformat(biz["as_of"])
    mine = [i for i in invoices if i["buyer"] == b["id"]]
    open_inv = [i for i in mine if i["status"] != "paid"]
    msgs = chats.get(b["id"], [])
    promises, disputes = [], []
    for k, m in enumerate(msgs):
        c = commitments.get(f"{b['id']}:{k}")
        if not c:
            continue
        m["commitment"] = c
        if c["kind"] in ("promise", "delay", "partial") and c.get("promised_date"):
            pd = dt.date.fromisoformat(c["promised_date"])
            refs = c.get("invoice_refs") or []
            still_open = any(i["no"][-4:] in refs or not refs for i in open_inv)
            state = "kept" if not still_open else ("broken" if pd < as_of else ("due_today" if pd == as_of else "future"))
            promises.append({"on": m["date"], "date": c["promised_date"], "state": state,
                             "said": m["text"], "english": c.get("english")})
        if c["kind"] == "dispute":
            refs = c.get("invoice_refs") or []
            inv = next((i for i in mine if i["no"][-4:] in refs), open_inv[0] if open_inv else None)
            d = {"on": m["date"], "said": m["text"], "english": c.get("english"),
                 "quantity_short": c.get("quantity_short"), "invoice": inv["no"] if inv else None}
            if inv:
                late = (dt.date.fromisoformat(m["date"]) - dt.date.fromisoformat(inv["delivered"])).days
                d["days_after_delivery"] = late
                d["objection_within_15_days"] = late <= 15
                if c.get("quantity_short") and inv.get("rate"):
                    d["disputed_value_incl_gst"] = round(c["quantity_short"] * inv["rate"] * 1.18, 2)
                    d["undisputed_balance"] = round(inv["balance"] - d["disputed_value_incl_gst"], 2)
            if inv and inv.get("qc"):
                d["our_dispatch_record"] = {k: inv["qc"][k] for k in ("lot", "dispatched_qty", "boxes", "count_check", "lr_no", "pod_date")}
            d["source"] = "whatsapp"
            disputes.append(d)
    live = [p for p in promises if p["state"] in ("future", "due_today")]
    for p in live[:-1]:
        p["state"] = "superseded"
    for inv in mine:
        for dn in inv.get("debit_notes", []):
            d = {"source": "debit_note", "on": dn["date"], "invoice": inv["no"], "debit_note": dn.get("no"),
                 "said": dn["reason"], "rejected_qty": dn.get("rejected_qty"), "debit_value": dn.get("value"),
                 "buyer_measured": dn.get("measured"), "spec": dn.get("spec")}
            late = (dt.date.fromisoformat(dn["date"]) - dt.date.fromisoformat(inv["delivered"])).days
            d["days_after_delivery"] = late
            d["objection_within_15_days"] = late <= 15
            qc = dn.get("qc_row") or inv.get("qc")
            if qc:
                d["our_final_inspection"] = {k: qc[k] for k in ("lot", "final_inspection", "spec", "dispatched_qty")}
                d["lot_matches"] = (dn.get("lot") == qc["lot"])
                rng = re.findall(r"(\d+\.\d+)", qc["final_inspection"])
                if dn.get("spec") and len(rng) >= 2:
                    lo, hi = float(rng[0]), float(rng[1])
                    nom, tol = dn["spec"]
                    d["our_readings_within_spec"] = (nom - tol) <= lo and hi <= (nom + tol)
                    d["buyer_reading_within_spec"] = abs(dn["measured"] - nom) <= tol if dn.get("measured") else None
            if d.get("debit_value"):
                d["undisputed_balance"] = round(inv["balance"] - d["debit_value"], 2)
            disputes.append(d)
    last_ours = max((m["date"] for m in msgs if m["ours"]), default=None)
    last_theirs = max((m["date"] for m in msgs if not m["ours"]), default=None)
    unanswered = sum(1 for m in msgs if m["ours"] and (last_theirs is None or m["date"] > last_theirs))
    new_pos = [p for p in pos if p["buyer"] == b["id"]]
    exposure = sum(i["balance"] for i in open_inv) + sum((p.get("value") or 0) for p in new_pos)
    adv = [e for e in bank if e.get("kind") == "advance" and e.get("buyer") == b["id"]]
    return {
        "buyer": {k: b[k] for k in ("name", "city", "language", "contact", "since", "credit_limit", "terms_days", "channel")},
        "msme_note": b.get("msme_buyer_note"),
        "invoices": [{"no": i["no"], "date": i["date"], "due": i["due"], "total": i["total"],
                      "received": i["received"], "balance": i["balance"], "status": i["status"],
                      "days_overdue": i["days_overdue"], "days_since_invoice": i["days_since_invoice"],
                      "cheque_bounced": i["bounced"], "po": i.get("po"), "delivered": i.get("delivered"),
                      "msmed_due": i.get("msmed_due"), "msmed_days_late": i.get("msmed_days_late"),
                      "msmed_interest_indicative": i.get("msmed_interest"), "written_off": i.get("written_off", 0)}
                     for i in mine],
        "short_payments": [{"date": e["date"], "paid": e["credit"], "short": e["short"], "invoices": list(e["allocation"]),
                            "owner_said": next((q["answer"] for q in (questions or []) if q["id"] == f"short:{e['id']}"), None)}
                           for e in bank if e.get("kind") == "lump_sum" and e.get("buyer") == b["id"] and e.get("short", 0) > 1],
        "promises": promises,
        "disputes": disputes,
        "new_purchase_orders": [{"no": p["no"], "value": p.get("value"), "needed_by": p.get("needed_by")} for p in new_pos],
        "exposure_if_dispatched": round(exposure, 2),
        "over_credit_limit": exposure > b["credit_limit"],
        "advances_received": [{"date": e["date"], "amount": e["credit"], "for": e.get("ref")} for e in adv],
        "accounts_emails": [{"date": e["date"], "text": e["text"]} for e in emails if e["buyer"] == b["id"]],
        "our_unanswered_messages": unanswered,
        "last_contact": {"ours": last_ours, "theirs": last_theirs},
        "recent_chat": [{"date": m["date"], "from": "us" if m["ours"] else "buyer", "text": m["text"]} for m in msgs[-6:]],
    }


def allowed_actions(f: dict, as_of: dt.date) -> list[str]:
    inv = f["invoices"]
    open_inv = [i for i in inv if i["status"] != "paid"]
    acts = []
    if any(i["status"] == "paid" for i in inv) and any(i["days_since_invoice"] < 90 for i in inv if i["status"] == "paid"):
        acts.append("thank_and_close")
    if any(sp["owner_said"] != "write_off" for sp in f.get("short_payments", [])):
        acts.append("clarify_short_payment")
    if f["advances_received"]:
        acts.append("acknowledge_advance")
    if any(i["status"] == "open" and 0 <= -i["days_overdue"] <= 7 for i in open_inv):
        acts.append("pre_due_reminder")
    if any(p["state"] in ("future", "due_today") for p in f["promises"]):
        acts.append("wait_for_promise")
    if any(0 < i["received"] < i["total"] for i in open_inv):
        acts.append("confirm_balance_and_promise")
    if f["disputes"]:
        acts.append("resolve_dispute")
    if f["accounts_emails"]:
        acts.append("resend_documents")
    if f["new_purchase_orders"] and f["over_credit_limit"]:
        acts.append("hold_dispatch")
    if any(i["cheque_bounced"] for i in open_inv) or (
            any(p["state"] == "broken" for p in f["promises"]) and f["our_unanswered_messages"] >= 2):
        acts.append("owner_call")
    if any(i["status"] == "overdue" for i in open_inv) and not any(
            p["state"] in ("future", "due_today") for p in f["promises"]) and not f["disputes"]:
        acts.append("gentle_nudge")
    return acts


def allowed_numbers(f: dict, biz: dict) -> set[float]:
    nums = set()
    for i in f["invoices"]:
        nums |= {i["total"], i["received"], i["balance"], float(i["no"][-4:]), float(i["days_overdue"]),
                 float(i["days_since_invoice"])}
        for d in (i["date"], i["due"]):
            nums |= {float(x) for x in d.split("-")}
    for p in f["new_purchase_orders"]:
        nums |= {p["value"] or 0}
    for a in f["advances_received"]:
        nums |= {a["amount"]}
        nums |= {float(x) for x in re.findall(r"\d+", a.get("for") or "")}
    for p in f["new_purchase_orders"]:
        nums |= {float(x) for x in re.findall(r"\d+", p.get("no") or "")}
    for p in f["promises"]:
        nums |= {float(x) for x in p["date"].split("-")}
    for d in f["disputes"]:
        for k in ("quantity_short", "disputed_value_incl_gst", "undisputed_balance", "days_after_delivery",
                  "rejected_qty", "debit_value", "buyer_measured"):
            if d.get(k):
                nums.add(float(d[k]))
        for v in (d.get("spec") or []):
            nums.add(float(v))
        for rec in (d.get("our_dispatch_record"), d.get("our_final_inspection")):
            for x in re.findall(r"\d+(?:\.\d+)?", json.dumps(rec or {})):
                nums.add(float(x))
    for sp in f.get("short_payments", []):
        nums |= {float(sp["paid"]), float(sp["short"])}
    for i in f["invoices"]:
        nums |= {float(i.get("msmed_interest_indicative") or 0), float(i.get("msmed_days_late") or 0)}
        for d in (i.get("delivered"), i.get("msmed_due")):
            if d:
                nums |= {float(x) for x in d.split("-")}
    nums |= {float(x) for x in biz["as_of"].split("-")}
    nums |= {float(f["buyer"]["credit_limit"]), float(f["buyer"]["since"]), float(f["buyer"]["terms_days"]),
             float(f.get("exposure_if_dispatched") or 0)}
    for i in f["invoices"]:
        nums |= {float(x) for x in re.findall(r"\d+", i.get("po") or "")}
    open_bal = [i["balance"] for i in f["invoices"] if i["balance"] > 1]
    nums |= {round(sum(open_bal), 2), round(sum(i["total"] for i in f["invoices"]), 2)}
    for d in f["disputes"]:
        if d.get("undisputed_balance") is not None:
            nums.add(round(sum(open_bal) - (d.get("debit_value") or d.get("disputed_value_incl_gst") or 0), 2))
    nums |= {15.0, 16.0, 43.0, 45.0, 2006.0, 3.0, 138.0, 1.0, 2.0, 7.0, 10.0, 18.0, 26.0, 27.0}
    return nums


def check_draft(text: str, f: dict, biz: dict, known_refs: set[str]) -> list[str]:
    problems = []
    plain = text.translate(INDIC_DIGITS)
    ok = allowed_numbers(f, biz)
    for tok in NUM_RE.findall(plain):
        v = float(tok.replace(",", ""))
        if v in ok or v < 32 or any(abs(v - a) < 1 for a in ok) or str(int(v)).startswith("9000000"):
            continue
        if any(abs(v - x * 0.18) < 2 or abs(v * 1.18 - x) < 2 for x in ok):
            continue
        problems.append(f"number {tok} is not in the books")
    for ref in re.findall(r"KPC/\d{2}-\d{2}/(\d{4})", plain):
        if ref not in known_refs:
            problems.append(f"invoice {ref} does not exist")
    tone = dict(sie.classify(text, TONE))
    if tone.get(TONE[1], 0) > 0.5 or tone.get(TONE[2], 0) > 0.5:
        bad = "threatening" if tone.get(TONE[1], 0) >= tone.get(TONE[2], 0) else "rude"
        problems.append(f"tone check: reads as {bad} ({max(tone[TONE[1]], tone[TONE[2]]):.2f})")
    return problems


def plan_buyer(biz: dict, f: dict, known_refs: set[str]) -> dict:
    as_of = dt.date.fromisoformat(biz["as_of"])
    allowed = allowed_actions(f, as_of)
    if not allowed:
        return {"actions": [], "allowed": [], "summary": "Nothing to do today."}
    menu = {a: ACTIONS[a] for a in allowed}
    prompt = f"""You are Tagada, the receivables agent of a small Indian manufacturer.
Business: {biz['name']}, {biz['place']}. Owner: {biz['owner']}. House voice: {biz['voice']}
Today is {biz['as_of']}.

Facts about one buyer (computed from invoices, bank statement and chats; trust them):
{json.dumps(f, ensure_ascii=False, indent=1)}

Choose 1 to 3 actions for today, ONLY from this menu (the rules engine already removed the rest):
{json.dumps(menu, indent=1)}
You MUST include these if they are in the menu: {sorted(set(allowed) & MANDATORY)}. When two actions concern the same
buyer on WhatsApp, you may merge them into one message under the first action and set send=false on the second.

Context you may use: the supplier is a Micro enterprise. Under the MSMED Act 2006 (s.15) a buyer must pay
an MSE within 45 days of acceptance, with compound interest at 3x the RBI bank rate after that (s.16), and
under Income Tax s.43B(h) a buyer cannot deduct the expense until it pays an MSE. Mention these ONLY in a
formal email to a company's accounts team, softly, never in WhatsApp to a long-time partner.
Never threaten, never mention court, police or legal notice in a message to the buyer. Escalation options
belong only in "owner_note". Write every message in the first person, as the owner himself.
Never state anything that is not in the facts: do not claim goods were checked, do not promise delivery dates,
do not link an advance to an invoice it was not sent for (an advance belongs to the PO it names).
If a promise is due today or later, no message may remind the buyer about that payment.
When a dispute exists, the only amount you may ask the buyer to release is the dispute's undisputed_balance,
and a debit note is never accepted or rejected in the message: offer a joint check of the held parts and our
inspection record instead. Evidence such as "gauge calibrated" refers to OUR inspection, say so plainly.

For each chosen action return:
- action (menu key)
- invoices (list of invoice numbers it concerns)
- why (2-3 sentences of reasoning grounded in the facts: dates, amounts, what the buyer said)
- send (true if a message goes to the buyer today, false if we only wait or the owner calls)
- channel ("whatsapp", "email" or "call")
- message (the exact text to send, in the buyer's language and script: Marathi in Devanagari, Hindi in
  Devanagari, Hinglish in Roman script, Tamil in Tamil script, Kannada in Kannada script, Gujarati in Gujarati
  script, English for email; for a call, a short call script in the language the owner will speak; empty if send is false
  and channel is not call). Use Indian number formatting (1,27,000). Keep WhatsApp under 70 words, warm, addressed with ji/bhai/sir as fits.
- english (faithful English translation of message)
- next_check (YYYY-MM-DD: when the agent should look again)
- owner_note (one line for the owner only: risk, escalation options, or what to tell dispatch)

Return JSON: {{"summary": one line, "risk": "low"|"medium"|"high", "actions": [...]}}"""
    plan = llm.ask_json(prompt)
    if isinstance(plan, list):
        plan = {"actions": plan, "summary": "", "risk": "medium"}
    while len(plan.get("actions") or []) == 1 and isinstance(plan["actions"][0], dict) and "actions" in plan["actions"][0]:
        plan = plan["actions"][0]
    plan["allowed"] = allowed
    for a in plan.get("actions", []):
        if a.get("action") not in allowed:
            a["blocked"] = f"action {a.get('action')} not allowed by rules"
            a["send"] = False
            continue
        if a.get("message"):
            probs = check_draft(a["message"], f, biz, known_refs)
            if probs:
                fix = llm.ask_json(
                    "Rewrite this message so it fixes these problems, keeping language, script and intent. "
                    f"Problems: {probs}. Facts: {json.dumps(f['invoices'], ensure_ascii=False)}. "
                    f"Message: {a['message']}. Return JSON {{\"message\": ..., \"english\": ...}}")
                a["first_draft"] = a["message"]
                if isinstance(fix, list):
                    fix = fix[0] if fix else {}
                a["message"] = fix.get("message", a["message"])
                a["english"] = fix.get("english", a.get("english"))
                probs2 = check_draft(a["message"], f, biz, known_refs)
                a["guard"] = {"first_pass": probs, "second_pass": probs2}
                if probs2:
                    a["send"] = False
                    a["needs_owner_edit"] = True
            else:
                a["guard"] = {"first_pass": [], "second_pass": []}
    return plan
