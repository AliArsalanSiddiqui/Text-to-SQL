"""Loading the question set, executing gold SQL and scoring pipeline results."""
from __future__ import annotations

import json
import os
import re

from src.db import run_query
from src.validator import tables_used

from .compare import results_equivalent

HERE = os.path.dirname(os.path.abspath(__file__))


def load_questions(path: str | None = None) -> list[dict]:
    with open(path or os.path.join(HERE, "questions.json"), encoding="utf-8") as f:
        qs = json.load(f)
    for q in qs:
        q["n_tables"] = len(tables_used(q["gold_sql"])) if q["gold_sql"] else 0
        q["n_words"] = len(re.findall(r"\w+", q["question"]))
    return qs


def run_gold(engine, q: dict, row_limit: int, timeout_ms: int) -> list[list[tuple]]:
    """Execute the gold SQL (and accepted alternatives). Returns a list of result row-lists."""
    out = []
    for sql in ([q["gold_sql"]] if q["gold_sql"] else []) + list(q.get("alt_sql", [])):
        qr = run_query(engine, sql.rstrip().rstrip(";"), row_limit, timeout_ms)
        out.append(qr.rows)
    return out


def score(q: dict, res, gold_results: list[list[tuple]], allow_extra_columns: bool = True) -> bool:
    """True if the pipeline behaved correctly for this question (see docs/evaluation_protocol.md)."""
    if q["expected"] == "abstain":
        return res.status == "unanswerable"
    if q["expected"] == "ambiguous" and res.status == "unanswerable":
        return True                          # asking for clarification is an acceptable answer
    if res.status != "ok" or res.truncated:
        return False
    return any(results_equivalent(res.rows, g, ordered=q["ordered"], allow_extra_columns=allow_extra_columns)
               for g in gold_results)
