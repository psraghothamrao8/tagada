"""Build the receivables ledger from raw business paper: invoices, POs,
emails, WhatsApp exports and the bank statement. Small models on SIE do
the reading; plain code does the arithmetic."""
from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
import re

from . import sie

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"

DOC_TYPES = [
    "tax invoice issued by our company to a buyer, with invoice number and total",
    "purchase order sent by a buyer asking us to supply goods",
    "email from a buyer's accounts payable team about an invoice or payment",
    "debit note from a buyer rejecting goods or deducting money against our invoice",
]
DN_LABELS = ["debit note number", "invoice number", "lot number", "rejected quantity",
             "measured value", "specification", "debit amount", "date"]
DOC_LABELS = [
    "invoice number", "invoice date", "buyer company", "purchase order number",
    "invoice total amount", "payment terms", "PO value", "delivery date",
]
CHAT_LABELS = ["date", "money amount", "invoice number", "quantity", "payment method"]
INTENTS = {
    "promise": "The buyer promises to pay on a specific day or by a deadline.",
    "paid": "The buyer says the payment has already been sent or transferred.",
    "partial": "The buyer says they sent part of the money and the rest is pending.",
    "dispute": "The buyer complains that goods were short, damaged or wrong and wants a credit note.",
    "new_order": "The buyer has sent a new purchase order and wants urgent dispatch.",
    "advance": "The buyer sent an advance payment for a future order.",
    "delay": "The buyer apologises and says money is tight or asks for more time.",
    "other": "Greeting, thanks or small talk with no payment information.",
}

INV_RE = re.compile(r"KPC/\d{2}-\d{2}/\d{4}")
AMT_RE = re.compile(r"(?:Rs\.?|₹)\s*([\d,]+(?:\.\d+)?)")
DATE_RE = re.compile(r"(\d{2})-(\d{2})-(\d{4})")


def money(s: str) -> float | None:
    m = AMT_RE.search(s) or re.search(r"([\d,]{4,}(?:\.\d+)?)", s)
    return float(m.group(1).replace(",", "")) if m else None


def date(s: str) -> str | None:
    m = DATE_RE.search(s)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def load_business() -> dict:
    return json.loads((DATA / "business.json").read_text(encoding="utf-8"))


def match_buyer(text: str, buyers: list[dict]) -> tuple[dict, float]:
    cands = [f"{b['name']}, {b['city']}" for b in buyers]
    best, score = sie.rank(text, cands)[0]  # multilingual reranker
    return buyers[best], score


def read_qc() -> dict:
    """Our own dispatch and final-inspection log, one row per invoice lot."""
    f = DATA / "qc_dispatch_log.csv"
    if not f.exists():
        return {}
    with open(f, encoding="utf-8") as fh:
        return {r["invoice"]: r for r in csv.DictReader(fh)}


