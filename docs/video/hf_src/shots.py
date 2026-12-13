"""Crisp 2x crops of the real app (replayed from cache) -> ../hf/assets/shots/*.png"""
import pathlib, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]; OUT = HERE.parent / "hf" / "assets" / "shots"; PORT = 8012; BASE = f"http://127.0.0.1:{PORT}"
state = ROOT / "data" / "state.json"; backup = state.read_bytes()
srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--port", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(60):
        try: urllib.request.urlopen(BASE, timeout=2); break
        except Exception: time.sleep(.5)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1500, "height": 1000}, device_scale_factor=2)
        pg.goto(BASE, wait_until="networkidle"); pg.wait_for_selector(".act", timeout=120000); pg.wait_for_timeout(1500)
        def shot(sel, name, nth=0):
            el = pg.locator(sel).nth(nth); el.scroll_into_view_if_needed(); el.screenshot(path=str(OUT / name)); print(name)
        shot("#tiles", "tiles.png")
        pg.evaluate("pick('patil')"); pg.wait_for_timeout(500)
        shot("#panel .act", "patil.png", 0)
        pg.evaluate("pick('lakshmi')"); pg.wait_for_timeout(500)
        shot("#panel .act", "lakshmi.png", 0)
        pg.evaluate("pick('singh')"); pg.wait_for_timeout(500)
        shot("#panel .act", "singh.png", 0)
        b.close()
finally:
    srv.terminate(); state.write_bytes(backup)
