"""FastAPI backend.   Local:  uvicorn backend.main:app --reload --port 8000"""
import time
from collections import defaultdict, deque

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src import config
from src.service import EXAMPLES, answer, get_pipeline

app = FastAPI(title="Roman-Urdu Text-to-SQL Assistant (Olist)", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS,
                   allow_methods=["GET", "POST"], allow_headers=["*"])

# --- tiny in-memory sliding-window rate limiter (protects the free LLM quota) ---
_hits: dict[str, deque] = defaultdict(deque)


def _rate_limit(request: Request):
    fwd = request.headers.get("x-forwarded-for", "")
    ip = fwd.split(",")[0].strip() or (request.client.host if request.client else "unknown")
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= config.APP_RATE_LIMIT_PER_MIN:
        raise HTTPException(429, f"Bohat zyada requests. Har minute mein {config.APP_RATE_LIMIT_PER_MIN} sawal ki ijazat hai.")
    q.append(now)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=config.MAX_QUESTION_CHARS)
    explain: bool = True
    lang: str = Field(default="ur", pattern="^(ur|en)$")   # ur = Roman Urdu, en = English


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/examples")
def examples(lang: str = "ur"):
    return {"examples": EXAMPLES.get(lang, EXAMPLES["ur"])}


@app.get("/warmup")
def warmup():
    """Open the DB connection + read the schema once (useful after free-tier idle spin-down)."""
    get_pipeline().builder.introspect()
    return {"status": "ready"}


@app.post("/ask")
def ask(req: AskRequest, request: Request):
    _rate_limit(request)
    return answer(req.question, explain=req.explain, lang=req.lang)
