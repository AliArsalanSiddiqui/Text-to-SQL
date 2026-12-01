"""SQL safety validator.

Accepts exactly ONE read-only statement (SELECT / WITH ... SELECT), blocks
data-modifying and dangerous keywords/functions, and wraps the query in a row limit.

The core checks are pure Python (no extra dependency). If `sqlglot` is installed an
additional AST-based check is applied (statement types + table whitelist).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

ALLOWED_TABLES = {
    "customers", "orders", "order_items", "order_payments", "order_reviews",
    "products", "sellers", "product_category_name_translation", "geolocation",
}

FORBIDDEN_WORDS = [
    "insert", "update", "delete", "drop", "alter", "create", "truncate", "grant",
    "revoke", "copy", "execute", "merge", "vacuum", "analyze", "call", "into",
    "reindex", "cluster", "listen", "notify", "lock", "refresh", "comment",
    "pg_sleep", "dblink", "set_config", "current_setting", "lo_import", "lo_export",
    "pg_read_file", "pg_ls_dir", "pg_terminate_backend", "pg_cancel_backend",
    "generate_series",  # cheap way to burn CPU / memory
]
_FORBIDDEN_RE = re.compile(r"\b(" + "|".join(FORBIDDEN_WORDS) + r")\b", re.IGNORECASE)
_SYSTEM_RE = re.compile(r"\b(pg_\w+|information_schema|pg_catalog)\b", re.IGNORECASE)
_START_RE = re.compile(r"^\s*\(*\s*(select|with)\b", re.IGNORECASE)


@dataclass
class ValidationResult:
    ok: bool
    sql: str = ""
    reason: str = ""


def strip_comments(sql: str) -> str:
    """Remove -- line comments and /* block */ comments (outside string literals)."""
    out, i, n = [], 0, len(sql)
    while i < n:
        c = sql[i]
        if c == "'":                       # string literal: copy verbatim
            j = i + 1
            while j < n:
                if sql[j] == "'" and j + 1 < n and sql[j + 1] == "'":
                    j += 2
                    continue
                if sql[j] == "'":
                    break
                j += 1
            out.append(sql[i:j + 1]); i = j + 1
        elif sql.startswith("--", i):
            j = sql.find("\n", i)
            i = n if j == -1 else j
        elif sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            i = n if j == -1 else j + 2
            out.append(" ")
        else:
            out.append(c); i += 1
    return "".join(out)


def mask_literals(sql: str) -> str:
    """Blank out the *content* of string literals so keywords inside them are ignored."""
    return re.sub(r"'(?:[^']|'')*'", "''", sql)


def tables_used(sql: str) -> set[str]:
    """Known tables mentioned in the query (whole-word match)."""
    masked = mask_literals(sql).lower()
    return {t for t in ALLOWED_TABLES if re.search(rf"\b{t}\b", masked)}


def _sqlglot_checks(sql: str) -> str | None:
    """Optional AST checks. Returns an error string or None. Never raises."""
    try:
        import sqlglot
        from sqlglot import exp
    except Exception:
        return None
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
        bad = tuple(getattr(exp, n) for n in
                    ("Insert", "Update", "Delete", "Drop", "Create", "Alter", "Command", "Merge")
                    if hasattr(exp, n))
        if bad and tree.find(*bad):
            return "Query contains a non read-only statement."
        ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
        names = {t.name.lower() for t in tree.find_all(exp.Table) if t.name}
        unknown = names - ctes - ALLOWED_TABLES
        if unknown:
            return f"Unknown or disallowed table(s): {', '.join(sorted(unknown))}"
    except Exception:
        return None  # parser limitation -> rely on the other layers
    return None


def validate_sql(sql: str) -> ValidationResult:
    if not sql or not sql.strip():
        return ValidationResult(False, "", "Empty query.")
    cleaned = strip_comments(sql).strip()
    while cleaned.endswith(";"):
        cleaned = cleaned[:-1].rstrip()
    if not cleaned:
        return ValidationResult(False, "", "Empty query.")
    masked = mask_literals(cleaned)
    if ";" in masked:
        return ValidationResult(False, cleaned, "Only a single SQL statement is allowed.")
    if not _START_RE.match(masked):
        return ValidationResult(False, cleaned, "Only SELECT queries are allowed.")
    m = _FORBIDDEN_RE.search(masked)
    if m:
        return ValidationResult(False, cleaned, f"Forbidden keyword/function: {m.group(1).upper()}")
    m = _SYSTEM_RE.search(masked)
    if m:
        return ValidationResult(False, cleaned, f"Access to system objects is not allowed ({m.group(1)}).")
    err = _sqlglot_checks(cleaned)
    if err:
        return ValidationResult(False, cleaned, err)
    return ValidationResult(True, cleaned, "")


def apply_row_limit(sql: str, limit: int) -> str:
    """Wrap a validated query so the database itself never returns more than `limit` rows."""
    return f"SELECT * FROM (\n{sql}\n) AS _limited LIMIT {int(limit)}"
