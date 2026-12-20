"""Build the online guided demo: one static page with the recorded run baked in.

    python web/build_static.py      -> docs/index.html (served online, no server needed)

Bakes the base day, every combination of the owner's 3 answers (8 states) and the Sharma reply
(with either answer on the Sharma UPI line), so every button on the page shows a real result.
Uses only the committed caches (data/.sie_cache, data/.llm_cache). Where a cache has no entry:
- LLM: web/offline_plans.json (see its _note), keyed by the prompt hash;
- SIE tone check on a new draft: web/offline_tone.json, scored with the same GLiClass model
  (knowledgator/gliclass-multilang-mini) run locally; regenerated if the gliclass package is installed.
"""
import hashlib
import itertools
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tagada import agent, ledger, llm, planner, sie  # noqa: E402

REPLY = "Bhai 1,27,000 ka RTGS 10 tarikh ko pakka kar denge, thoda sa delay ho gaya."
OFF_PLANS = json.loads((ROOT / "web" / "offline_plans.json").read_text(encoding="utf-8"))["plans"]
TONE_F = ROOT / "web" / "offline_tone.json"
TONE = json.loads(TONE_F.read_text(encoding="utf-8")) if TONE_F.exists() else {"_note": "", "scores": {}}
_pipe = None


def _gliclass(text, labels):
    global _pipe
    if _pipe is None:
        from gliclass import GLiClassModel, ZeroShotClassificationPipeline
        from transformers import AutoTokenizer
        m = sie.CLASSIFY_MODEL
        _pipe = ZeroShotClassificationPipeline(GLiClassModel.from_pretrained(m),
                                               AutoTokenizer.from_pretrained(m, add_prefix_space=True),
                                               classification_type="multi-label", device="cpu")
    return [{"label": r["label"], "score": float(r["score"])} for r in _pipe(text, labels, threshold=0.0)[0]]


_ask = llm.ask_json


def ask_json(prompt, temperature=0.2):
    try:
        return _ask(prompt, temperature)
    except RuntimeError:
        key = hashlib.sha256(prompt.encode()).hexdigest()[:16]
        if key in OFF_PLANS:
            return json.loads(json.dumps(OFF_PLANS[key]))
        raise


llm.ask_json = ask_json
planner.llm.ask_json = ask_json
_timed = sie._timed


def timed(kind, fn, model, item, *rest, **kw):
    text = item["text"] if isinstance(item, dict) else getattr(item, "text", str(item))
    key = hashlib.sha256(json.dumps([kind, model, [text] + [getattr(x, "text", x) for r in rest for x in (r if isinstance(r, list) else [r])], kw],
                                    ensure_ascii=False, default=str).encode()).hexdigest()[:24]
    if kind == "classify" and not (sie._CACHE_DIR / f"{key}.json").exists():
        tk = hashlib.sha256(text.encode()).hexdigest()[:16]
        if tk not in TONE["scores"]:
            TONE["scores"][tk] = _gliclass(text, kw["labels"])
        return {"classifications": TONE["scores"][tk]}
    return _timed(kind, fn, model, item, *rest, **kw)


sie._timed = timed

ANS = ledger.DATA / "answers.json"
had = ANS.read_text(encoding="utf-8") if ANS.exists() else None
try:
    state = json.loads((ledger.DATA / "state.json").read_text(encoding="utf-8"))
    bench = ledger.DATA / "bench.json"
    if bench.exists():
        state["bench"] = json.loads(bench.read_text(encoding="utf-8"))
    as_of = json.loads((ledger.DATA / "business.json").read_text(encoding="utf-8"))["as_of"]
    qs = state["questions"]
    combos, replies = {}, {}
    for combo in itertools.product(*[q["options"] for q in qs]):
        ANS.write_text(json.dumps(dict(zip([q["id"] for q in qs], combo))), encoding="utf-8")
        out = agent.run(save=False)
        combos["|".join(combo)] = {"buyers": out["buyers"], "totals": out["totals"], "questions": out["questions"]}
        defaults = all(c == q["answer"] for c, q in zip(combo, qs) if q["id"] != "match:bank3")
        if defaults:
            b3 = combo[[q["id"] for q in qs].index("match:bank3")]
            o = agent.run({"sharma": [{"date": as_of, "time": "11:05", "from": "buyer", "text": REPLY}]}, save=False)
            replies[b3] = next(b for b in o["buyers"] if b["id"] == "sharma")
        print("|".join(combo), out["totals"]["receivable"],
              {b["id"]: [a.get("action") for a in b["plan"].get("actions", [])] for b in out["buyers"] if b["id"] in ("sharma", "deshmukh", "rao")})
    # Base view: the same code and caches with no owner answers yet, so only the answered buyer changes on a click.
    ANS.unlink(missing_ok=True)
    fresh = agent.run(save=False)
    for k in ("buyers", "totals", "questions", "invoices", "bank", "trace"):
        state[k] = fresh[k]
finally:
    if had is None:
        ANS.unlink(missing_ok=True)
    else:
        ANS.write_text(had, encoding="utf-8")

TONE["_note"] = ("Tone-guardrail scores for drafts that have no recorded SIE result, from the same GLiClass model "
                 "(knowledgator/gliclass-multilang-mini) run locally with the gliclass package; keyed by text hash.")
TONE_F.write_text(json.dumps(TONE, ensure_ascii=False, indent=1), encoding="utf-8")
blob = json.dumps({"state": state, "combos": combos, "replies": replies}, ensure_ascii=False, default=str).replace("</", "<\\/")
html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
html = html.replace("<script>\nconst S =", f"<script>window.TAGADA_STATIC = {blob};</script>\n<script>\nconst S =", 1)
assert "TAGADA_STATIC = {" in html
(ROOT / "docs" / "index.html").write_text(html, encoding="utf-8")
(ROOT / "docs" / ".nojekyll").write_text("", encoding="utf-8")
print("wrote docs/index.html", len(html) // 1024, "KB; combos", len(combos), "replies", sorted(replies))
