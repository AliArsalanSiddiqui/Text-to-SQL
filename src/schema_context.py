"""Schema context builder: turns the live database into prompt text.

Progressive richness (used by the ablation study):
  names   -> only table names
  full    -> tables, columns, data types, primary and foreign keys
  samples -> + a few sample rows per table
  descr   -> + hand-written table/column descriptions and business rules
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from .column_descriptions import BUSINESS_RULES, COLUMN_DESCRIPTIONS, TABLE_DESCRIPTIONS
from .validator import ALLOWED_TABLES

TABLE_ORDER = [
    "customers", "orders", "order_items", "order_payments", "order_reviews",
    "products", "sellers", "product_category_name_translation", "geolocation",
]


@dataclass(frozen=True)
class ContextOptions:
    detail: str = "full"          # "names" | "full"
    samples: bool = False
    descriptions: bool = False
    n_samples: int = 3
    max_cell_chars: int = 40


class SchemaContextBuilder:
    def __init__(self, engine: Engine):
        self.engine = engine
        self._schema: dict | None = None
        self._samples: dict[str, tuple[list[str], list[tuple]]] = {}
        self._cache: dict[ContextOptions, str] = {}

    # ---------- introspection ----------
    def introspect(self) -> dict:
        if self._schema is not None:
            return self._schema
        insp = inspect(self.engine)
        schema = {}
        for t in TABLE_ORDER:
            if t not in insp.get_table_names():
                continue
            pk = set(insp.get_pk_constraint(t).get("constrained_columns") or [])
            fks = {}
            for fk in insp.get_foreign_keys(t):
                for c, rc in zip(fk["constrained_columns"], fk["referred_columns"]):
                    fks[c] = f"{fk['referred_table']}.{rc}"
            cols = [{"name": c["name"], "type": str(c["type"]).upper(),
                     "pk": c["name"] in pk, "fk": fks.get(c["name"])}
                    for c in insp.get_columns(t)]
            schema[t] = cols
        self._schema = schema
        return schema

    def _sample_rows(self, table: str, n: int):
        if table not in self._samples:
            if table not in ALLOWED_TABLES:
                raise ValueError(table)
            with self.engine.connect() as conn:
                res = conn.execute(text(f"SELECT * FROM {table} LIMIT {int(n)}"))
                self._samples[table] = (list(res.keys()), [tuple(r) for r in res.fetchall()])
        return self._samples[table]

    @staticmethod
    def _fmt_cell(v, max_chars: int) -> str:
        if v is None:
            return "NULL"
        if isinstance(v, Decimal):
            v = float(v)
        s = str(v).replace("\n", " ")
        return s if len(s) <= max_chars else s[: max_chars - 1] + "…"

    # ---------- formatting ----------
    def build(self, opts: ContextOptions) -> str:
        if opts in self._cache:
            return self._cache[opts]
        schema = self.introspect()
        if opts.detail == "names":
            text_ = "Tables: " + ", ".join(schema.keys())
            self._cache[opts] = text_
            return text_

        parts = ["-- PostgreSQL schema (Olist Brazilian e-commerce)"]
        for table, cols in schema.items():
            if opts.descriptions and table in TABLE_DESCRIPTIONS:
                parts.append(f"\n-- {TABLE_DESCRIPTIONS[table]}")
            else:
                parts.append("")
            parts.append(f"TABLE {table} (")
            lines = []
            for c in cols:
                line = f"  {c['name']} {c['type']}"
                if c["pk"]:
                    line += " PRIMARY KEY"
                if c["fk"]:
                    line += f" REFERENCES {c['fk']}"
                lines.append(line)
            # attach descriptions as trailing comments
            out = []
            for i, (c, line) in enumerate(zip(cols, lines)):
                comma = "," if i < len(lines) - 1 else ""
                d = COLUMN_DESCRIPTIONS.get(table, {}).get(c["name"]) if opts.descriptions else None
                out.append(f"{line}{comma}" + (f"  -- {d}" if d else ""))
            parts.extend(out)
            parts.append(")")
            if opts.samples:
                names, rows = self._sample_rows(table, opts.n_samples)
                parts.append(f"-- sample rows ({', '.join(names)}):")
                for r in rows:
                    parts.append("--   " + " | ".join(self._fmt_cell(v, opts.max_cell_chars) for v in r))
        if opts.descriptions:
            parts.append("\n-- BUSINESS RULES")
            parts.extend(f"-- * {r}" for r in BUSINESS_RULES)
        text_ = "\n".join(parts)
        self._cache[opts] = text_
        return text_
