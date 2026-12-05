"""Tagada web app: the owner's morning screen."""
from __future__ import annotations

import datetime as dt
import json
import pathlib

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from tagada import agent

ROOT = pathlib.Path(__file__).resolve().parent
app = FastAPI(title="Tagada")


@app.get("/")
def index():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/api/state")
def state():
    if not agent.STATE.exists():
        agent.run()
    out = json.loads(agent.STATE.read_text(encoding="utf-8"))
    bench = ROOT / "data" / "bench.json"
    if bench.exists():
        out["bench"] = json.loads(bench.read_text(encoding="utf-8"))
    return JSONResponse(out)


@app.post("/api/run")
def rerun():
    return JSONResponse(json.loads(json.dumps(agent.run(), default=str)))


class Reply(BaseModel):
    buyer: str
    text: str


@app.post("/api/reply")
def reply(r: Reply):
    """A buyer answers on WhatsApp: read it, update the books, re-plan."""
    biz_today = json.loads((ROOT / "data" / "business.json").read_text(encoding="utf-8"))["as_of"]
    msg = {"date": biz_today, "time": dt.datetime.now().strftime("%H:%M"), "from": "buyer", "text": r.text}
    out = agent.run({r.buyer: [msg]})
    b = next(x for x in out["buyers"] if x["id"] == r.buyer)
    return JSONResponse(json.loads(json.dumps({"buyer": b, "usage": out["usage"]}, default=str)))


class Answer(BaseModel):
    id: str
    answer: str


@app.post("/api/answer")
def answer(a: Answer):
    """The owner answers one of the agent's questions; the day is re-planned with it."""
    f = ROOT / "data" / "answers.json"
    answers = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    answers[a.id] = a.answer
    f.write_text(json.dumps(answers, indent=1), encoding="utf-8")
    return JSONResponse(json.loads(json.dumps(agent.run(), default=str)))
