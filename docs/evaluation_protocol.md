# Evaluation protocol (fixed before running experiments)

**Metric.** Execution accuracy: a run is correct when the result set of the generated SQL is equivalent to the gold result set (`evaluation/compare.py`).

**Comparison rules.** Column names ignored; column order ignored; every gold column must appear in the answer, extra columns are allowed (strict mode `--strict-columns` rejects them); row order ignored unless the question is flagged `ordered` (unique sort key such as months); numbers equal within max(0.01, 0.1%); dates compared as ISO dates and `YYYY-MM` read as first of month; NULL = NULL. Rank order of top-N lists is not checked, only membership and values.

**Special questions.** `abstain` (4): correct only if the system answers `UNANSWERABLE`. `ambiguous` (3): correct if it abstains OR matches the gold or any accepted alternative interpretation.

**Configurations (cumulative, one change at a time).** C0 table names only -> C1 full schema with keys -> C2 + sample rows -> C3 + column descriptions/business rules -> C4 + few-shot examples (never from the eval set; `tests/test_leakage.py`) -> C5 + error-retry (max 2).

**Repeats.** 3 runs per configuration at temperature `EVAL_TEMPERATURE` (default 0.3); responses cached per (prompt, run_id).

**Statistics.** Bootstrap 95% CI resampling questions (10,000 draws); exact McNemar on per-question majority correctness (>=50% of runs) between consecutive configs with Holm correction, plus each config vs C0; accuracy stratified by level.

**Cost.** Latency = LLM time + DB time (cached responses keep original latency); tokens = prompt + completion.

**Gold SQL verification.** Run `python -m evaluation.verify_gold` on the real database; fix errors, empty results and ties at top-N boundaries before experiments.

**Limitations to report.** Single dataset, one LLM family per run, 62 questions (wide CIs), Roman Urdu spelling is not standardised, and heuristic error categories need manual review.
