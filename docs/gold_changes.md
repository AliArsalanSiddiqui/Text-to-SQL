# Changes made to the evaluation set / scoring after the first full run

Transparency note: these changes were made AFTER seeing results, so they must be reported. Each one is justified
by the question text (a gold query must return what the question asks, nothing more), not by making the model pass.

| Item | Change | Justification |
|---|---|---|
| Scoring bug (compare.py) | Numbers were sorted by a value rounded to whole numbers before matching, so identical answers in a different row order failed. Now sorted by exact value. | Pure bug. 93 correct answers (M21, H05, M19, H06) were wrongly scored 0. All generated SQL was unchanged. |
| H06 gold | Returns `seller_id` only. | Question says "list the sellers"; the gold also returned `avg_price`. |
| H10 gold | Returns `payment_type` and `share_pct` only. | Question asks for each type's share; the gold also returned a count. |
| H14 gold | Returns `category` only. | Question says "list the categories"; the gold also returned price and count. |
| M17 alternative | Added accepted `alt_sql`: average of per-order total payment. | "Average payment value per order status" can mean per payment row or per order. Both are defensible. |
| Extra columns | Allowed by default (every gold column must still be present). `--strict-columns` restores the old rule. | A correct answer with an additional helpful column (H08, A02) is still a correct answer. |

Files to keep for the report: `results_before_fix.csv` (original scoring), `results_strict_rules.csv` (after bug fix, strict columns, old gold), `results.csv` (final).
