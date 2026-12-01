"""Database helpers: engine creation and *safe* read-only query execution."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


def normalize_url(url: str) -> str:
    """Accept postgres:// / postgresql:// URLs and force the psycopg (v3) driver."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def get_engine(url: str) -> Engine:
    if not url:
        raise RuntimeError("Database URL is empty. Set DATABASE_URL_RO / DATABASE_URL_ADMIN in .env")
    return create_engine(normalize_url(url), pool_pre_ping=True, pool_size=3, max_overflow=2)


@dataclass
class QueryResult:
    columns: list[str] = field(default_factory=list)
    rows: list[tuple[Any, ...]] = field(default_factory=list)
    truncated: bool = False
    elapsed_s: float = 0.0


def run_query(engine: Engine, sql: str, row_limit: int, timeout_ms: int) -> QueryResult:
    """Execute one query inside a READ ONLY transaction with a statement timeout.

    Defence in depth: (1) validator, (2) read-only DB role, (3) READ ONLY transaction,
    (4) statement_timeout, (5) client-side fetch limit.
    """
    t0 = time.perf_counter()
    with engine.connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text(f"SET LOCAL statement_timeout = {int(timeout_ms)}"))
        res = conn.execute(text(sql))
        cols = list(res.keys())
        fetched = res.fetchmany(row_limit + 1)
        conn.rollback()
    truncated = len(fetched) > row_limit
    rows = [tuple(r) for r in fetched[:row_limit]]
    return QueryResult(cols, rows, truncated, time.perf_counter() - t0)
