"""Application service layer shared by the FastAPI backend and the Streamlit app."""
from __future__ import annotations

import datetime as dt
import re
import threading
from decimal import Decimal

from . import config
from .db import get_engine
from .llm import LLMClient
from .pipeline import BEST_CONFIG, Text2SQLPipeline

EXAMPLE_QUESTIONS = [
    "Sab se zyada orders kis customer state se aaye?",
    "Revenue ke hisab se top 5 product categories English naam mein batao.",
    "Delivered orders ka average review score kitna hai?",
    "Har payment type ka total payment value kitna hai?",
    "2017 ke har mahine (1 se 12) mein kitne orders place hue?",
    "Kitne orders late deliver hue?",
    "Sab se zyada revenue wale 10 sellers batao.",
    "Kal ka mausam kaisa hoga?",
]

MESSAGES = {
    "unanswerable": "Yeh sawal is database se jawab nahi ho sakta ya bohat mubham (vague) hai. ",
    "blocked": "Yeh query mehfooz (safe) nahi thi, isliye chalayi nahi gayi. Sirf SELECT queries ki ijazat hai.",
    "error": "Query chalane mein masla aaya. Sawal ko thora aur wazeh likh kar dobara koshish karein.",
    "llm_error": "AI service abhi available nahi hai (limit ya network ka masla). Thori dair baad dobara koshish karein.",
}

_lock = threading.Lock()
_pipeline: Text2SQLPipeline | None = None


def get_pipeline() -> Text2SQLPipeline:
    global _pipeline
    with _lock:
        if _pipeline is None:
            _pipeline = Text2SQLPipeline(get_engine(config.DATABASE_URL_RO), LLMClient(),
                                         row_limit=config.APP_ROW_LIMIT, timeout_ms=config.QUERY_TIMEOUT_MS)
        return _pipeline


def jsonable(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat(sep=" ") if isinstance(v, dt.datetime) else v.isoformat()
    if isinstance(v, (bytes, bytearray, memoryview)):
        return "<binary>"
    return v


_YM = re.compile(r"^\d{4}(-\d{2})?")


def chart_hint(columns: list[str], rows: list[list]):
    """Suggest a simple chart for 2+ column results: first column = label, second = numeric."""
    if len(columns) < 2 or not (2 <= len(rows) <= 50):
        return None
    ys = [r[1] for r in rows]
    if not all(isinstance(y, (int, float)) and not isinstance(y, bool) for y in ys if y is not None):
        return None
    x0 = rows[0][0]
    is_time = isinstance(x0, str) and bool(_YM.match(x0)) and len(x0) <= 10
    return {"type": "line" if is_time else "bar", "x": columns[0], "y": columns[1]}


def answer(question: str, explain: bool = True) -> dict:
    question = (question or "").strip()
    if len(question) < 3:
        return {"status": "invalid", "message": "Sawal bohat chota hai. Meherbani karke poora sawal likhein."}
    if len(question) > config.MAX_QUESTION_CHARS:
        return {"status": "invalid", "message": f"Sawal {config.MAX_QUESTION_CHARS} characters se chota hona chahiye."}

    res = get_pipeline().ask(question, BEST_CONFIG, explain=explain)
    rows = [[jsonable(v) for v in r] for r in res.rows]
    message = ""
    if res.status != "ok":
        message = MESSAGES.get(res.status, "")
        if res.status == "unanswerable" and res.message:
            message += res.message
    return {
        "status": res.status,
        "message": message,
        "detail": res.message if res.status in ("error", "blocked") else "",
        "sql": res.sql,
        "columns": res.columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": res.truncated,
        "explanation": res.explanation,
        "chart": chart_hint(res.columns, rows) if res.status == "ok" else None,
        "retries": res.retries,
        "tokens": res.total_tokens,
        "latency_s": round(res.latency_s, 2),
        "config": res.config,
    }
