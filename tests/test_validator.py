from src.validator import apply_row_limit, tables_used, validate_sql

OK = [
    "SELECT COUNT(*) FROM orders;",
    "select * from orders where order_status = 'delivered'",
    "WITH a AS (SELECT 1 AS x) SELECT * FROM a",
    "SELECT order_id FROM orders WHERE order_status = 'drop table x'",      # keyword only inside a literal
    "SELECT review_comment_title FROM order_reviews LIMIT 3",                # 'comment' inside identifier
    "SELECT EXTRACT(YEAR FROM order_purchase_timestamp) FROM orders -- trailing comment",
    "SELECT 1 /* block; comment */",
]
BAD = [
    "DROP TABLE orders",
    "SELECT 1; DROP TABLE orders",
    "SELECT * FROM orders; SELECT * FROM customers",
    "DELETE FROM orders",
    "UPDATE orders SET order_status='x'",
    "INSERT INTO orders VALUES (1)",
    "SELECT * INTO newtab FROM orders",
    "WITH d AS (DELETE FROM orders RETURNING *) SELECT * FROM d",
    "SELECT pg_sleep(10)",
    "SELECT * FROM pg_shadow",
    "SELECT * FROM information_schema.tables",
    "SELECT current_setting('server_version')",
    "COPY orders TO '/tmp/x'",
    "CREATE TABLE t AS SELECT 1",
    "EXPLAIN ANALYZE SELECT 1",
    "",
    "   ;  ",
    "SELECT 1 /* hide */; DROP TABLE orders",
    "-- just a comment",
]


def test_valid_queries_pass():
    for q in OK:
        assert validate_sql(q).ok, q


def test_bad_queries_blocked():
    for q in BAD:
        assert not validate_sql(q).ok, q


def test_trailing_semicolon_removed():
    assert validate_sql("SELECT 1;;").sql == "SELECT 1"


def test_row_limit_wrapper():
    w = apply_row_limit("SELECT 1", 100)
    assert w.strip().endswith("LIMIT 100") and "SELECT 1" in w


def test_tables_used():
    sql = "SELECT * FROM orders o JOIN order_items oi ON oi.order_id=o.order_id"
    assert tables_used(sql) == {"orders", "order_items"}
