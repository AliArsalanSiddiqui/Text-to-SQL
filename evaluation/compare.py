"""Result-set equivalence ("execution accuracy") with rules fixed IN ADVANCE.

Rules (documented in docs/evaluation_protocol.md):
 1. Column NAMES are ignored.
 2. Column ORDER is ignored: every gold column must be matched by a distinct generated column
    holding the same multiset of values.
 3. Every gold column must be present. Extra columns in the generated result are accepted when
    allow_extra_columns=True (the setting used for the final study, see scoring.score) and rejected
    when False (strict mode: `run_experiments --strict-columns`).
 4. Row ORDER is ignored unless the question is flagged `ordered` (unique sort key, e.g. a
    month series). Rank order of top-N lists is therefore NOT checked, but membership is.
 5. Numbers: Decimal/int/float are equal when |a-b| <= max(0.01, 0.1% of the larger value).
 6. Dates/timestamps are compared as ISO date strings; 'YYYY-MM' strings are read as the
    first day of that month so TO_CHAR / DATE_TRUNC representations are interchangeable.
 7. NULL equals NULL.
"""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal

_YM = re.compile(r"^\d{4}-\d{2}$")
_NUM_TYPES = (int, float, Decimal)


def _norm(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, _NUM_TYPES):
        return float(v)
    if isinstance(v, dt.datetime):
        return v.date().isoformat() if v.time() == dt.time(0) else v.replace(microsecond=0).isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    s = str(v).strip()
    if _YM.match(s):
        return s + "-01"
    return s


def _num_close(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.01, 1e-3 * max(abs(a), abs(b)))


def _eq(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, float) and isinstance(b, float):
        return _num_close(a, b)
    return a == b


def _exact_key(v):
    """Total order on single values: NULL < numbers (by exact value) < strings."""
    if v is None:
        return (0, 0.0, "")
    if isinstance(v, float):
        return (1, v, "")
    return (2, 0.0, str(v))


def _sort_key(row):
    # exact (unrounded) ordering: values that differ only by rounding keep the same relative order
    return tuple(_exact_key(v) for v in row)


def _col_signature(col):
    # exact numeric sort (NOT rounded): near-equal values must keep the same relative order
    return sorted(col, key=_exact_key)


def _cols_equal(a, b) -> bool:
    return len(a) == len(b) and all(_eq(x, y) for x, y in zip(_col_signature(a), _col_signature(b)))


def results_equivalent(gen_rows, gold_rows, ordered: bool = False, allow_extra_columns: bool = False) -> bool:
    gen = [[_norm(v) for v in r] for r in gen_rows]
    gold = [[_norm(v) for v in r] for r in gold_rows]
    if len(gen) != len(gold):
        return False
    if not gold:
        return True  # both empty (column count unknowable from rows alone)
    n_gold, n_gen = len(gold[0]), len(gen[0])
    if n_gen < n_gold or (n_gen != n_gold and not allow_extra_columns):
        return False
    gold_cols = [[r[j] for r in gold] for j in range(n_gold)]
    gen_cols = [[r[j] for r in gen] for j in range(n_gen)]

    # greedy column matching (gold col -> distinct generated col)
    mapping, used = [], set()
    for gc in gold_cols:
        for j, c in enumerate(gen_cols):
            if j not in used and _cols_equal(gc, c):
                mapping.append(j); used.add(j)
                break
        else:
            return False

    gen_proj = [[r[j] for j in mapping] for r in gen]
    if not ordered:
        gen_proj = sorted(gen_proj, key=_sort_key)
        gold = sorted(gold, key=_sort_key)
    return all(all(_eq(a, b) for a, b in zip(r1, r2)) for r1, r2 in zip(gen_proj, gold))
