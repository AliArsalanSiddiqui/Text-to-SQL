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

EXAMPLES = {
    "ur": [
        "Sab se zyada orders kis customer state se aaye?",
        "Revenue ke hisab se top 5 product categories English naam mein batao.",
        "Delivered orders ka average review score kitna hai?",
        "Har payment type ka total payment value kitna hai?",
        "2017 ke har month (1 se 12) mein kitne orders place hue?",
        "Kitne orders late deliver hue?",
        "Sab se zyada revenue wale 10 sellers batao.",
        "Kal ka mausam kaisa hoga?",
    ],
    "en": [
        "Which customer state placed the most orders?",
        "Show the top 5 product categories by revenue.",
        "What is the average review score of delivered orders?",
        "What is the total payment value for each payment type?",
        "How many orders were placed in each month of 2017?",
        "How many orders were delivered late?",
        "Show the 10 sellers with the highest revenue.",
        "What will the weather be like tomorrow?",
    ],
}
EXAMPLE_QUESTIONS = EXAMPLES["ur"]  # backwards compatible

MESSAGES = {
    "ur": {
        "unanswerable": "Yeh sawal is database se answer nahi ho sakta, ya bohat vague hai. ",
        "blocked": "Yeh query safe nahi thi, is liye run nahi ki gayi. Sirf SELECT queries allowed hain.",
        "error": "Query run karne mein masla aaya. Sawal ko thora aur clear likh kar dobara try karein.",
        "llm_error": "AI service abhi available nahi hai (limit ya network ka masla). Thori dair baad dobara try karein.",
        "too_short": "Sawal bohat chota hai. Please poora sawal likhein.",
        "too_long": "Sawal {n} characters se chota hona chahiye.",
    },
    "en": {
        "unanswerable": "This question can't be answered from this database, or it is too vague. Try rephrasing it.",
        "blocked": "That query was not safe, so it was not run. Only SELECT queries are allowed.",
        "error": "The query failed to run. Try rewording the question to be more specific.",
        "llm_error": "The AI service is unavailable right now (rate limit or network). Please try again shortly.",
        "too_short": "The question is too short. Please write a full question.",
        "too_long": "The question must be shorter than {n} characters.",
    },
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


def answer(question: str, explain: bool = True, lang: str = "ur") -> dict:
    lang = lang if lang in MESSAGES else "ur"
    msgs = MESSAGES[lang]
    question = (question or "").strip()
    if len(question) < 3:
        return {"status": "invalid", "message": msgs["too_short"]}
    if len(question) > config.MAX_QUESTION_CHARS:
        return {"status": "invalid", "message": msgs["too_long"].format(n=config.MAX_QUESTION_CHARS)}

    res = get_pipeline().ask(question, BEST_CONFIG, explain=explain, lang=lang)
    rows = [[jsonable(v) for v in r] for r in res.rows]
    message = ""
    if res.status != "ok":
        message = msgs.get(res.status, "")
        # the model's own refusal reason is written in Roman Urdu -> only show it in Roman Urdu mode
        if res.status == "unanswerable" and res.message and lang == "ur":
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
        "lang": lang,
    }