def read_docs(biz: dict, trace: list) -> tuple[list, list, list, list]:
    invoices, pos, emails, debit_notes = [], [], [], []
    for f in sorted((DATA / "docs").glob("*.txt")):
        text = f.read_text(encoding="utf-8")
        kind_idx, _ = sie.rank(text[:600], DOC_TYPES)[0]
        spans = sie.extract(text, DOC_LABELS)
        def get(lab):
            c = [s for s in spans if s["label"] == lab and not s["text"].lower().startswith(lab.split()[0])]
            return max(c, key=lambda s: s["score"])["text"] if c else None
        own = biz["name"].split()[0].lower()
        buyer_span = get("buyer company")
        if kind_idx == 1 or not buyer_span or own in buyer_span.lower():
            # a PO is written by the buyer: its letterhead is the first lines
            buyer_span = "\n".join(l for l in text.splitlines()[:3] if own not in l.lower())
        buyer, bscore = match_buyer(buyer_span, biz["buyers"])
        rec = {"file": f.name, "buyer": buyer["id"], "spans": spans}
        fallbacks = []
        if kind_idx == 0:
            no = next((s["text"] for s in spans if INV_RE.search(s["text"])), None)
            if not no:
                no = INV_RE.search(text).group(0); fallbacks.append("invoice number")
            total = money(get("invoice total amount") or "")
            if total is None:
                total = money(text.split("Invoice Total")[1]); fallbacks.append("total")
            d = date(get("invoice date") or "") or date(text.split("Invoice Date")[1])
            terms = get("payment terms") or ""
            m = re.search(r"(\d+)\s*days", text.split("Payment Terms")[1])
            days = int(m.group(1)) if m else buyer["terms_days"]
            rate = re.search(r"@\s*Rs\.?\s*([\d,]+)", text)
            rec.update(rate=float(rate.group(1).replace(",", "")) if rate else None)
            rec.update(type="invoice", no=INV_RE.search(no).group(0), date=d, total=total,
                       terms_days=days, terms_text=terms,
                       po=(re.search(r"PO Ref:\s*(\S+)", text) or re.search(r"(\S+)", get("purchase order number") or "-")).group(1),
                       pdc="cheque" in text.split("Payment Terms")[1].lower())
            invoices.append(rec)
        elif kind_idx == 3:
            dn = sie.extract(text, DN_LABELS)
            g = lambda lab: next((x["text"] for x in sorted(dn, key=lambda x: -x["score"]) if x["label"] == lab), "")
            qty = re.search(r"(\d+)\s*nos\s*rejected", text)
            meas = re.search(r"measured\s*([\d.]+)", text)
            spec = re.search(r"specification\s*([\d.]+)\s*\+/-\s*([\d.]+)", text)
            lot = re.search(r"\bL-\d{4}-[A-Z]\b", g("lot number") or text)
            dnno = re.search(r"Debit Note No:\s*(\S+)", text)
            rec.update(type="debit_note", no=dnno.group(1) if dnno else (g("debit note number") or None), date=date(text),
                       invoice=INV_RE.search(g("invoice number") or text).group(0),
                       lot=lot.group(0) if lot else None,
                       rejected_qty=int(qty.group(1)) if qty else None,
                       measured=float(meas.group(1)) if meas else None,
                       spec=(float(spec.group(1)), float(spec.group(2))) if spec else None,
                       value=money(text.split("=")[-1]) if "=" in text else money(g("debit amount")),
                       reason=next((l.split(":", 1)[1].strip() for l in text.splitlines() if l.startswith("Reason")), ""),
                       dn_spans=dn)
            rec["spans"] = spans + dn
            debit_notes.append(rec)
        elif kind_idx == 1:
            rec.update(type="po", no=get("purchase order number"),
                       value=money(text.split("PO Value")[1].split("=")[-1]) if "PO Value" in text else None,
                       needed_by=date(get("delivery date") or "") or date(text.split("Delivery")[1]))
            pos.append(rec)
        else:
            refs = INV_RE.findall(text)
            rec.update(type="email", refs=refs, date=date(text), text=text)
            emails.append(rec)
        rec["fallbacks"] = fallbacks
        trace.append({"step": "read", "file": f.name, "type": rec["type"], "buyer": buyer["name"],
                      "buyer_match": round(bscore, 2), "spans": len(spans), "regex_fallbacks": fallbacks})
    return invoices, pos, emails, debit_notes


def classify_intent(text: str) -> tuple[str, float]:
    """Multilingual zero-shot intent on SIE (GLiClass). Labels are the intent descriptions."""
    desc = {v: k for k, v in INTENTS.items()}
    best, score = sie.classify(text, list(INTENTS.values()))[0]
    return desc[best], round(score, 3)


LINE_RE = re.compile(r"^(\d{2}/\d{2}/\d{2}), (\d{2}:\d{2}) - ([^:]+): (.*)$")


def read_chats(biz: dict, trace: list) -> dict:
    owner = biz["owner"]
    chats = {}
    intent_keys = list(INTENTS)
    for b in biz["buyers"]:
        f = DATA / "chats" / f"{b['id']}.txt"
        msgs = []
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                m = LINE_RE.match(line)
                if not m:
                    continue
                d, t, who, text = m.groups()
                day, mon, yy = d.split("/")
                msg = {"date": f"20{yy}-{mon}-{day}", "time": t, "from": who.strip(),
                       "text": text, "ours": who.strip() == owner}
                if not msg["ours"]:
                    msg["intent"], msg["intent_score"] = classify_intent(text)
                    msg["spans"] = sie.extract(text, CHAT_LABELS, threshold=0.3)
                msgs.append(msg)
        chats[b["id"]] = msgs
        theirs = [m for m in msgs if not m["ours"]]
        trace.append({"step": "chat", "buyer": b["name"], "messages": len(msgs),
                      "intents": [m["intent"] for m in theirs]})
    return chats


