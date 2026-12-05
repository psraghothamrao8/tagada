"""Frontier LLM (Gemini) for the two jobs small models cannot do well:
turning a promise phrase into a calendar date, and choosing + drafting
the next action. Responses are cached on disk so reruns are free."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import time

import httpx

MODELS = os.environ.get("TAGADA_LLM", "gemini-3.8-flash,gemini-3.7-flash,gemini-3-flash-preview,gemini-3.5-flash-lite").split(",")
MODEL = MODELS[0]
EXHAUSTED: set = set()
CACHE = pathlib.Path(__file__).resolve().parent.parent / "data" / ".llm_cache"
CALLS = {"live": 0, "cached": 0}


def ask_json(prompt: str, temperature: float = 0.2) -> dict | list:
    """Try each model in order; a model whose free daily quota is spent is skipped."""
    CACHE.mkdir(exist_ok=True)
    for m in MODELS:
        f = CACHE / (hashlib.sha256(f"{m}|{temperature}|{prompt}".encode()).hexdigest()[:24] + ".json")
        if f.exists():
            CALLS["cached"] += 1
            return json.loads(f.read_text(encoding="utf-8"))
    last = None
    for m in MODELS:
        if m in EXHAUSTED:
            continue
        try:
            return _call(m, prompt, temperature)
        except QuotaSpent as e:
            EXHAUSTED.add(m)
            last = e
    raise RuntimeError(f"All Gemini models out of quota: {last}")


def _parse(text: str):
    import re
    t = text.strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        t2 = re.sub(r",\s*([}\]])", r"\1", t)
        return json.loads(t2)


class QuotaSpent(Exception):
    pass


def _call(model: str, prompt: str, temperature: float):
    global MODEL
    f = CACHE / (hashlib.sha256(f"{model}|{temperature}|{prompt}".encode()).hexdigest()[:24] + ".json")
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
    }
    last = None
    for attempt in range(4):
        r = httpx.post(url, json=body, headers={"x-goog-api-key": api_key}, timeout=120)
        if r.status_code == 429 and "PerDay" in r.text:
            raise QuotaSpent(model)
        if r.status_code in (429, 500, 503):
            last = r.text[:300]
            time.sleep(8 * (attempt + 1))
            continue
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        try:
            data = _parse(text)
        except ValueError:
            last = "invalid JSON: " + text[:200]
            body["generationConfig"]["temperature"] = 0.0
            continue
        f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        CALLS["live"] += 1
        MODEL = model
        return data
    raise RuntimeError(f"Gemini failed after retries: {last}")
