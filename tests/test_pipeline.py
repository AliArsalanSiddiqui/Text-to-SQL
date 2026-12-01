"""Pipeline logic with a scripted MockLLM and a SQLite stand-in for PostgreSQL."""
import sys

try:
    import pytest
    sa = pytest.importorskip("sqlalchemy")
except ImportError:  # plain-python runner
    pytest = None

from src import pipeline as P
from src.db import QueryResult
from src.llm import MockLLM
from tests.synth_db import build

DB = build()


def _fake_run_query(engine, sql, row_limit, timeout_ms):
    from sqlalchemy.exc import SQLAlchemyError
    try:
        cur = DB.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchmany(row_limit + 1)
    except Exception as e:
        raise SQLAlchemyError(f"no such column: {e}")
    return QueryResult(cols, [tuple(r) for r in rows[:row_limit]], len(rows) > row_limit, 0.001)


def _pipe(outputs):
    P.run_query = _fake_run_query
    p = P.Text2SQLPipeline(engine=None, llm=MockLLM(outputs), row_limit=100, timeout_ms=1000)
    p.builder.build = lambda opts: "SCHEMA"
    return p


def test_success():
    r = _pipe(["SELECT COUNT(*) AS n FROM orders"]).ask("Kitne orders hain?", P.CONFIG_BY_NAME["C4_few_shot"])
    assert r.status == "ok" and r.rows[0][0] == 300 and r.attempts == 1 and r.total_tokens == 120


def test_unanswerable():
    r = _pipe(["UNANSWERABLE: Phone number nahi hai"]).ask("Phone?", P.BEST_CONFIG)
    assert r.status == "unanswerable" and "Phone" in r.message and r.rows == []


def test_blocked_not_executed():
    r = _pipe(["DROP TABLE orders"]).ask("x", P.BEST_CONFIG)
    assert r.status == "blocked"
    assert DB.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 300


def test_retry_fixes_error():
    p = _pipe(["SELECT bad_col FROM orders", "SELECT COUNT(*) AS n FROM orders"])
    r = p.ask("Kitne orders?", P.CONFIG_BY_NAME["C5_retry"])
    assert r.status == "ok" and r.retries == 1 and r.attempts == 2 and len(r.errors) == 1
    assert "bad_col" in p.llm.calls[1][1]            # error fed back to the model


def test_no_retry_without_config():
    r = _pipe(["SELECT bad_col FROM orders"]).ask("x", P.CONFIG_BY_NAME["C4_few_shot"])
    assert r.status == "error" and r.retries == 0


def test_retries_capped_at_two():
    p = _pipe(["SELECT bad_col FROM orders"])
    r = p.ask("x", P.CONFIG_BY_NAME["C5_retry"])
    assert r.status == "error" and r.attempts == 3 and r.retries == 2


def test_row_limit_truncation():
    r = _pipe(["SELECT * FROM order_items"]).ask("x", P.BEST_CONFIG)
    p = _pipe(["SELECT * FROM order_items"]); p.row_limit = 10
    r = p.ask("x", P.BEST_CONFIG)
    assert r.truncated and len(r.rows) == 10


def test_config_ladder_is_cumulative():
    names = [c.name for c in P.CONFIGS]
    assert names[0].startswith("C0") and len(names) == 6
    assert P.CONFIGS[-1].max_retries == 2 and P.CONFIGS[-1].few_shot and P.CONFIGS[-1].descriptions
