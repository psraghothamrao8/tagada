"""Thin wrapper over the Superlinked Inference Engine (SIE).

Every small-model call in Tagada goes through here, so the app can show
how much work the small models do and how little is left for the LLM.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import time
from collections import Counter

from sie_sdk import SIEClient
from sie_sdk.types import Item

SIE_URL = os.environ.get("SIE_URL", "http://localhost:8080")

# Small, CPU-friendly, multilingual models served by SIE.
EXTRACT_MODEL = os.environ.get("TAGADA_EXTRACT", "urchade/gliner_multi-v2.1")
SCORE_MODEL = os.environ.get("TAGADA_SCORE", "jinaai/jina-reranker-v2-base-multilingual")
CLASSIFY_MODEL = os.environ.get("TAGADA_CLASSIFY", "knowledgator/gliclass-multilang-mini")
ENCODE_MODEL = os.environ.get(
    "TAGADA_ENCODE", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)

STATS: Counter = Counter()
TIMING: Counter = Counter()

_client: SIEClient | None = None


def client() -> SIEClient:
    global _client
    if _client is None:
        _client = SIEClient(SIE_URL, timeout_s=600)
    return _client


_CACHE_DIR = pathlib.Path(__file__).resolve().parent.parent / "data" / ".sie_cache"


def _timed(kind: str, fn, model, item, *rest, **kw):
    """Call SIE, memoised on disk so a re-run of the day only pays for new text."""
    texts = [i["text"] if isinstance(i, dict) else getattr(i, "text", str(i))
             for i in ([item] + [x for r in rest for x in (r if isinstance(r, list) else [r])])]
    key = hashlib.sha256(json.dumps([kind, model, texts, kw], ensure_ascii=False, default=str).encode()).hexdigest()[:24]
    f = _CACHE_DIR / f"{key}.json"
    if f.exists():
        STATS[kind + "_cached"] += 1
        return json.loads(f.read_text(encoding="utf-8"))
    t = time.perf_counter()
    out = fn(model, item, *rest, **kw)
    STATS[kind] += 1
    TIMING[kind] += time.perf_counter() - t
    _CACHE_DIR.mkdir(exist_ok=True)
    f.write_text(json.dumps(_plain(out), ensure_ascii=False, default=_np), encoding="utf-8")
    return json.loads(f.read_text(encoding="utf-8"))


def _np(o):
    if hasattr(o, "tolist"):
        return o.tolist()
    return str(o)


def _plain(o):
    if isinstance(o, dict):
        return {k: _plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_plain(v) for v in o]
    return o


def extract(text: str, labels: list[str], threshold: float = 0.35) -> list[dict]:
    """Named spans from text (any Indian language) via GLiNER on SIE."""
    res = _timed("extract", client().extract, EXTRACT_MODEL, Item(text=text), labels=labels,
                 options={"threshold": threshold})
    ents = res["entities"] if isinstance(res, dict) else res[0]["entities"]
    out = []
    for e in ents:
        score = float(e.get("score", 1.0))
        if score >= threshold:
            out.append({"label": e["label"], "text": e["text"], "score": round(score, 3)})
    return out


def rank(query: str, candidates: list[str]) -> list[tuple[int, float]]:
    """Rerank candidates for a query with a multilingual cross-encoder on SIE.
    Returns (candidate index, score) best first."""
    if not candidates:
        return []
    items = [Item(text=c) for c in candidates]
    res = _timed("score", client().score, SCORE_MODEL, Item(text=query), items)
    ranked = []
    for entry in res["scores"]:
        idx = int(str(entry["item_id"]).rsplit("-", 1)[-1])
        ranked.append((idx, float(entry["score"])))
    ranked.sort(key=lambda x: -x[1])
    return ranked


def classify(text: str, labels: list[str]) -> list[tuple[str, float]]:
    """Zero-shot multilingual classification (GLiClass on SIE). Best label first."""
    res = _timed("classify", client().extract, CLASSIFY_MODEL, Item(text=text), labels=labels)
    r = res if isinstance(res, dict) else res[0]
    cls = r.get("classifications") or r.get("entities") or r.get("data") or []
    out = [(c["label"], float(c.get("score", 0))) for c in cls]
    out.sort(key=lambda x: -x[1])
    return out


def encode(texts: list[str]):
    res = _timed("encode", client().encode, ENCODE_MODEL, [Item(text=t) for t in texts])
    return [r["dense"] for r in res]


def stats() -> dict:
    return {
        "calls": dict(STATS),
        "seconds": {k: round(v, 1) for k, v in TIMING.items()},
        "models": {"extract": EXTRACT_MODEL, "classify": CLASSIFY_MODEL, "score": SCORE_MODEL},
    }
