"""Screenshots of the running app for the README, deck and AIMM product photos.
Run with the app up on http://localhost:8000:  python docs/shots.py"""
import pathlib
import sys

from playwright.sync_api import sync_playwright

OUT = pathlib.Path(__file__).resolve().parent / "img"
OUT.mkdir(exist_ok=True)
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
    pg.goto(BASE, wait_until="networkidle")
    pg.wait_for_selector(".act", timeout=60000)
    pg.wait_for_timeout(1500)
    pg.screenshot(path=str(OUT / "queue.png"))
    pg.screenshot(path=str(OUT / "queue_full.png"), full_page=True)
    for bid in ["patil", "mehta", "lakshmi", "singh", "deshmukh", "bharat"]:
        pg.evaluate(f"pick('{bid}')")
        pg.wait_for_timeout(600)
        pg.screenshot(path=str(OUT / f"buyer_{bid}.png"), full_page=True)
    pg.evaluate("pick('how')")
    pg.wait_for_timeout(600)
    pg.screenshot(path=str(OUT / "how.png"), full_page=True)
    b.close()
print("saved to", OUT)