def bank_buyer(narr: str, biz: dict) -> tuple[dict | None, float]:
    """Which buyer is this narration about? Rerank buyer names; accept only a clear winner."""
    names = [f"{b['name']} ({b['city']})" for b in biz["buyers"]]
    ranked = sie.rank(narr, names)
    (i, s1), (_, s2) = ranked[0], ranked[1]
    if s1 >= 0.1 and s1 >= 1.5 * s2:
        return biz["buyers"][i], s1
    return None, s1


def load_answers() -> dict:
    f = DATA / "answers.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def read_bank(invoices: list, biz: dict, trace: list, questions: list) -> list:
    """Turn bank lines into payment events. Low-confidence matches and short payments
    become questions for the owner instead of guesses."""
    answers = load_answers()
    events = []
    with open(DATA / "bank_statement.csv", encoding="utf-8") as fh:
        for n, row in enumerate(csv.DictReader(fh)):
            narr = row["narration"]
            credit = float(row["credit"] or 0)
            debit = float(row["debit"] or 0)
            ev = {"id": f"bank{n}", "date": row["date"], "narration": narr, "credit": credit, "debit": debit}
            buyer, score = bank_buyer(narr, biz)
            up = narr.upper()
            if buyer is not None and score < 0.3:
                qid = f"match:{ev['id']}"
                ans = answers.get(qid, "yes")
                questions.append({"id": qid, "kind": "match", "buyer": buyer["id"],
                                  "text": f"Is the {fmt(credit or debit)} entry \"{narr}\" on {row['date']} from {buyer['name']}? "
                                          f"The match is weak ({score:.2f}), so I assumed yes.",
                                  "options": ["yes", "no"], "answer": ans, "answered": qid in answers})
                if ans == "no":
                    buyer = None
            if buyer is None:
                ev.update(kind="bank_charge" if "CHARGES" in up else "unrelated")
            else:
                mine = sorted([i for i in invoices if i["buyer"] == buyer["id"]], key=lambda i: i["date"])
                refs = re.findall(r"(\d{4})\b", narr.replace("004512", ""))
                by_ref = [i for i in mine if any(i["no"].endswith(r) for r in refs)]
                by_amt = next((i for i in mine if abs(i["total"] - (credit or debit)) < 1), None)
                other_ref = re.search(r"\b([A-Z]{2,4}-\d{3,5})\b", narr)
                inv = (by_ref[0] if by_ref else None) or by_amt or (mine[0] if mine else None)
                if "RTN" in up or "RETURN" in up:
                    ev.update(kind="cheque_return", invoice=inv["no"] if inv else None)
                elif other_ref and not any(other_ref.group(1) == (i.get("po") or "") for i in mine):
                    ev.update(kind="advance", ref=other_ref.group(1))
                elif "CHQ DEP" in up:
                    ev.update(kind="cheque_deposit", invoice=inv["no"] if inv else None)
                elif credit and len(by_ref) > 1:
                    # one transfer for several invoices: settle oldest first
                    due = sum(i["total"] for i in by_ref)
                    left, alloc = credit, {}
                    for i in by_ref:
                        alloc[i["no"]] = min(left, i["total"]); left -= alloc[i["no"]]
                    ev.update(kind="lump_sum", allocation=alloc, short=round(due - credit, 2))
                    if due - credit > 1:
                        qid = f"short:{ev['id']}"
                        ans = answers.get(qid, "ask_buyer")
                        last = by_ref[-1]["no"]
                        questions.append({"id": qid, "kind": "short_pay", "buyer": buyer["id"],
                            "text": f"{buyer['name']} paid {fmt(credit)} for {', '.join(i['no'] for i in by_ref)} "
                                    f"({fmt(due)}). {fmt(due - credit)} is short with no reason given. "
                                    "Ask them, or write it off (rejection, rate difference, rounding)?",
                            "options": ["ask_buyer", "write_off"], "answer": ans, "answered": qid in answers})
                        ev["short_invoice"] = last
                        if ans == "write_off":
                            ev["write_off"] = round(due - credit, 2)
                elif credit and inv and abs(credit - inv["total"]) < 1:
                    ev.update(kind="full", invoice=inv["no"])
                elif credit and inv:
                    ev.update(kind="partial", invoice=inv["no"])
                else:
                    ev.update(kind="unrelated")
                ev["buyer"] = buyer["id"]
            ev["match_score"] = round(score, 2)
            events.append(ev)
            trace.append({"step": "bank", "narration": narr, "kind": ev["kind"], "buyer": ev.get("buyer"),
                          "invoice": ev.get("invoice") or ev.get("allocation"), "score": ev["match_score"]})
    return events


