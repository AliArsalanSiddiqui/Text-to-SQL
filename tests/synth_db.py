"""Tiny synthetic Olist-like SQLite database + a PostgreSQL->SQLite SQL shim.

Used only for tests: it lets us run every gold query for syntax/logic sanity checks
without PostgreSQL. (Final verification must still be done on the real PostgreSQL data:
`python -m evaluation.verify_gold`.)
"""
import random
import re
import sqlite3
from datetime import datetime, timedelta

SCHEMA = """
CREATE TABLE customers(customer_id TEXT PRIMARY KEY, customer_unique_id TEXT, customer_zip_code_prefix INT, customer_city TEXT, customer_state TEXT);
CREATE TABLE orders(order_id TEXT PRIMARY KEY, customer_id TEXT, order_status TEXT, order_purchase_timestamp TEXT, order_approved_at TEXT,
  order_delivered_carrier_date TEXT, order_delivered_customer_date TEXT, order_estimated_delivery_date TEXT);
CREATE TABLE order_items(order_id TEXT, order_item_id INT, product_id TEXT, seller_id TEXT, shipping_limit_date TEXT, price REAL, freight_value REAL);
CREATE TABLE order_payments(order_id TEXT, payment_sequential INT, payment_type TEXT, payment_installments INT, payment_value REAL);
CREATE TABLE order_reviews(review_id TEXT, order_id TEXT, review_score INT, review_comment_title TEXT, review_comment_message TEXT, review_creation_date TEXT, review_answer_timestamp TEXT);
CREATE TABLE products(product_id TEXT PRIMARY KEY, product_category_name TEXT, product_name_length INT, product_description_length INT, product_photos_qty INT,
  product_weight_g INT, product_length_cm INT, product_height_cm INT, product_width_cm INT);
CREATE TABLE sellers(seller_id TEXT PRIMARY KEY, seller_zip_code_prefix INT, seller_city TEXT, seller_state TEXT);
CREATE TABLE product_category_name_translation(product_category_name TEXT, product_category_name_english TEXT);
CREATE TABLE geolocation(geolocation_zip_code_prefix INT PRIMARY KEY, geolocation_lat REAL, geolocation_lng REAL, geolocation_city TEXT, geolocation_state TEXT);
"""


def build(seed: int = 7) -> sqlite3.Connection:
    rnd = random.Random(seed)
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    states, cities = ["SP", "RJ", "MG", "RS", "PR"], ["sao paulo", "rio", "bh", "poa", "curitiba"]
    cats = [("beleza_saude", "health_beauty"), ("esporte_lazer", "sports_leisure"), ("moveis", "furniture"), ("games", "games")]
    db.executemany("INSERT INTO product_category_name_translation VALUES (?,?)", cats)
    for i in range(30):
        cat = None if i % 9 == 0 else rnd.choice(cats)[0]
        db.execute("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?)",
                   (f"p{i}", cat, 40, 300, 2, rnd.choice([300, 800, 6000]), 20, 10, 15))
    for i in range(8):
        s = rnd.randrange(5)
        db.execute("INSERT INTO sellers VALUES (?,?,?,?)", (f"s{i}", 1000 + i, cities[s], states[s]))
    for z in range(5):
        db.execute("INSERT INTO geolocation VALUES (?,?,?,?,?)", (1000 + z, -23.0, -46.0, cities[z], states[z]))
    for i in range(150):
        s = rnd.randrange(5)
        db.execute("INSERT INTO customers VALUES (?,?,?,?,?)", (f"c{i}", f"u{i % 110}", 1000 + s, cities[s], states[s]))
    base = datetime(2017, 1, 1)
    for i in range(300):
        st = rnd.choices(["delivered", "canceled", "shipped", "processing"], [90, 4, 4, 2])[0]
        p = base + timedelta(days=rnd.randrange(0, 600), hours=rnd.randrange(24))
        est = p + timedelta(days=rnd.randrange(10, 30))
        deliv = (p + timedelta(days=rnd.randrange(5, 40))) if st == "delivered" else None
        fmt = lambda d: d.strftime("%Y-%m-%d %H:%M:%S") if d else None
        db.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)",
                   (f"o{i}", f"c{i % 150}", st, fmt(p), fmt(p + timedelta(hours=2)), fmt(p + timedelta(days=2)), fmt(deliv), fmt(est)))
        total = 0.0
        sellers = rnd.sample(range(8), rnd.choice([1, 1, 1, 2]))
        for k in range(rnd.choice([1, 1, 2, 3])):
            price, fr = rnd.choice([20, 50, 120, 400, 900]) + 0.5, rnd.choice([8.0, 15.5, 30.0])
            total += price + fr
            db.execute("INSERT INTO order_items VALUES (?,?,?,?,?,?,?)",
                       (f"o{i}", k + 1, f"p{rnd.randrange(30)}", f"s{rnd.choice(sellers)}", fmt(p), price, fr))
        for k in range(rnd.choice([1, 1, 2])):
            db.execute("INSERT INTO order_payments VALUES (?,?,?,?,?)",
                       (f"o{i}", k + 1, rnd.choice(["credit_card", "boleto", "voucher", "debit_card"]),
                        rnd.choice([1, 1, 3, 10, 12]), round(total / (k + 1) + rnd.choice([0, 0, 5]), 2)))
        if rnd.random() < 0.9:
            db.execute("INSERT INTO order_reviews VALUES (?,?,?,?,?,?,?)",
                       (f"r{i}", f"o{i}", rnd.choice([1, 2, 3, 4, 5, 5, 5]), None,
                        rnd.choice([None, "bom"]), fmt(p), fmt(p)))
    db.commit()
    return db


# ---------- PostgreSQL -> SQLite shim (restricted idioms only) ----------
def pg_to_sqlite(sql: str) -> str:
    s = re.sub(r"EXTRACT\(EPOCH FROM \(([\w\.]+) - ([\w\.]+)\)\)\s*/\s*86400\.0",
               r"(julianday(\1) - julianday(\2))", sql, flags=re.I)
    s = re.sub(r"EXTRACT\(YEAR FROM ([\w\.]+)\)", r"CAST(strftime('%Y', \1) AS INTEGER)", s, flags=re.I)
    s = re.sub(r"EXTRACT\(MONTH FROM ([\w\.]+)\)", r"CAST(strftime('%m', \1) AS INTEGER)", s, flags=re.I)
    s = re.sub(r"TO_CHAR\(([\w\.]+),\s*'YYYY-MM'\)", r"strftime('%Y-%m', \1)", s, flags=re.I)
    s = re.sub(r"DATE_TRUNC\('month',\s*([\w\.]+)\)", r"strftime('%Y-%m-01', \1)", s, flags=re.I)
    return s
