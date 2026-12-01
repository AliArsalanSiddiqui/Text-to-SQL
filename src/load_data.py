"""Clean the Olist CSVs and load them into PostgreSQL.

    1. Download the dataset from Kaggle and unzip the CSVs into data/raw/
    2. python -m src.load_data --create-ro-role --ro-password 'S0me-Strong-Pass'

Cleaning steps (all logged to results/data_quality_report.json):
  * trim strings, empty strings -> NULL, zip prefixes zero-padded to 5 digits
  * geolocation: ~1M rows -> one row per zip prefix (mean lat/lng, most frequent city/state)
  * order_reviews: duplicate (review_id, order_id) pairs removed (latest answer kept)
  * misspelled columns renamed (product_name_lenght -> product_name_length ...)
  * 2 product categories missing from the translation table are added
  * orphan rows (FK violations) are dropped and counted
"""
from __future__ import annotations

import argparse
import json
import os
import re

import pandas as pd

from . import config

RAW = os.path.join(config.ROOT, "data", "raw")
FILES = {
    "customers": "olist_customers_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "products": "olist_products_dataset.csv",
    "product_category_name_translation": "product_category_name_translation.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
}
LOAD_ORDER = list(FILES)
MISSING_TRANSLATIONS = {
    "pc_gamer": "pc_gamer",
    "portateis_cozinha_e_preparadores_de_alimentos": "portable_kitchen_food_preparers",
}


def read(table: str) -> pd.DataFrame:
    path = os.path.join(RAW, FILES[table])
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} not found. Download the Olist dataset from Kaggle into data/raw/")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    for c in df.columns:
        df[c] = df[c].str.strip().replace("", pd.NA)
    return df


def _zip(s: pd.Series) -> pd.Series:
    return s.str.zfill(5)


def clean_all() -> tuple[dict[str, pd.DataFrame], dict]:
    rep: dict = {}
    T: dict[str, pd.DataFrame] = {}

    def log(t, raw, df, **extra):
        rep[t] = {"rows_raw": int(raw), "rows_loaded": int(len(df)),
                  "nulls": {c: int(n) for c, n in df.isna().sum().items() if n}, **extra}

    # customers / sellers
    df = read("customers"); raw = len(df)
    df = df.drop_duplicates("customer_id"); df["customer_zip_code_prefix"] = _zip(df["customer_zip_code_prefix"])
    df["customer_city"] = df["customer_city"].str.lower(); df["customer_state"] = df["customer_state"].str.upper()
    T["customers"] = df; log("customers", raw, df, unique_people=int(df["customer_unique_id"].nunique()))

    df = read("sellers"); raw = len(df)
    df = df.drop_duplicates("seller_id"); df["seller_zip_code_prefix"] = _zip(df["seller_zip_code_prefix"])
    df["seller_city"] = df["seller_city"].str.lower(); df["seller_state"] = df["seller_state"].str.upper()
    T["sellers"] = df; log("sellers", raw, df)

    # geolocation -> one row per zip prefix
    df = read("geolocation"); raw = len(df)
    df["geolocation_zip_code_prefix"] = _zip(df["geolocation_zip_code_prefix"])
    df["geolocation_lat"] = pd.to_numeric(df["geolocation_lat"]); df["geolocation_lng"] = pd.to_numeric(df["geolocation_lng"])
    df["geolocation_city"] = df["geolocation_city"].str.lower(); df["geolocation_state"] = df["geolocation_state"].str.upper()
    mode = lambda s: s.mode().iloc[0] if not s.mode().empty else pd.NA
    g = df.groupby("geolocation_zip_code_prefix").agg(
        geolocation_lat=("geolocation_lat", "mean"), geolocation_lng=("geolocation_lng", "mean"),
        geolocation_city=("geolocation_city", mode), geolocation_state=("geolocation_state", mode)).reset_index()
    T["geolocation"] = g; log("geolocation", raw, g, duplicate_rows_collapsed=int(raw - len(g)))

    # products + translation
    df = read("products"); raw = len(df)
    df = df.rename(columns={"product_name_lenght": "product_name_length",
                            "product_description_lenght": "product_description_length"})
    for c in df.columns[2:]:
        df[c] = pd.to_numeric(df[c]).round().astype("Int64")
    T["products"] = df.drop_duplicates("product_id"); log("products", raw, T["products"])

    df = read("product_category_name_translation"); raw = len(df)
    add = pd.DataFrame({"product_category_name": list(MISSING_TRANSLATIONS),
                        "product_category_name_english": list(MISSING_TRANSLATIONS.values())})
    df = pd.concat([df, add]).drop_duplicates("product_category_name")
    T["product_category_name_translation"] = df
    log("product_category_name_translation", raw, df, added_missing_categories=len(MISSING_TRANSLATIONS))

    # orders and children
    df = read("orders"); raw = len(df)
    for c in [c for c in df.columns if c.endswith("_at") or c.endswith("_date") or c.endswith("_timestamp")]:
        df[c] = pd.to_datetime(df[c])
    df = df.drop_duplicates("order_id")
    n0 = len(df); df = df[df["customer_id"].isin(T["customers"]["customer_id"])]
    T["orders"] = df; log("orders", raw, df, orphans_removed=int(n0 - len(df)),
                          status_counts=df["order_status"].value_counts().to_dict())
    oid = set(df["order_id"])

    df = read("order_items"); raw = len(df)
    df["order_item_id"] = df["order_item_id"].astype(int)
    df["shipping_limit_date"] = pd.to_datetime(df["shipping_limit_date"])
    df["price"] = pd.to_numeric(df["price"]).round(2); df["freight_value"] = pd.to_numeric(df["freight_value"]).round(2)
    n0 = len(df)
    df = df[df["order_id"].isin(oid) & df["product_id"].isin(T["products"]["product_id"])
            & df["seller_id"].isin(T["sellers"]["seller_id"])].drop_duplicates(["order_id", "order_item_id"])
    T["order_items"] = df; log("order_items", raw, df, orphans_removed=int(n0 - len(df)))

    df = read("order_payments"); raw = len(df)
    df["payment_sequential"] = df["payment_sequential"].astype(int)
    df["payment_installments"] = pd.to_numeric(df["payment_installments"]).astype("Int64")
    df["payment_value"] = pd.to_numeric(df["payment_value"]).round(2)
    n0 = len(df); df = df[df["order_id"].isin(oid)].drop_duplicates(["order_id", "payment_sequential"])
    T["order_payments"] = df; log("order_payments", raw, df, orphans_removed=int(n0 - len(df)),
                                  zero_value_payments=int((df["payment_value"] == 0).sum()))

    df = read("order_reviews"); raw = len(df)
    df["review_score"] = df["review_score"].astype(int)
    for c in ("review_creation_date", "review_answer_timestamp"):
        df[c] = pd.to_datetime(df[c])
    n0 = len(df)
    df = df[df["order_id"].isin(oid)].sort_values("review_answer_timestamp").drop_duplicates(["review_id", "order_id"], keep="last")
    T["order_reviews"] = df; log("order_reviews", raw, df, duplicates_removed=int(n0 - len(df)))
    return T, rep


