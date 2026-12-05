"""Fill benchmark numbers into the deck and print deck + one-pager to PDF."""
import json
import pathlib
import shutil

from playwright.sync_api import sync_playwright

D = pathlib.Path(__file__).resolve().parent
ROOT = D.parent
img = D / "img"
for a, b in [("queue.png", "shot_queue.png"), ("buyer_patil.png", "shot_patil.png")]:
    if (img / a).exists():
        shutil.copy(img / a, D / "deck" / b)
bench = json.loads((ROOT / "data" / "bench.json").read_text(encoding="utf-8"))["summary"]
html = (D / "deck" / "deck.html").read_text(encoding="utf-8")
for who, tag in (("tagada", "T"), ("wrapper", "W")):
    s = bench[who]
    for k, v in {"OK": "buyers_handled_right", "MISS": "missed_required_steps", "HARM": "harmful_actions",
                 "BAL": "wrong_balances", "NUM": "numbers_not_in_books"}.items():
        html = html.replace(f"BENCH_{tag}_{k}", str(s[v]))
VARIANTS = {
    "Tagada_deck.pdf": {"KICKER": "Infer-a-thon with Superlinked · Track 1: Agentic Businesses in India",
                        "TEAM_LINE": "Team Kaarya: P S Raghotham Rao, Senior AI Engineer, Bengaluru",
                        "ASK_LINE": "Built on the open-source Superlinked Inference Engine. Code: github.com/psraghothamrao8/tagada"},
    "Tagada_deck_AIMM.pdf": {"KICKER": "AIMM 2026 · AI for Manufacturing and Mankind · MVP Stage",
                             "TEAM_LINE": "P S Raghotham Rao, founder (Senior AI Engineer, Bengaluru) · Pavithra R, co-founder (operations and customer research)",
                             "ASK_LINE": "Asking MAGIC for: virtual incubation, introductions to pilot units, and mentoring on go-to-market."},
}
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()
    for name, subs in VARIANTS.items():
        h = html
        for k, v in subs.items():
            h = h.replace(k, v)
        f = D / "deck" / ("_" + name.replace(".pdf", ".html"))
        f.write_text(h, encoding="utf-8")
        pg.goto(f.as_uri(), wait_until="networkidle")
        pg.pdf(path=str(D / name), width="1280px", height="720px", print_background=True)
    pg.goto((D / "deck" / "onepager.html").as_uri(), wait_until="networkidle")
    pg.pdf(path=str(D / "Tagada_onepager.pdf"), format="A4", print_background=True)
    b.close()
print("ok")
