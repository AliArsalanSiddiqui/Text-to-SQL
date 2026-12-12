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


def test_shuffled_rounded_averages_match():
    gold = [("AC", 4.0494), ("SP", 4.1557), ("RJ", 3.9612), ("MG", 4.2301), ("BA", 3.9)]
    gen = [(s, round(v, 2)) for s, v in reversed(gold)]
    assert eq(gen, gold)
    assert eq([(round(v, 2),) for _, v in reversed(gold)], [(v,) for _, v in gold])


def test_avg_plus_count_columns_shuffled():
    gold = [("AC", 4.0494, 12), ("SP", 4.1557, 7), ("RJ", 3.9612, 9), ("MG", 4.2301, 3)]
    assert eq([(s, round(v, 2), n) for s, v, n in reversed(gold)], gold)


def test_wrong_values_still_rejected():
    gold = [("AC", 4.0494), ("SP", 4.1557), ("RJ", 3.9612)]
    assert not eq([("AC", 4.0494), ("SP", 3.1557), ("RJ", 3.9612)], gold)
