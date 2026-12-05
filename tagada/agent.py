"""The daily run: read everything, rebuild the books, plan each buyer."""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import time

from . import ledger, llm, planner, sie

STATE = ledger.DATA / "state.json"


def prefetch(biz: dict, extra_texts: list[str], only: str | None = None) -> None:
    """On a small CPU box the three SIE models do not all fit in memory at once.
    Run every call for one model before moving to the next, so each model loads
    once per day instead of thrashing; the real pass then reads from cache."""
    docs = [f.read_text(encoding="utf-8") for f in sorted((ledger.DATA / "docs").glob("*.txt"))]
    msgs = []
    for b in biz["buyers"]:
        f = ledger.DATA / "chats" / f"{b['id']}.txt"
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                m = ledger.LINE_RE.match(line)
                if m and m.group(3).strip() != biz["owner"]:
                    msgs.append(m.group(4))
    msgs += extra_texts
    if only in (None, "extract"):
        for d in docs:
            sie.extract(d, ledger.DOC_LABELS)
            if d.lstrip().upper().startswith("DEBIT NOTE"):
                sie.extract(d, ledger.DN_LABELS)
        for t in msgs:
            sie.extract(t, ledger.CHAT_LABELS, threshold=0.3)
    if only in (None, "classify"):
        for t in msgs:
            ledger.classify_intent(t)


def run(extra_messages: dict | None = None, save: bool = True) -> dict:
    t0 = time.perf_counter()
    trace: list = []
    biz = ledger.load_business()
    prefetch(biz, [m["text"] for ms in (extra_messages or {}).values() for m in ms])
    invoices, pos, emails, debit_notes = ledger.read_docs(biz, trace)
    chats = ledger.read_chats(biz, trace)
    for bid, msgs in (extra_messages or {}).items():
        for m in msgs:
            intent, iscore = ledger.classify_intent(m["text"])
            m.update(ours=False, intent=intent, intent_score=iscore,
                     spans=sie.extract(m["text"], ledger.CHAT_LABELS, threshold=0.3))
            chats.setdefault(bid, []).append(m)
            trace.append({"step": "new_message", "buyer": bid, "intent": m["intent"]})
    questions: list = []
    bank = ledger.read_bank(invoices, biz, trace, questions)
    ledger.build_ledger(biz, invoices, bank, debit_notes, trace)
    commitments = planner.normalise_commitments(biz, chats)
    known = {i["no"][-4:] for i in invoices}
    buyers = []
    for b in biz["buyers"]:
        f = planner.buyer_facts(biz, b, invoices, pos, emails, chats, commitments, bank, questions)
        plan = planner.plan_buyer(biz, f, known)
        buyers.append({"id": b["id"], "phone": b["phone"], "facts": f, "plan": plan,
                       "chat": chats.get(b["id"], [])})
        trace.append({"step": "plan", "buyer": b["name"], "allowed": plan.get("allowed"),
                      "chosen": [a.get("action") for a in plan.get("actions", [])]})
    open_inv = [i for i in invoices if i["status"] != "paid"]
    out = {
        "business": {k: biz[k] for k in ("name", "place", "owner", "as_of")},
        "totals": {
            "receivable": round(sum(i["balance"] for i in open_inv)),
            "overdue": round(sum(i["balance"] for i in open_inv if i["status"] == "overdue")),
            "over_45_days": round(sum(i["balance"] for i in open_inv if i["msmed_days_late"] > 0)),
            "msmed_interest": round(sum(i["msmed_interest"] for i in open_inv)),
            "invoices_open": len(open_inv),
        },
        "invoices": invoices,
        "bank": bank,
        "buyers": buyers,
        "questions": questions,
        "trace": trace,
        "usage": {"sie": sie.stats(), "llm": dict(llm.CALLS), "llm_model": llm.MODEL,
                  "seconds": round(time.perf_counter() - t0, 1)},
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
    }
    if save and not extra_messages:
        STATE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return out


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "prefetch":
        prefetch(ledger.load_business(), [], sys.argv[2])
        print(sie.stats())
        raise SystemExit
    o = run()
    print(json.dumps(o["totals"], indent=1))
    print(json.dumps(o["usage"], indent=1))
    for b in o["buyers"]:
        print(b["facts"]["buyer"]["name"], "->", [a.get("action") for a in b["plan"].get("actions", [])])
