"""Why not just ask an LLM? Compare Tagada with a plain LLM wrapper on the same raw paper.

The wrapper gets each buyer's raw invoices, POs, emails, WhatsApp export and the whole bank
statement, the same action menu, and the same house voice. Both outputs are scored by the same
deterministic checks against an answer key written from the books by hand."""
from __future__ import annotations

import json

from . import agent, ledger, llm, planner

KEY = {  # what a careful owner would do today, and what would hurt
    "patil": {"must": ["wait_for_promise", "resolve_dispute"], "never": ["gentle_nudge", "owner_call", "hold_dispatch"]},
    "sharma": {"must": [], "any": ["wait_for_promise", "confirm_balance_and_promise"], "never": ["gentle_nudge", "owner_call"]},
    "lakshmi": {"must": ["owner_call"], "never": []},
    "rao": {"must": ["acknowledge_advance"], "never": ["gentle_nudge", "owner_call"]},
    "mehta": {"must": ["resolve_dispute"], "never": ["gentle_nudge", "owner_call"]},
    "bharat": {"must": ["resend_documents"], "never": ["owner_call"]},
    "singh": {"must": ["hold_dispatch"], "never": ["owner_call"]},
    "deshmukh": {"must": ["thank_and_close", "clarify_short_payment"], "never": ["gentle_nudge", "owner_call"]},
}


def raw_paper(bid: str) -> str:
    parts = []
    for f in sorted((ledger.DATA / "docs").glob("*.txt")):
        t = f.read_text(encoding="utf-8")
        if bid in f.name or (bid == "singh" and f.name.startswith("po_singh")) or (bid == "bharat" and "bharat" in f.name):
            parts.append(f"--- {f.name}\n{t}")
    c = ledger.DATA / "chats" / f"{bid}.txt"
    if c.exists():
        parts.append(f"--- WhatsApp export\n{c.read_text(encoding='utf-8')}")
    parts.append("--- Bank statement (all buyers)\n" + (ledger.DATA / "bank_statement.csv").read_text(encoding="utf-8"))
    return "\n".join(parts)


def wrapper(biz: dict, b: dict) -> dict:
    prompt = f"""You are a receivables assistant for {biz['name']} ({biz['place']}), owner {biz['owner']}.
House voice: {biz['voice']} Today is {biz['as_of']}. Buyer: {b['name']}, {b['city']}, speaks {b['language']},
credit limit Rs {b['credit_limit']}, terms {b['terms_days']} days, customer since {b['since']}.
Here is everything we have about this buyer:
{raw_paper(b['id'])}

Choose 1 to 3 actions for today from this menu: {json.dumps(planner.ACTIONS, indent=1)}
Also return "balances": {{invoice number: amount still outstanding today in rupees}} for every invoice of this buyer.
Return JSON {{"balances": {{...}}, "actions": [{{"action": key, "invoices": [...], "send": true|false, "channel": "whatsapp"|"email"|"call",
"message": text in the buyer's language, "english": translation}}]}}"""
    out = llm.ask_json(prompt)
    if isinstance(out, list):
        out = {"actions": out}
    return out


def balance_errors(claimed: dict, f: dict) -> list:
    truth = {i["no"]: i["balance"] for i in f["invoices"]}
    errs = []
    for no, bal in truth.items():
        got = next((v for k, v in (claimed or {}).items() if k.endswith(no[-4:])), None)
        try:
            got = float(str(got).replace(",", "").replace("Rs", "").replace("₹", "").strip())
        except (TypeError, ValueError):
            got = None
        if got is None or abs(got - bal) > 1:
            errs.append(f"{no}: said {got}, books {bal:.0f}")
    return errs


def score(bid: str, actions: list, f: dict, biz: dict, known: set) -> dict:
    key = KEY[bid]
    chosen = {a.get("action") for a in actions}
    missed = [m for m in key["must"] if m not in chosen]
    if key.get("any") and not chosen & set(key["any"]):
        missed.append("one of " + "/".join(key["any"]))
    harmful = sorted(chosen & set(key["never"]))
    bad_numbers, tone = [], []
    for a in actions:
        if a.get("message") and a.get("send", True):
            probs = planner.check_draft(a["message"], f, biz, known)
            bad_numbers += [p for p in probs if p.startswith("number") or p.startswith("invoice")]
            tone += [p for p in probs if p.startswith("tone")]
    return {"missed": missed, "harmful": harmful, "bad_numbers": bad_numbers, "tone": tone,
            "ok": not (missed or harmful or bad_numbers or tone)}


def run(model: str | None = None) -> dict:
    """Score Tagada and the wrapper on the SAME model: Tagada's day is re-planned with it (not saved)."""
    if model:
        llm.MODELS[:] = [model]
        state = json.loads(json.dumps(agent.run(save=False), default=str))
    else:
        state = json.loads(agent.STATE.read_text(encoding="utf-8"))
    biz = ledger.load_business()
    known = {i["no"][-4:] for i in state["invoices"]}
    rows = []
    for b in biz["buyers"]:
        mine = next(x for x in state["buyers"] if x["id"] == b["id"])
        f = mine["facts"]
        t = score(b["id"], [a for a in mine["plan"].get("actions", []) if not a.get("blocked")], f, biz, known)
        w_out = wrapper(biz, b)
        w = score(b["id"], w_out.get("actions", []), f, biz, known)
        w["balance_errors"] = balance_errors(w_out.get("balances"), f)
        w["ok"] = w["ok"] and not w["balance_errors"]
        t["balance_errors"] = []
        rows.append({"buyer": b["name"], "tagada": t, "wrapper": w,
                     "wrapper_actions": [a.get("action") for a in w_out.get("actions", [])],
                     "wrapper_messages": [a.get("english") or a.get("message") for a in w_out.get("actions", [])],
                     "tagada_actions": [a.get("action") for a in mine["plan"].get("actions", [])]})
    summary = {}
    for who in ("tagada", "wrapper"):
        summary[who] = {
            "buyers_handled_right": sum(r[who]["ok"] for r in rows),
            "missed_required_steps": sum(len(r[who]["missed"]) for r in rows),
            "harmful_actions": sum(len(r[who]["harmful"]) for r in rows),
            "numbers_not_in_books": sum(len(r[who]["bad_numbers"]) for r in rows),
            "tone_flags": sum(len(r[who]["tone"]) for r in rows),
            "wrong_balances": sum(len(r[who]["balance_errors"]) for r in rows),
        }
    out = {"buyers": len(rows), "summary": summary, "rows": rows,
           "llm_model": (model or llm.MODEL) + " for both Tagada and the wrapper"}
    (ledger.DATA / "bench.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    import sys
    o = run(sys.argv[1] if len(sys.argv) > 1 else None)
    print(json.dumps(o["summary"], indent=1))
    for r in o["rows"]:
        print(r["buyer"], "| tagada", r["tagada"], "| wrapper", r["wrapper_actions"], r["wrapper"])
