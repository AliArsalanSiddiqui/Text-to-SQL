"""Few-shot examples must never come from the evaluation set."""
import re

from evaluation.questions_source import Q
from src.fewshot import FEW_SHOT_EXAMPLES


def _n(s):
    return re.sub(r"\W+", " ", s.lower()).strip()


def test_no_question_or_sql_overlap():
    qs = {_n(q["question"]) for q in Q}
    sqls = {_n(q["gold_sql"]) for q in Q if q["gold_sql"]} | {_n(a) for q in Q for a in q["alt_sql"]}
    for ex in FEW_SHOT_EXAMPLES:
        assert _n(ex["question"]) not in qs, ex["question"]
        assert _n(ex["sql"]) not in sqls, ex["question"]


def test_every_question_has_english_text():
    for q in Q:
        assert q.get("question_en", "").strip(), q["id"]
