"""Run all gold SQL on the REAL database and print a review table.

    python -m evaluation.verify_gold

Check by eye: no errors, no unexpected empty results, and for top-N queries that the
N-th and (N+1)-th rows are not tied (ties make the gold answer ambiguous).
"""
import re
import time

from src import config
from src.db import get_engine, run_query

from .scoring import load_questions


def main():
    engine = get_engine(config.DATABASE_URL_RO)
    problems = 0
    for q in load_questions():
        if not q["gold_sql"]:
            print(f"{q['id']:4} [{q['expected']}] (no SQL)")
            continue
        for k, sql in enumerate([q["gold_sql"]] + q["alt_sql"]):
            sql = sql.rstrip().rstrip(";")
            t = time.perf_counter()
            try:
                r = run_query(engine, sql, 20, 60_000)
            except Exception as e:
                problems += 1
                print(f"{q['id']:4} ERROR  {str(e).splitlines()[0][:150]}")
                continue
            flag = "EMPTY" if not r.rows else "ok"
            if flag == "EMPTY":
                problems += 1
            print(f"{q['id']:4}{'' if k == 0 else '/alt' + str(k)} {flag:5} rows={len(r.rows):>3}{'+' if r.truncated else ' '} "
                  f"{time.perf_counter() - t:5.2f}s first={r.rows[0] if r.rows else None}")
            m = re.search(r"LIMIT\s+(\d+)\s*$", sql, re.I)
            if m and int(m.group(1)) > 1:          # tie check around the LIMIT boundary
                n = int(m.group(1))
                r2 = run_query(engine, re.sub(r"LIMIT\s+\d+\s*$", f"LIMIT {n + 2}", sql, flags=re.I), n + 2, 60_000)
                tail = r2.rows[n - 1:]
                print("       boundary rows (check for ties):", tail)
    print("\nProblems:", problems)


if __name__ == "__main__":
    main()
