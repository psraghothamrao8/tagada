"""Assemble the HyperFrames project from scenes/*.html (+ timing.json word times).
Cue syntax inside scene files:  {{9}} line start | {{9:nags}} word time | {{9:Tagada#2}} 2nd match | {{9:nags+0.3}} offset
  {{DUR}} scene length | {{EXIT}} start of exit move.  Times are local to the scene.   [[BASE]] [[JS]] [[ANIL:p]]  expand shared blocks."""
import json, pathlib, re
HERE = pathlib.Path(__file__).resolve().parent; HF = HERE.parent / "hf"
T = json.loads((HERE / "timing.json").read_text(encoding="utf8")); L = T["lines"]; TOTAL = round(T["total"] + 1.2, 2)
LEAD = 0.35
SCENES = [  # id, first line, last line, ground colour
    ("hook", 0, 2, "#15110f"), ("problem", 3, 4, "#fbf6ec"), ("idea", 5, 6, "#8f1d21"), ("vs", 7, 11, "#fbf6ec"),
    ("product", 12, 15, "#f6eedf"), ("how", 16, 20, "#fbf6ec"), ("sie", 21, 23, "#15110f"), ("proof", 24, 25, "#fbf6ec"),
    ("why", 26, 28, "#8f1d21"), ("close", 29, 29, "#fbf6ec")]
starts = [L[a]["start"] for _, a, _, _ in SCENES]
host = []
for i, (sid, a, b, col) in enumerate(SCENES):
    s = 0.0 if i == 0 else starts[i] - LEAD
    e = TOTAL if i == len(SCENES) - 1 else starts[i + 1]
    host.append((sid, round(s, 3), round(e - s, 3), col))

norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
def cue(m, hs, dur):
    ln, word, nth, off = int(m.group(1)), m.group(2), int(m.group(3) or 1), float(m.group(4) or 0)
    t = L[ln]["start"]
    if word:
        hits = [x for x in L[ln]["words"] if norm(word) in norm(x[1])]
        assert len(hits) >= nth, f"cue not found: line {ln} '{word}' #{nth}"
        t = hits[nth - 1][0]
    return f"{t - hs + off:.3f}"
CUE = re.compile(r"\{\{(\d+)(?::([^}#+]*?))?(?:#(\d+))?(?:([+-][\d.]+))?\}\}")

def anil(p):
    return f'''<svg id="{p}-anil" class="abs" viewBox="0 0 240 270" width="360" height="405" overflow="visible">
<g id="{p}-steam" opacity="0"><circle cx="58" cy="96" r="11" fill="#fff" opacity=".85"/><circle cx="44" cy="80" r="8" fill="#fff" opacity=".7"/><circle cx="182" cy="96" r="11" fill="#fff" opacity=".85"/><circle cx="196" cy="80" r="8" fill="#fff" opacity=".7"/></g>
<path d="M28 270 C28 196 78 172 120 172 C162 172 212 196 212 270Z" fill="#2f5d8a"/><polygon points="102,172 120,198 138,172" fill="#fff"/><polygon points="114,196 126,196 131,236 120,246 109,236" fill="#8f1d21"/>
<rect x="104" y="148" width="32" height="28" fill="#c98f63"/><circle cx="76" cy="114" r="10" fill="#d9a173"/><circle cx="164" cy="114" r="10" fill="#d9a173"/>
<ellipse cx="120" cy="108" rx="44" ry="52" fill="#e0a878"/>
<path d="M75 100 C70 54 96 42 120 42 C146 42 170 56 165 100 C157 80 141 72 120 72 C99 72 83 80 75 100Z" fill="#1b1512"/>
<circle cx="102" cy="112" r="15" fill="#fff" opacity=".92" stroke="#1b1512" stroke-width="4"/><circle cx="138" cy="112" r="15" fill="#fff" opacity=".92" stroke="#1b1512" stroke-width="4"/><line x1="117" y1="112" x2="123" y2="112" stroke="#1b1512" stroke-width="4"/>
<g id="{p}-eyes"><circle id="{p}-pl" cx="102" cy="114" r="5" fill="#1b1512"/><circle id="{p}-pr" cx="138" cy="114" r="5" fill="#1b1512"/></g>
<path id="{p}-bl" d="M86 88 Q102 80 118 88" stroke="#1b1512" stroke-width="6" fill="none" stroke-linecap="round"/><path id="{p}-br" d="M122 88 Q138 80 154 88" stroke="#1b1512" stroke-width="6" fill="none" stroke-linecap="round"/>
<path d="M98 140 Q120 128 142 140 Q120 150 98 140Z" fill="#1b1512"/>
<path id="{p}-m-n" d="M108 156 Q120 158 132 156" stroke="#5a2a1f" stroke-width="4" fill="none" stroke-linecap="round"/>
<ellipse id="{p}-m-o" cx="120" cy="160" rx="9" ry="11" fill="#5a1f1f" opacity="0"/>
<path id="{p}-m-s" d="M104 154 Q120 174 136 154Z" fill="#7a2a2a" stroke="#5a2a1f" stroke-width="3" stroke-linejoin="round" opacity="0"/>
<path id="{p}-sw1" d="M176 72 Q184 88 176 94 Q168 88 176 72Z" fill="#7ec8f2" opacity="0"/><path id="{p}-sw2" d="M62 70 Q70 86 62 92 Q54 86 62 70Z" fill="#7ec8f2" opacity="0"/>
</svg>'''

