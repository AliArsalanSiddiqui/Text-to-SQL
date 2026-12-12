"""Text-to-SQL pipeline + experiment configurations."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from . import config
from .db import QueryResult, run_query
from .prompts import (SYSTEM_PROMPT, build_explain_prompt, build_retry_prompt, build_user_prompt,
                      parse_llm_output)
from .schema_context import ContextOptions, SchemaContextBuilder
from .validator import apply_row_limit, validate_sql


@dataclass(frozen=True)
class PipelineConfig:
    name: str
    detail: str = "full"           # "names" | "full"
    samples: bool = False
    descriptions: bool = False
    few_shot: bool = False
    max_retries: int = 0

    @property
    def context_options(self) -> ContextOptions:
        return ContextOptions(detail=self.detail, samples=self.samples, descriptions=self.descriptions)


# One improvement at a time (cumulative):
CONFIGS = [
    PipelineConfig("C0_names_only", detail="names"),
    PipelineConfig("C1_full_schema"),
    PipelineConfig("C2_sample_rows", samples=True),
    PipelineConfig("C3_descriptions", samples=True, descriptions=True),
    PipelineConfig("C4_few_shot", samples=True, descriptions=True, few_shot=True),
    PipelineConfig("C5_retry", samples=True, descriptions=True, few_shot=True, max_retries=2),
]
CONFIG_BY_NAME = {c.name: c for c in CONFIGS}
BEST_CONFIG = CONFIG_BY_NAME["C5_retry"]


@dataclass
class PipelineResult:
    question: str
    config: str
    status: str = "error"          # ok | unanswerable | blocked | error | llm_error
    sql: str = ""
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    truncated: bool = False
    message: str = ""              # reason for unanswerable/blocked/error
    explanation: str = ""
    attempts: int = 0
    retries: int = 0
    errors: list[str] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    llm_latency_s: float = 0.0
    db_latency_s: float = 0.0
    attempt_sqls: list[str] = field(default_factory=list)

    @property
    def latency_s(self) -> float:
        return self.llm_latency_s + self.db_latency_s

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


def _short_error(e: Exception) -> str:
    msg = str(getattr(e, "orig", e)).strip().splitlines()
    return (msg[0] if msg else type(e).__name__)[:300]


class Text2SQLPipeline:
    def __init__(self, engine: Engine, llm, row_limit: int | None = None, timeout_ms: int | None = None):
        self.engine = engine
        self.llm = llm
        self.builder = SchemaContextBuilder(engine)
        self.row_limit = row_limit or config.APP_ROW_LIMIT
        self.timeout_ms = timeout_ms or config.QUERY_TIMEOUT_MS

    def ask(self, question: str, cfg: PipelineConfig = BEST_CONFIG, run_id: int = 0,
            explain: bool = False, lang: str = "ur") -> PipelineResult:
        res = PipelineResult(question=question, config=cfg.name)
        schema_text = self.builder.build(cfg.context_options)
        user = build_user_prompt(schema_text, question, cfg.few_shot)

        for attempt in range(cfg.max_retries + 1):
            res.attempts = attempt + 1
            try:
                resp = self.llm.generate(SYSTEM_PROMPT, user, run_id)
            except Exception as e:  # network/quota problems
                res.status, res.message = "llm_error", str(e)[:300]
                return res
            res.prompt_tokens += resp.prompt_tokens
            res.completion_tokens += resp.completion_tokens
            res.llm_latency_s += resp.latency_s

            parsed = parse_llm_output(resp.text)
            if parsed.unanswerable:
                res.status, res.message = "unanswerable", parsed.reason
                return res

            v = validate_sql(parsed.sql)
            res.sql = v.sql or parsed.sql
            res.attempt_sqls.append(res.sql)
            if not v.ok:
                res.status, res.message = "blocked", v.reason
                return res

            try:
                qr: QueryResult = run_query(self.engine, apply_row_limit(v.sql, self.row_limit + 1),
                                            self.row_limit, self.timeout_ms)
            except SQLAlchemyError as e:
                err = _short_error(e)
                res.errors.append(err)
                if attempt < cfg.max_retries:
                    res.retries += 1
                    user = build_retry_prompt(schema_text, question, cfg.few_shot, v.sql, err)
                    continue
                res.status, res.message = "error", err
                return res

            res.status = "ok"
            res.columns, res.rows, res.truncated = qr.columns, qr.rows, qr.truncated
            res.db_latency_s += qr.elapsed_s
            break

        if explain and res.status == "ok":
            try:
                sys_p, usr_p = build_explain_prompt(question, res.sql, res.columns, res.rows, res.truncated, lang)
                e = self.llm.generate(sys_p, usr_p, run_id)
                res.explanation = e.text.strip()
                res.prompt_tokens += e.prompt_tokens
                res.completion_tokens += e.completion_tokens
                res.llm_latency_s += e.latency_s
            except Exception:
                res.explanation = ""
        return res
