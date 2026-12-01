"""Categorise every failure and relate failures to question properties.

    python -m evaluation.error_analysis

Categories (first matching rule wins):
  answered_unanswerable | wrong_abstention | ambiguity | blocked_unsafe_sql | hallucinated_column |
  hallucinated_table | wrong_function_or_type | timeout | syntax_error | wrong_aggregation (DB error) |
  other_sql_error | fanout_duplication | wrong_join | wrong_aggregation | date_misinterpretation |
  wrong_filter | other_wrong_result
The heuristics give a first pass; review results/error_analysis.csv by hand and fill `manual_category`.
"""
from __future__ import annotations

import os
import re

import pandas as pd
from scipy import stats

from src import config
from src.validator import mask_literals, tables_used

from .analyze import ORDER, load, per_question
from .scoring import load_questions

AGG = re.compile(r"\b(count|sum|avg|min|max|percentile_cont|row_number|lag|lead)\s*\(", re.I)
DATE_FN = re.compile(r"\b(extract|date_trunc|to_char|interval|age|date_part)\b", re.I)


def _aggs(sql):
    s = mask_literals(sql or "")
    return {m.lower() for m in AGG.findall(s)} | ({"distinct"} if re.search(r"count\s*\(\s*distinct", s, re.I) else set())


def _filters(sql):
    s = mask_literals(sql or "").lower()
    return {"where": " where " in f" {s} ", "having": " having " in f" {s} ", "group": " group by " in f" {s} "}


def categorize(row: pd.Series, q: dict) -> str | None:
    if row["correct"] == 1:
        return None
    st, gen, gold = row["status"], str(row["sql"] if pd.notna(row["sql"]) else ""), q["gold_sql"]
    if q["expected"] == "abstain":
        return "answered_unanswerable"
    if st == "unanswerable":
        return "wrong_abstention"
    if st == "blocked":
        return "blocked_unsafe_sql"
    if st == "error":
        err = str(row["message"]).lower()
        if re.search(r"column .* does not exist", err):
            return "hallucinated_column"
        if re.search(r"relation .* does not exist", err):
            return "hallucinated_table"
        if re.search(r"function .* does not exist|operator does not exist|cannot cast|invalid input syntax", err):
            return "wrong_function_or_type"
        if "timeout" in err or "canceling statement" in err:
            return "timeout"
        if "syntax error" in err:
            return "syntax_error"
        if "group by" in err:
            return "wrong_aggregation"
        return "other_sql_error"
    if q["expected"] == "ambiguous":
        return "ambiguity"
    gt, mt = tables_used(gold), tables_used(gen)
    if {"order_items"} <= mt and (mt & {"order_payments", "order_reviews"}) and not ({"order_items"} <= gt and gt & {"order_payments", "order_reviews"}):
        return "fanout_duplication"
    if gt != mt:
        return "wrong_join"
    if _aggs(gold) != _aggs(gen) or _filters(gold)["group"] != _filters(gen)["group"]:
        return "wrong_aggregation"
    if DATE_FN.search(mask_literals(gold)) and not (DATE_FN.search(mask_literals(gen)) and _filters(gen)["where"]):
        return "date_misinterpretation"
    if _filters(gold) != _filters(gen):
        return "wrong_filter"
    if DATE_FN.search(mask_literals(gold)):
        return "date_misinterpretation"
    return "other_wrong_result"


def main(language: str = "roman_urdu"):
    df = load(language=language)
    qs = {q["id"]: q for q in load_questions()}
    df["category"] = [categorize(r, qs[r["qid"]]) for _, r in df.iterrows()]
    fails = df[df["category"].notna()].copy()
    fails["question"] = fails["qid"].map(lambda i: qs[i]["question"])
    fails["gold_sql"] = fails["qid"].map(lambda i: re.sub(r"\s+", " ", qs[i]["gold_sql"]))
    fails["manual_category"] = ""
    os.makedirs(config.RESULTS_DIR, exist_ok=True)
    fails[["config", "run", "qid", "level", "category", "manual_category", "question", "status", "message",
           "sql", "gold_sql"]].to_csv(os.path.join(config.RESULTS_DIR, "error_analysis.csv"), index=False)

    pd.set_option("display.width", 200)
    counts = fails.pivot_table(index="category", columns="config", values="qid", aggfunc="count",
                               fill_value=0, observed=True)
    counts["TOTAL"] = counts.sum(axis=1)
    print("== Failure categories per configuration =="); print(counts.sort_values("TOTAL", ascending=False).to_string())

    # What fixed each category? failures of config i that are majority-correct in config i+1
    pq = per_question(df)
    wide = pq.pivot(index="qid", columns="config", values="q_acc") >= 0.5
    cfgs = [c for c in ORDER if c in wide.columns]
    fixed = []
    for a, b in zip(cfgs, cfgs[1:]):
        fa = fails[fails["config"] == a].drop_duplicates(["qid", "category"])
        for cat, g in fa.groupby("category"):
            n_fixed = int(sum(wide.loc[qid, b] for qid in g["qid"]))
            fixed.append(dict(step=f"{a} -> {b}", category=cat, failing=len(g), fixed_next_step=n_fixed))
    fx = pd.DataFrame(fixed)
    print("\n== Categories fixed by each design step =="); print(fx.to_string(index=False) if len(fx) else "n/a")
    fx.to_csv(os.path.join(config.RESULTS_DIR, "tables", "fixed_by_step.csv"), index=False) if os.path.isdir(
        os.path.join(config.RESULTS_DIR, "tables")) else None

    # failure vs. question properties (best configuration last in ORDER)
    best = df[df["config"] == cfgs[-1]]
    pqb = best.groupby("qid").agg(acc=("correct", "mean"), n_tables=("n_tables", "first"), n_words=("n_words", "first"),
                                  level=("level", "first")).reset_index()
    ans = pqb[pqb["n_tables"] > 0]
    print(f"\n== Accuracy of {cfgs[-1]} vs number of tables in gold SQL ==")
    print(ans.groupby("n_tables")["acc"].agg(["mean", "count"]).round(3).to_string())
    for col in ("n_tables", "n_words"):
        rho, p = stats.spearmanr(ans[col], ans["acc"])
        print(f"Spearman({col}, accuracy) = {rho:.3f} (p={p:.3f})")
    ans = ans.assign(length_bucket=pd.qcut(ans["n_words"], 3, labels=["short", "medium", "long"], duplicates="drop"))
    print("\nAccuracy by question length bucket:"); print(ans.groupby("length_bucket", observed=True)["acc"].mean().round(3).to_string())
    print("\nWrote results/error_analysis.csv (fill the manual_category column after reviewing).")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--language", default="roman_urdu", choices=["roman_urdu", "english"])
    main(ap.parse_args().language)