def bot(p):
    return f'''<svg id="{p}-bot" class="abs" viewBox="0 0 120 130" width="120" height="130" overflow="visible">
<line x1="60" y1="8" x2="60" y2="26" stroke="#6f655c" stroke-width="5"/><circle cx="60" cy="8" r="7" fill="#e23b3b"/>
<rect x="14" y="40" width="10" height="26" rx="4" fill="#7d838a"/><rect x="96" y="40" width="10" height="26" rx="4" fill="#7d838a"/>
<rect x="22" y="26" width="76" height="70" rx="16" fill="#a9afb5" stroke="#6f655c" stroke-width="4"/>
<rect x="36" y="44" width="18" height="18" fill="#fff"/><rect x="66" y="44" width="18" height="18" fill="#fff"/>
<circle id="{p}-el" cx="45" cy="53" r="4" fill="#1b1512"/><circle id="{p}-er" cx="75" cy="53" r="4" fill="#1b1512"/>
<rect x="38" y="76" width="44" height="10" rx="3" fill="#4a4f55"/><line x1="49" y1="76" x2="49" y2="86" stroke="#a9afb5" stroke-width="2"/><line x1="60" y1="76" x2="60" y2="86" stroke="#a9afb5" stroke-width="2"/><line x1="71" y1="76" x2="71" y2="86" stroke="#a9afb5" stroke-width="2"/>
<rect x="34" y="100" width="52" height="24" rx="6" fill="#7d838a"/>
</svg>'''

def face(p, skin="#f2c9a0"):
    return f'''<svg id="{p}" class="abs" viewBox="0 0 100 100" width="130" height="130" overflow="visible">
<circle cx="50" cy="50" r="42" fill="{skin}" stroke="#c99a6b" stroke-width="3"/>
<circle cx="36" cy="44" r="5" fill="#1b1512"/><circle cx="64" cy="44" r="5" fill="#1b1512"/>
<path id="{p}-h" d="M32 62 Q50 80 68 62" stroke="#1b1512" stroke-width="5" fill="none" stroke-linecap="round"/>
<path id="{p}-g" d="M32 72 Q50 56 68 72" stroke="#1b1512" stroke-width="5" fill="none" stroke-linecap="round" opacity="0"/>
<g id="{p}-b" opacity="0"><line x1="26" y1="30" x2="44" y2="37" stroke="#1b1512" stroke-width="5" stroke-linecap="round"/><line x1="74" y1="30" x2="56" y2="37" stroke="#1b1512" stroke-width="5" stroke-linecap="round"/></g>
</svg>'''

