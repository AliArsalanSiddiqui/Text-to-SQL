from src.service import chart_hint, jsonable
import datetime as dt
from decimal import Decimal


def test_chart_hint():
    assert chart_hint(["state", "n"], [["SP", 3], ["RJ", 2]]) == {"type": "bar", "x": "state", "y": "n"}
    assert chart_hint(["ym", "n"], [["2017-01", 3], ["2017-02", 2]])["type"] == "line"
    assert chart_hint(["a", "b"], [["x", "y"], ["z", "w"]]) is None
    assert chart_hint(["a"], [[1], [2]]) is None


def test_jsonable():
    assert jsonable(Decimal("1.5")) == 1.5
    assert jsonable(dt.datetime(2017, 1, 2, 3, 4)) == "2017-01-02 03:04:00"