def fmt(x: float) -> str:
    s = f"{int(round(x))}"
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        s = head + "," + tail
    return "Rs " + s


def msmed_clock(i: dict, biz: dict, as_of: dt.date) -> None:
    """MSMED Act 2006 s.15/16: pay within the agreed period, never more than 45 days from
    acceptance (deemed acceptance = delivery day unless objected within 15 days); after that the
    buyer owes compound interest (monthly rests) at three times the RBI Bank Rate. Indicative only."""
    pod = (i.get("qc") or {}).get("pod_date")
    delivered = dt.date.fromisoformat(pod) if pod else dt.date.fromisoformat(i["date"]) + dt.timedelta(days=biz.get("transit_days", 2))
    days = min(i["terms_days"], 45)
    due = delivered + dt.timedelta(days=days)
    i["delivered"] = delivered.isoformat()
    i["msmed_due"] = due.isoformat()
    late = (as_of - due).days
    rate = 3 * biz.get("rbi_bank_rate", 5.75) / 100
    if late > 0 and i["balance"] > 1:
        months = late / 30.4
        i["msmed_interest"] = round(i["balance"] * ((1 + rate / 12) ** months - 1))
        i["msmed_days_late"] = late
    else:
        i["msmed_interest"] = 0
        i["msmed_days_late"] = max(late, 0)
    i["msmed_rate_pct"] = round(rate * 100, 2)


def build_ledger(biz: dict, invoices: list, bank: list, debit_notes: list | None = None,
                 trace: list | None = None) -> list:
    as_of = dt.date.fromisoformat(biz["as_of"])
    by_no = {i["no"]: i for i in invoices}
    qc = read_qc()
    for i in invoices:
        i.update(received=0.0, written_off=0.0, bounced=False, history=[], debit_notes=[], qc=qc.get(i["no"]))
        d = dt.date.fromisoformat(i["date"])
        i["due"] = (d + dt.timedelta(days=i["terms_days"])).isoformat()
    for ev in bank:
        if ev["kind"] == "lump_sum":
            for no, amt in ev["allocation"].items():
                by_no[no]["received"] += amt
                by_no[no]["history"].append(ev)
            if ev.get("write_off"):
                by_no[ev["short_invoice"]]["written_off"] += ev["write_off"]
            continue
        inv = by_no.get(ev.get("invoice"))
        if not inv:
            continue
        if ev["kind"] in ("full", "partial", "cheque_deposit"):
            inv["received"] += ev["credit"]
        elif ev["kind"] == "cheque_return":
            inv["received"] -= ev["debit"]
            inv["bounced"] = True
        inv["history"].append(ev)
    rows = list(qc.values())
    for d in debit_notes or []:
        inv = by_no.get(d["invoice"])
        if not inv:
            continue
        # which of our lots is this about? rerank our QC log rows against the buyer's note
        if rows:
            best, sc = sie.rank(d["reason"] + " " + (d.get("lot") or "") + " " + d["invoice"],
                                [f"{r['lot']} {r['item']} {r['invoice']} {r['final_inspection']}" for r in rows])[0]
            d["qc_row"] = rows[best]
            d["qc_match"] = round(sc, 2)
        inv["debit_notes"].append(d)
        if trace is not None:
            trace.append({"step": "debit_note", "file": d["file"], "invoice": d["invoice"], "lot": d.get("lot"),
                          "qc_lot_matched": d.get("qc_row", {}).get("lot"), "score": d.get("qc_match")})
    for i in invoices:
        i["balance"] = round(i["total"] - i["received"] - i["written_off"], 2)
        i["days_overdue"] = (as_of - dt.date.fromisoformat(i["due"])).days
        i["days_since_invoice"] = (as_of - dt.date.fromisoformat(i["date"])).days
        i["status"] = "paid" if i["balance"] <= 1 else ("overdue" if i["days_overdue"] > 0 else "open")
        msmed_clock(i, biz, as_of)
    return invoices