BASE = """<style>
@font-face{font-family:'Fraunces';src:url('assets/fonts/fraunces.woff2') format('woff2');font-weight:100 900}
@font-face{font-family:'Noto Sans Devanagari';src:url('assets/fonts/devanagari.woff2') format('woff2');font-weight:100 900}
#root{position:absolute;inset:0;overflow:hidden;font-family:Inter,sans-serif;color:#1b1512;--ink:#1b1512;--paper:#fbf6ec;--cloth:#8f1d21;--gold:#d4a24c;--mute:#6f655c;--wa:#dff3d4;--wab:#bfe0b0}
#root *{box-sizing:border-box;margin:0}
#root .abs{position:absolute}
#root .serif{font-family:Fraunces,Inter,serif;font-weight:700;letter-spacing:-.02em}
#root .dev{font-family:'Noto Sans Devanagari',sans-serif;font-weight:600}
#root .mono{font-family:'JetBrains Mono',monospace}
#root .bub{position:absolute;padding:20px 28px;border-radius:26px;font-size:32px;line-height:1.25;background:var(--wa);border:2px solid var(--wab);box-shadow:0 10px 24px rgba(0,0,0,.18)}
#root .bub small{display:block;font:700 15px Inter;letter-spacing:2px;text-transform:uppercase;color:#4d7a3c;margin-bottom:6px}
#root .pill{position:absolute;padding:10px 22px;border-radius:40px;font:700 22px Inter;letter-spacing:2px;text-transform:uppercase}
#root .card{position:absolute;background:#fff;border-radius:22px;box-shadow:0 18px 40px rgba(60,40,20,.16);border:1px solid #e6dccb}
</style>"""
JS = """const tl=gsap.timeline({paused:true});
const IN=(s,t,o={})=>tl.fromTo(s,{autoAlpha:0,y:o.y??36,x:o.x??0,scale:o.s??1,filter:'blur(10px)'},{autoAlpha:1,y:0,x:0,scale:1,filter:'blur(0px)',duration:o.d??.7,ease:o.e??'expo.out'},t);
const OUT=(s,t,o={})=>tl.to(s,{autoAlpha:0,y:o.y??-24,x:o.x??0,filter:'blur(8px)',duration:o.d??.3,ease:'power3.in'},t);
const POP=(s,t,o={})=>tl.fromTo(s,{autoAlpha:0,scale:o.from??.3,rotation:o.r0??0},{autoAlpha:1,scale:1,rotation:o.r??0,duration:o.d??.6,ease:o.e??'back.out(1.8)'},t);
const SHAKE=(s,t,a=10,n=8,d=.045)=>{for(let i=0;i<n;i++)tl.to(s,{x:(i%2?a:-a)*(1-i/n),duration:d,ease:'none'},t+i*d);tl.to(s,{x:0,duration:d},t+n*d)};
const EXIT=(s,t)=>tl.to(s,{autoAlpha:0,scale:1.035,filter:'blur(14px)',duration:.35,ease:'power3.in'},t);
const MOOD=(p,m,t)=>{const o={n:0,o:0,s:0};o[m]=1;['n','o','s'].forEach(k=>tl.set('#'+p+'-m-'+k,{opacity:o[k]},t));};
const MARK=()=>{window.__timelines=window.__timelines||{};};"""

def render_scene(sid, hs, dur):
    src = (HERE / "scenes" / f"{sid}.html").read_text(encoding="utf8")
    src = src.replace("[[BASE]]", BASE).replace("[[JS]]", JS)
    src = re.sub(r"\[\[ANIL:(\w+)\]\]", lambda m: anil(m.group(1)), src)
    src = re.sub(r"\[\[BOT:(\w+)\]\]", lambda m: bot(m.group(1)), src)
    src = re.sub(r"\[\[FACE:(\w+)(?::(#\w+))?\]\]", lambda m: face(m.group(1), m.group(2) or "#f2c9a0"), src)
    src = src.replace("{{DUR}}", f"{dur:.3f}").replace("{{EXIT}}", f"{dur - 0.4:.3f}")
    src = CUE.sub(lambda m: cue(m, hs, dur), src)
    (HF / "compositions" / f"{sid}.html").write_text(src, encoding="utf8")

hosts = ""
for i, (sid, hs, dur, col) in enumerate(host):
    render_scene(sid, hs, dur)
    hosts += f'''    <div id="{sid}" data-composition-id="{sid}" data-composition-src="compositions/{sid}.html" data-start="{hs}" data-duration="{dur}" data-track-index="1" data-track-kind="graphics" data-width="1920" data-height="1080" style="z-index:{10 + i}"></div>\n'''
bgtw = "".join(f'  tl.to("#bg",{{backgroundColor:"{col}",duration:.7,ease:"power2.inOut"}},{hs + 0.05:.3f});\n' for _, hs, _, col in host[1:])
index = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" /><meta name="viewport" content="width=1920, height=1080" />
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>
*{{margin:0;padding:0;box-sizing:border-box}} html,body{{width:1920px;height:1080px;overflow:hidden;background:#15110f}}
#bg{{position:absolute;inset:0;background:#15110f}}
.ring{{position:absolute;border-radius:50%;border:2px solid rgba(212,162,76,.22)}}
</style></head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{TOTAL}" data-width="1920" data-height="1080">
  <div id="bg" data-layout-ignore></div>
  <div class="ring" id="ring1" style="left:1100px;top:-300px;width:900px;height:900px" data-layout-ignore></div>
  <div class="ring" id="ring2" style="left:-300px;top:600px;width:700px;height:700px" data-layout-ignore></div>
{hosts}  <audio id="vo" data-start="0" data-duration="{TOTAL}" data-track-index="5" data-volume="1" src="assets/narration.mp3"></audio>
</div>
<script>
window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{ paused: true }});
{bgtw}  tl.to("#ring1",{{rotation:60,duration:{TOTAL},ease:"none"}},0).to("#ring2",{{rotation:-45,duration:{TOTAL},ease:"none"}},0);
window.__timelines["main"] = tl;
</script>
</body></html>'''
(HF / "index.html").write_text(index, encoding="utf8")
print("built", len(host), "scenes,", TOTAL, "s"); [print(f"  {s:8} {h:7.2f} +{d:.2f}") for s, h, d, _ in host]
