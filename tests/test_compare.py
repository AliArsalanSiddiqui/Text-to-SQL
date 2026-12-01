import datetime as dt
from decimal import Decimal

from evaluation.compare import results_equivalent as eq


def test_identical():
    assert eq([(1, "a")], [(1, "a")])


def test_numeric_tolerance_and_types():
    assert eq([(Decimal("10.004"),)], [(10.0,)])
    assert eq([(2.3456,)], [(2.35,)])           # rounded vs unrounded
    assert not eq([(2.5,)], [(3.5,)])


def test_row_order_ignored_unless_ordered():
    a, b = [("x", 1), ("y", 2)], [("y", 2), ("x", 1)]
    assert eq(a, b)
    assert not eq(a, b, ordered=True)


def test_column_order_and_names_ignored():
    assert eq([(5, "x"), (6, "y")], [("x", 5), ("y", 6)])


def test_extra_columns_rejected_by_default():
    assert not eq([("x", 5, 1)], [("x", 5)])
    assert eq([("x", 5, 1)], [("x", 5)], allow_extra_columns=True)


def test_row_count_mismatch():
    assert not eq([(1,)], [(1,), (2,)])


def test_year_month_representations():
    assert eq([(dt.datetime(2017, 3, 1),)], [("2017-03",)])
    assert eq([(dt.date(2017, 3, 1),)], [("2017-03",)])


def test_nulls():
    assert eq([(None, 1)], [(None, 1)])
    assert not eq([(None, 1)], [(0, 1)])


def test_joint_row_integrity():
    # same column multisets but rows paired differently -> must NOT match
    assert not eq([(1, "a"), (2, "b")], [(1, "b"), (2, "a")])


def test_empty_results():
    assert eq([], [])
    assert not eq([], [(1,)])
