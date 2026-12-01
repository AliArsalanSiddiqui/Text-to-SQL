"""Sanity check: every gold query parses, runs and (mostly) returns rows on synthetic data."""
import json
import os

import pytest

from evaluation.questions_source import Q
from tests.synth_db import build, pg_to_sqlite


@pytest.fixture(scope="module")
def db():
    return build()


def _sqls(q):
    return ([q["gold_sql"]] if q["gold_sql"] else []) + q["alt_sql"]


@pytest.mark.parametrize("q", [q for q in Q if q["expected"] != "abstain"], ids=lambda q: q["id"])
def test_gold_runs(db, q):
    for sql in _sqls(q):
        cur = db.execute(pg_to_sqlite(sql))
        rows = cur.fetchall()
        assert cur.description is not None
        assert isinstance(rows, list)


def test_abstain_have_no_sql():
    for q in Q:
        if q["expected"] == "abstain":
            assert q["gold_sql"] == ""


def test_questions_json_in_sync():
    path = os.path.join(os.path.dirname(__file__), "..", "evaluation", "questions.json")
    with open(path, encoding="utf-8") as f:
        assert json.load(f) == json.loads(json.dumps(Q))
    assert len(Q) >= 50
