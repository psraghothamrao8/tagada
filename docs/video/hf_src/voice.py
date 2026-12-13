"""Generate the narration line by line, then join it with almost no gap. Writes ../hf/narration.mp3 and timing.json."""
import asyncio, json, pathlib, subprocess
import edge_tts

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent / "hf"
VOICE, RATE, GAP = "en-IN-NeerjaExpressiveNeural", "+8%", 0.05

LINES = [
 # 0 hook
 "Meet Anil. He runs a small factory in Maharashtra, making precision parts.",
 "His buyers are big companies. They take the parts, but they pay late.",
 "Every morning, Anil scrolls WhatsApp, checks the bank, and tries to remember who promised what. Spoiler: he forgets.",
 # 3 problem
 "He is not alone. Indian small businesses are owed seven to eight lakh crore rupees.",
 "All of it, chased by hand.",
 # 5 idea
 "This is Tagada. A smart assistant that collects payments for small factories.",
 "Every morning, it gives Anil a short list. Who to message. Who to wait for. Who to call.",
 # 7 versus
 "How is it different? A normal billing app only knows the due date, and sends everyone the same reminder.",
 "Patil promised on WhatsApp to pay today. The normal app still nags him. Very rude. Tagada waits.",
 "Patil says some parts were faulty. Tagada checks Anil's quality records, and asks only for what is not in dispute.",
 "Lakshmi's cheque bounced. Tagada tells Anil: call her yourself.",
 "Singh wants a new order, but already owes too much. Tagada says: hold the dispatch.",
 # 12 product
 "Here is the real product. Anil's morning list.",
 "For Patil, a polite message in Marathi. For Lakshmi, a call script. Anil just taps send.",
 "When a buyer replies, Tagada reads it. Sharma writes in Hinglish: he will pay on the tenth.",
 "It picks out the amount and the date, saves the promise, and changes the plan. Wait until the tenth. No nagging.",
 # 16 how
 "So how does it work? Four steps.",
 "One. Three small AI models read every chat, bill, and bank line, in five Indian languages.",
 "Two. Fixed rules decide what is allowed. Never remind on a promised day. Never chase a dispute. The MSME law runs in code.",
 "Three. A large AI, Jem-in-eye Flash, only writes the message. Just nine calls in all.",
 "Four. Before Anil sees it, every number is checked against the books, every invoice must exist, and the tone must be polite. A bad draft is rewritten.",
 # 21 superlinked
 "The reading runs on Superlinked's inference engine, S I E.",
 "GLiNER extracts amounts and dates. GLiClass understands intent and tone. A Jina reranker matches payments to bills.",
 "All three run on a normal laptop. CPU only. No expensive G P U.",
 # 24 proof
 "Does it really work better? Same job, same model, same paper, given to a plain Chat G P T style bot.",
 "Tagada got all eight buyers right. The bot got five. It nagged on a promised day, got balances wrong, and made up numbers. Awkward.",
 # 26 why
 "So why should Tagada win?",
 "Billing apps know invoices. Chatbots know chat. Tagada needs both: it reads messy WhatsApp, and does exact maths and law.",
 "That is hard to copy. It takes small models, fixed rules and checks, working together. And it runs on a laptop, for any small factory.",
 # 29 close
 "Normal apps remind on dates. Tagada understands, then acts. And Anil finally finishes his chai. Thank you.",
]

def dur(p):
    return float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(p)],capture_output=True,text=True,check=True).stdout)

async def make(i, text, tmp):
    words = []
    c = edge_tts.Communicate(text, VOICE, rate=RATE, boundary="WordBoundary")
    with open(tmp / f"{i:02d}.mp3", "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary": words.append((ch["offset"] / 1e7, ch["text"]))
    return words

async def main():
    tmp = HERE / "_v"; tmp.mkdir(exist_ok=True)
    allw = [await make(i, t, tmp) for i, t in enumerate(LINES)]
    t, lines, inputs, chains = 0.0, [], [], []
    for i, text in enumerate(LINES):
        d = dur(tmp / f"{i:02d}.mp3")
        w = allw[i]
        if not w:  # fallback: spread words by character count
            ws = text.split(); tot = sum(len(x) for x in ws); acc = 0; w = []
            for x in ws: w.append((acc / tot * d, x)); acc += len(x)
        lines.append({"i": i, "text": text, "start": round(t, 3), "dur": round(d, 3), "words": [(round(a + t, 3), b) for a, b in w]})
        inputs += ["-i", str(tmp / f"{i:02d}.mp3")]
        chains.append(f"[{i}:a]adelay={int(t*1000)}:all=1[a{i}]")
        t += d + GAP
    mix = ";".join(chains) + ";" + "".join(f"[a{i}]" for i in range(len(LINES))) + f"amix=inputs={len(LINES)}:normalize=0,loudnorm=I=-16:TP=-1.5[o]"
    subprocess.run(["ffmpeg","-y","-loglevel","error",*inputs,"-filter_complex",mix,"-map","[o]","-c:a","libmp3lame","-q:a","3",str(OUT/"assets"/"narration.mp3")],check=True)
    (HERE / "timing.json").write_text(json.dumps({"total": round(t, 2), "lines": lines}, ensure_ascii=False, indent=1), encoding="utf8")
    for f in tmp.iterdir(): f.unlink()
    tmp.rmdir()
    print("total", round(t, 1), "s; word timings:", sum(1 for l in lines if len(l['words']) > 1 and l['words'][1][0] > l['words'][0][0]), "/", len(lines))

asyncio.run(main())
