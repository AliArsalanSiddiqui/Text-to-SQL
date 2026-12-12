"""Scoring rules (needs sqlalchemy only because evaluation.scoring imports src.db)."""
try:
    import pytest
    pytest.importorskip("sqlalchemy")
except ImportError:
    pytest = None

from types import SimpleNamespace

from evaluation.scoring import score


def _res(rows, status="ok", truncated=False):
    return SimpleNamespace(status=status, rows=rows, truncated=truncated)


ANSWER = dict(expected="answer", ordered=False)


def test_extra_columns_allowed_by_default_but_not_in_strict_mode():
    gold = [[("SP", 10), ("RJ", 5)]]
    res = _res([("SP", 10, 0.5), ("RJ", 5, 0.2)])
    assert score(ANSWER, res, gold)
    assert not score(ANSWER, res, gold, allow_extra_columns=False)


def test_missing_gold_column_is_wrong():
    assert not score(ANSWER, _res([("SP",), ("RJ",)]), [[("SP", 10), ("RJ", 5)]])


def test_alternative_interpretation_accepted():
    q = dict(expected="answer", ordered=False)
    alt1, alt2 = [[(100.0,)], [(80.0,)]]
    assert score(q, _res([(80.0,)]), [alt1, alt2])
    assert not score(q, _res([(50.0,)]), [alt1, alt2])


def test_abstain_and_ambiguous():
    assert score(dict(expected="abstain", ordered=False), _res([], "unanswerable"), [])
    assert not score(dict(expected="abstain", ordered=False), _res([(1,)]), [])
    assert score(dict(expected="ambiguous", ordered=False), _res([], "unanswerable"), [[(1,)]])


def test_error_or_truncated_is_wrong():
    assert not score(ANSWER, _res([], "error"), [[(1,)]])
    assert not score(ANSWER, _res([(1,)], truncated=True), [[(1,)]])
