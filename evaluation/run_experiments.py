"""Run every evaluation question under every configuration (ablation study).

    python -m evaluation.run_experiments --configs all --runs 3 --rpm 10
    python -m evaluation.run_experiments --configs C0_names_only,C1_full_schema --runs 1 --qids E01,E02

Resumable: finished (config, run, question) triples in results/results.csv are skipped and
every LLM response is cached in results/llm_cache.sqlite. Safe to Ctrl-C and restart.
"""
from __future__ import annotations

import argparse
import csv
import os
import time
from datetime import datetime

from src import config
from src.db import get_engine
from src.llm import LLMClient
from src.pipeline import CONFIG_BY_NAME, CONFIGS, Text2SQLPipeline

from .scoring import load_questions, run_gold, score

FIELDS = ["config", "language", "run", "qid", "level", "expected", "n_tables", "n_words", "status", "correct",
          "attempts", "retries", "latency_s", "llm_latency_s", "db_latency_s", "prompt_tokens",
          "completion_tokens", "total_tokens", "n_rows", "sql", "message", "first_error",
          "provider", "model", "timestamp"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", default="all")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--rpm", type=float, default=None, help="LLM requests per minute (free-tier limit)")
    ap.add_argument("--provider", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--languages", default="roman_urdu,english", help="roman_urdu,english")
    ap.add_argument("--strict-columns", action="store_true",
                    help="reject answers that contain extra columns (default: extra columns allowed)")
    ap.add_argument("--qids", default=None, help="comma separated subset of question ids")
    ap.add_argument("--out", default=os.path.join(config.RESULTS_DIR, "results.csv"))
    args = ap.parse_args()

    cfgs = CONFIGS if args.configs == "all" else [CONFIG_BY_NAME[c] for c in args.configs.split(",")]
    qs = load_questions()
    if args.qids:
        keep = set(args.qids.split(","))
        qs = [q for q in qs if q["id"] in keep]

    engine = get_engine(config.DATABASE_URL_RO)
    llm = LLMClient(provider=args.provider, model=args.model, temperature=config.EVAL_TEMPERATURE,
                    rpm=args.rpm, cache_path=os.path.join(config.RESULTS_DIR, "llm_cache.sqlite"))
    pipe = Text2SQLPipeline(engine, llm, row_limit=config.EVAL_ROW_LIMIT, timeout_ms=60_000)

    print("Executing gold SQL ...")
    gold = {q["id"]: run_gold(engine, q, config.EVAL_ROW_LIMIT, 60_000) for q in qs}

    done = set()
    new_file = not os.path.exists(args.out)
    if not new_file:
        with open(args.out, newline="", encoding="utf-8") as f:
            done = {(r["config"], r["language"], int(r["run"]), r["qid"]) for r in csv.DictReader(f)}
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    out = open(args.out, "a", newline="", encoding="utf-8")
    w = csv.DictWriter(out, fieldnames=FIELDS)
    if new_file:
        w.writeheader()

    langs = args.languages.split(',')
    total = len(cfgs) * args.runs * len(qs) * len(langs)
    n, llm_fail = 0, 0
    for run in range(args.runs):
        for cfg in cfgs:
          for lang in langs:
            for q in qs:
                n += 1
                if (cfg.name, lang, run, q["id"]) in done:
                    continue
                text = q["question"] if lang == "roman_urdu" else q["question_en"]
                res = pipe.ask(text, cfg, run_id=run, explain=False)
                if res.status == "llm_error":
                    llm_fail += 1
                    print(f"[{n}/{total}] LLM error ({res.message[:120]}) - not recorded")
                    if llm_fail >= 5:
                        print("Too many consecutive LLM errors (quota?). Re-run later to resume.")
                        out.close(); return
                    continue
                llm_fail = 0
                ok = score(q, res, gold[q["id"]], allow_extra_columns=not args.strict_columns)
                w.writerow(dict(
                    config=cfg.name, language=lang, run=run, qid=q["id"], level=q["level"], expected=q["expected"],
                    n_tables=q["n_tables"], n_words=q["n_words"], status=res.status, correct=int(ok),
                    attempts=res.attempts, retries=res.retries, latency_s=round(res.latency_s, 3),
                    llm_latency_s=round(res.llm_latency_s, 3), db_latency_s=round(res.db_latency_s, 3),
                    prompt_tokens=res.prompt_tokens, completion_tokens=res.completion_tokens,
                    total_tokens=res.total_tokens, n_rows=len(res.rows), sql=res.sql,
                    message=res.message, first_error=(res.errors[0] if res.errors else ""),
                    provider=llm.provider, model=llm.model, timestamp=datetime.now().isoformat(timespec="seconds")))
                out.flush()
                print(f"[{n}/{total}] {cfg.name} {lang} run{run} {q['id']}: {'OK ' if ok else 'BAD'} ({res.status})")
    out.close()
    print("Finished. Next: python -m evaluation.analyze && python -m evaluation.error_analysis")


if __name__ == "__main__":
    main()