def _py(v):
    if v is pd.NA or v is pd.NaT or (isinstance(v, float) and v != v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    if hasattr(v, "item"):
        return v.item()
    return v


def load(url: str, ro_password: str | None):
    import psycopg
    T, rep = clean_all()
    with open(os.path.join(config.ROOT, "sql", "schema.sql")) as f:
        schema = f.read()
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute(schema)
            for t in LOAD_ORDER:
                df = T[t]
                cols = list(df.columns)
                with cur.copy(f"COPY {t} ({', '.join(cols)}) FROM STDIN") as cp:
                    for row in df.itertuples(index=False, name=None):
                        cp.write_row([_py(v) for v in row])
                print(f"loaded {t:36} {len(df):>8,} rows")
        conn.commit()
        conn.autocommit = True
        conn.execute("ANALYZE")
        if ro_password:
            if not re.fullmatch(r"[A-Za-z0-9_\-!#%^*+=.]{8,64}", ro_password):
                raise SystemExit("RO password: 8-64 chars from A-Z a-z 0-9 _ - ! # % ^ * + = .")
            with open(os.path.join(config.ROOT, "sql", "readonly_role.sql")) as f:
                conn.execute(f.read().replace("__RO_PASSWORD__", ro_password))
            print("read-only role text2sql_ro created/updated")
    os.makedirs(config.RESULTS_DIR, exist_ok=True)
    with open(os.path.join(config.RESULTS_DIR, "data_quality_report.json"), "w") as f:
        json.dump(rep, f, indent=2, default=str)
    print("data quality report -> results/data_quality_report.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ro-password", help="creates the read-only role text2sql_ro with this password")
    ap.add_argument("--create-ro-role", action="store_true", help="(flag kept for readability; needs --ro-password)")
    ap.add_argument("--dry-run", action="store_true", help="clean + report only, do not touch the database")
    a = ap.parse_args()
    if a.dry_run:
        _, rep = clean_all()
        print(json.dumps(rep, indent=2, default=str)); return
    if not config.DATABASE_URL_ADMIN:
        raise SystemExit("Set DATABASE_URL_ADMIN in .env")
    load(config.DATABASE_URL_ADMIN, a.ro_password if a.create_ro_role or a.ro_password else None)


if __name__ == "__main__":
    main()
