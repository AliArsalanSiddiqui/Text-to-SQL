"""Prompt templates + parsing of the model output."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .fewshot import FEW_SHOT_EXAMPLES

GLOSSARY = (
    "kitne/kitni/kitna = how many/much; batao/dikhao/bataiye = show/tell; sab se zyada = the most/highest; "
    "sab se kam = the least/lowest; zyada = more/greater; kam = less/fewer; har = each/per; kul/total = total; "
    "ginti/tadaad = count; ausat/average = average; mahina/mahine = month; saal = year; din = days; "
    "pehla/pehle = first; aakhri = last; mehnga = expensive; sasta = cheap; bika/bike = sold; "
    "deliver hue = delivered; cancel ho gaye = canceled; aur = and; ya = or; jahan/jin = where/which; "
    "wale/wali = having/with; sirf = only; hissa/share = share; fisad/percent = percent."
)

SYSTEM_PROMPT = f"""You are an expert PostgreSQL data analyst for an e-commerce marketplace database (Olist, Brazil).
Convert the user's question into exactly ONE PostgreSQL SELECT query.

LANGUAGE: Questions are usually written in Roman Urdu (Urdu in Latin letters, e.g. "Kitne orders deliver ho chuke hain?"), sometimes English or a mix. Understand them fully. SQL keywords, table names, column names and aliases stay in English.
Roman Urdu glossary: {GLOSSARY}

RULES:
- Output ONLY the SQL. No explanation, no markdown fences.
- One statement; SELECT (optionally with WITH) only. Never modify data.
- Use ONLY tables and columns that appear in the schema. Never invent columns.
- Give computed columns readable English aliases.
- If the database cannot answer the question (the information does not exist) or the question is too vague to have one sensible meaning, output exactly one line instead of SQL:
UNANSWERABLE: <short reason in Roman Urdu>"""


def format_few_shot() -> str:
    blocks = [f"Question: {e['question']}\nSQL:\n{e['sql']}" for e in FEW_SHOT_EXAMPLES]
    return "EXAMPLES:\n\n" + "\n\n".join(blocks) + "\n"


def build_user_prompt(schema_text: str, question: str, few_shot: bool) -> str:
    parts = ["DATABASE SCHEMA:\n" + schema_text, ""]
    if few_shot:
        parts += [format_few_shot()]
    parts += [f"Question: {question}", "SQL:"]
    return "\n".join(parts)


def build_retry_prompt(schema_text: str, question: str, few_shot: bool, bad_sql: str, error: str) -> str:
    base = build_user_prompt(schema_text, question, few_shot)
    return (base.rsplit("SQL:", 1)[0]
            + f"Your previous SQL failed.\nPrevious SQL:\n{bad_sql}\n\nPostgreSQL error:\n{error}\n\n"
              "Fix the problem and output ONLY the corrected SQL (or the UNANSWERABLE line).\nSQL:")


def build_explain_prompt(question: str, sql: str, columns: list[str], rows: list, truncated: bool,
                         lang: str = "ur") -> tuple[str, str]:
    if lang == "en":
        system = ("You explain SQL query results to a non-technical shop owner in simple English. "
                  "Use ONLY the numbers in the result. 2-4 short sentences. "
                  "Currency is Brazilian Real (BRL). Do not mention SQL syntax.")
    else:
        system = ("You explain SQL query results to a non-technical shop owner in everyday Pakistani Roman Urdu "
                  "(Urdu written in Latin letters) mixed naturally with common English words, the way people speak: "
                  "say 'result', 'average', 'total', 'percent', 'orders' and avoid formal Urdu words like 'natija' or 'ausat'. "
                  "Use ONLY the numbers in the result. 2-4 short sentences. "
                  "Currency is Brazilian Real (BRL). Do not mention SQL syntax.")
    head = " | ".join(columns)
    body = "\n".join(" | ".join("NULL" if v is None else str(v) for v in r) for r in rows[:15])
    note = "\n(Result is truncated: only the first rows are shown.)" if truncated else ""
    user = f"Question: {question}\n\nResult ({len(rows)} rows, first 15 shown):\n{head}\n{body}{note}\n\nExplanation:"
    return system, user


@dataclass
class ParsedOutput:
    sql: str = ""
    unanswerable: bool = False
    reason: str = ""


_FENCE_RE = re.compile(r"```(?:sql|postgresql|pgsql)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)
_UNANS_RE = re.compile(r"^\W*UNANSWERABLE\b\W*(.*)$", re.IGNORECASE | re.DOTALL)


def parse_llm_output(text: str) -> ParsedOutput:
    t = (text or "").strip()
    m = _FENCE_RE.search(t)
    if m:
        t = m.group(1).strip()
    t = re.sub(r"^\s*sql\s*:?\s*\n", "", t, flags=re.IGNORECASE).strip()
    u = _UNANS_RE.match(t)
    if u:
        return ParsedOutput(unanswerable=True, reason=u.group(1).strip().splitlines()[0] if u.group(1).strip() else "")
    # model added prose before the query -> start at first SELECT/WITH
    if not re.match(r"^\s*\(*\s*(select|with)\b", t, re.IGNORECASE):
        m2 = re.search(r"\b(with|select)\b", t, re.IGNORECASE)
        if m2:
            t = t[m2.start():]
    return ParsedOutput(sql=t.strip())
