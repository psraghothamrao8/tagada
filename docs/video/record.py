"""Record a captions-only walkthrough of the running app (no synthetic voice).
App must be running on http://localhost:8000 and the day already planned (cached).
    python docs/video/record.py           -> docs/video/tagada_demo.mp4
"""
import json
import pathlib
import shutil
import subprocess
import time
import urllib.request

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BASE = "http://localhost:8000"
W, H = 1920, 1080

CAPTION_JS = """
(t) => {
  let el = document.getElementById('__cap');
  if (!el) {
    el = document.createElement('div'); el.id='__cap';
    el.style.cssText='position:fixed;left:50%;bottom:34px;transform:translateX(-50%);max-width:1150px;'+
      'background:rgba(31,26,23,.92);color:#fff;font:600 22px/1.35 Inter,"Noto Sans Devanagari",sans-serif;'+
      'padding:16px 28px;border-radius:14px;z-index:99999;box-shadow:0 10px 40px rgba(0,0,0,.3);text-align:center';
    document.body.appendChild(el);
  }
  el.style.display = t ? 'block' : 'none'; el.textContent = t || '';
}"""

CARD_JS = """
([title, sub]) => {
  let el = document.getElementById('__card');
  if (!title) { if (el) el.remove(); return; }
  if (!el) { el = document.createElement('div'); el.id='__card'; document.body.appendChild(el); }
  el.style.cssText='position:fixed;inset:0;background:#8f1d21;color:#fff;z-index:100000;display:flex;flex-direction:column;'+
    'justify-content:center;padding:0 160px;font-family:Inter,sans-serif;border-bottom:10px solid #d4a24c';
  el.innerHTML = `<div style="font:700 96px Fraunces,serif;margin-bottom:24px">${title}</div>`+
                 `<div style="font:400 38px/1.45 Inter,sans-serif;max-width:1400px;opacity:.95">${sub}</div>`;
}"""


def main():
    vids = HERE / "_raw"
    shutil.rmtree(vids, ignore_errors=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": W, "height": H}, record_video_dir=str(vids),
                            record_video_size={"width": W, "height": H})
        pg = ctx.new_page()
        cap = lambda t: pg.evaluate(CAPTION_JS, t)
        card = lambda a, s="": pg.evaluate(CARD_JS, [a, s])
        hold = lambda s: pg.wait_for_timeout(int(s * 1000))

        pg.goto(BASE, wait_until="networkidle")
        pg.wait_for_selector(".act", timeout=120000)
        pg.evaluate("document.documentElement.style.zoom='1.35'")
        to = lambda sel: pg.evaluate(f"(document.querySelector({sel!r})||document.body).scrollIntoView({{behavior:'smooth', block:'start'}})")
        card("Tagada", "The polite, persistent receivables agent for Indian MSMEs.<br><br>"
             "Every small manufacturer chases payments by hand: WhatsApp in four languages, UPI narrations, "
             "promises remembered from memory. Tagada reads that paper and plans the follow-up.")
        hold(7)
        card("")
        cap("A components maker in Waluj MIDC: 8 buyers, ₹16 lakh receivable, books rebuilt this morning from invoices, chats and the bank statement.")
        hold(7)
        cap("The MSMED Act gives a micro supplier interest at 3x the RBI Bank Rate after 45 days. Tagada computes it from the delivery date, for the owner only.")
        hold(7)
        cap("When the evidence is weak, it asks instead of guessing: a weak UPI match, a lump-sum payment that came in ₹2,180 short.")
        hold(7)
        pg.evaluate("document.querySelectorAll('#panel .card')[1].scrollIntoView({behavior:'smooth', block:'start'})")
        cap("Lakshmi Tools: cheque bounced, promise broken, two messages unanswered. Tagada says: you should call, and writes a Tamil call script.")
        hold(8)
        cap("Legal options stay in a private note for the owner. Nothing threatening ever goes to a buyer.")
        hold(5)

        pg.evaluate("pick('patil')"); hold(1)
        cap("Patil Auto promised RTGS today, in Marathi. So no reminder today. But a debit note rejects 120 bushes for oversize OD.")
        hold(8)
        pg.evaluate("document.querySelector('#panel .act').scrollIntoView({behavior:'smooth', block:'start'})")
        cap("Tagada matched the lot to our own final-inspection log (24.98 to 25.01 mm, calibrated gauge) and checked the 15-day objection clock.")
        hold(8)
        cap("Its draft offers a joint check of the held parts and asks only for the undisputed ₹2,28,920. Every number is checked against the books.")
        hold(8)

        pg.evaluate("pick('mehta')"); hold(1)
        pg.evaluate("document.querySelector('#panel .act').scrollIntoView({behavior:'smooth', block:'center'})")
        cap("Mehta Traders claims 200 pieces short, in Gujarati, 47 days after delivery. Our dispatch log shows 40 sealed boxes of 50.")
        hold(8)
        pg.evaluate("pick('singh')"); hold(1)
        pg.evaluate("document.querySelector('#panel .act').scrollIntoView({behavior:'smooth', block:'center'})")
        cap("Singh Agro sent an urgent new PO, but it would take them over their credit limit. Tagada asks warmly for the old bill first and tells dispatch to hold.")
        hold(8)

        pg.evaluate("pick('sharma')"); hold(1)
        pg.evaluate("document.querySelector('.chat').scrollIntoView({behavior:'smooth', block:'start'})")
        cap("A buyer replies, in any language. Tagada reads it with small models, updates the promise book and re-plans.")
        hold(3)
        pg.fill("#reply", REPLY)
        hold(2)
        pg.click("#rb")
        pg.wait_for_function("!document.getElementById('rb') || !document.getElementById('rb').disabled", timeout=600000)
        hold(1)
        pg.evaluate("document.querySelector('#panel .card').scrollIntoView({behavior:'smooth', block:'start'})")
        cap("New promise recorded. The plan changed on its own: wait until the new date, no nagging.")
        hold(8)

        pg.evaluate("pick('how')"); hold(1)
        cap("Small models on the Superlinked Inference Engine do the reading on a CPU: GLiNER extracts, GLiClass classifies intent and tone, a multilingual reranker matches bank lines.")
        hold(9)
        pg.evaluate("[...document.querySelectorAll('#panel .card')].find(c=>c.innerText.includes('Why not just ask')).scrollIntoView({behavior:'smooth', block:'start'})")
        cap("Same paper, same menu, given to a plain LLM wrapper. Tagada handled every buyer right; the wrapper nudged a buyer it shouldn't and got balances wrong.")
        hold(9)
        cap("")
        card("Tagada", "Rules before reasoning. Small models read, an LLM writes, guardrails check, the owner decides.<br><br>"
             "github.com/psraghothamrao8/tagada")
        hold(6)
        ctx.close()
        b.close()
    raw = next(vids.glob("*.webm"))
    out = HERE / "tagada_demo.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-f", "lavfi", "-i",
                    "anullsrc=r=48000:cl=stereo", "-shortest", "-c:v", "libx264", "-preset", "slow", "-crf", "30", "-tune", "stillimage",
                    "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(out)],
                   check=True)
    print("saved", out)


REPLY = "Bhai 1,27,000 ka RTGS 10 tarikh ko pakka kar denge, thoda sa delay ho gaya."

if __name__ == "__main__":
    main()
