"""Build the online guided demo: one static page with the recorded run baked in.

    python web/build_static.py      -> docs/index.html (served by GitHub Pages)

Needs only the committed caches (data/.sie_cache, data/.llm_cache): no SIE server, no API key.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tagada import agent  # noqa: E402

REPLY = "Bhai 1,27,000 ka RTGS 10 tarikh ko pakka kar denge, thoda sa delay ho gaya."

state = json.loads((ROOT / "data" / "state.json").read_text(encoding="utf-8"))
bench = ROOT / "data" / "bench.json"
if bench.exists():
    state["bench"] = json.loads(bench.read_text(encoding="utf-8"))
as_of = json.loads((ROOT / "data" / "business.json").read_text(encoding="utf-8"))["as_of"]
out = agent.run({"sharma": [{"date": as_of, "time": "11:05", "from": "buyer", "text": REPLY}]}, save=False)
reply = {"buyer": next(b for b in out["buyers"] if b["id"] == "sharma")}

blob = json.dumps({"state": state, "reply": reply}, ensure_ascii=False, default=str).replace("</", "<\\/")
html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
html = html.replace("<script>\nconst S =", f"<script>window.TAGADA_STATIC = {blob};</script>\n<script>\nconst S =", 1)
assert "TAGADA_STATIC = {" in html
(ROOT / "docs" / "index.html").write_text(html, encoding="utf-8")
(ROOT / "docs" / ".nojekyll").write_text("", encoding="utf-8")
print("wrote docs/index.html", len(html) // 1024, "KB; reply plan:",
      [a.get("action") for a in reply["buyer"]["plan"]["actions"]])
