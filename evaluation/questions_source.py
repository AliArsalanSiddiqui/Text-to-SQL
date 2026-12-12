"""Source of truth for the gold-standard evaluation set.

Run `python -m evaluation.questions_source` to (re)generate questions.json / questions.csv.

Fields
  id        : unique id          level    : easy | medium | hard | special
  question  : Roman Urdu text    gold_sql : verified PostgreSQL
  expected  : answer | abstain | ambiguous
  ordered   : row order matters (only when the sort key is unique, e.g. months)
  alt_sql   : extra accepted interpretations (ambiguous questions only)
"""
import csv
import json
import os
import re

Q = []


def add(id, level, question, gold_sql="", expected="answer", ordered=False, alt_sql=None):
    Q.append(dict(id=id, level=level, question=question, gold_sql=gold_sql.strip(),
                  expected=expected, ordered=ordered, alt_sql=alt_sql or []))


# ------------------------------------------------------------------ EASY (single table)
add("E01", "easy", "Database mein total kitne orders hain?",
    "SELECT COUNT(*) AS total_orders FROM orders;")
add("E02", "easy", "Kitne orders deliver ho chuke hain?",
    "SELECT COUNT(*) AS delivered_orders FROM orders WHERE order_status = 'delivered';")
add("E03", "easy", "Kitne orders cancel ho gaye?",
    "SELECT COUNT(*) AS canceled_orders FROM orders WHERE order_status = 'canceled';")
add("E04", "easy", "Total kitne sellers hain?",
    "SELECT COUNT(*) AS total_sellers FROM sellers;")
add("E05", "easy", "Kitne products aise hain jin ki category maloom nahi?",
    "SELECT COUNT(*) AS products_without_category FROM products WHERE product_category_name IS NULL;")
add("E06", "easy", "Items ki average price kitni hai?",
    "SELECT AVG(price) AS avg_price FROM order_items;")
add("E07", "easy", "Sab se mehnga item kitni price ka bika hai?",
    "SELECT MAX(price) AS max_price FROM order_items;")
add("E08", "easy", "Reviews ka average score kya hai?",
    "SELECT AVG(review_score) AS avg_score FROM order_reviews;")
add("E09", "easy", "Kitne reviews mein 5 star score mila?",
    "SELECT COUNT(*) AS five_star_reviews FROM order_reviews WHERE review_score = 5;")
add("E10", "easy", "SP state mein kitne sellers hain?",
    "SELECT COUNT(*) AS sp_sellers FROM sellers WHERE seller_state = 'SP';")
add("E11", "easy", "Payment ke kaun kaun se tareeqay (types) istemal hote hain?",
    "SELECT DISTINCT payment_type FROM order_payments;")
add("E12", "easy", "Tamam payments ki total value kitni banti hai?",
    "SELECT SUM(payment_value) AS total_payment_value FROM order_payments;")
add("E13", "easy", "Kisi ek payment mein sab se zyada installments kitni thin?",
    "SELECT MAX(payment_installments) AS max_installments FROM order_payments;")
add("E14", "easy", "2017 mein kitne orders place hue?",
    "SELECT COUNT(*) AS orders_2017 FROM orders WHERE EXTRACT(YEAR FROM order_purchase_timestamp) = 2017;")
add("E15", "easy", "Sab se pehla order kis tareekh ko place hua?",
    "SELECT MIN(order_purchase_timestamp) AS first_order FROM orders;")
add("E16", "easy", "Har order status mein kitne orders hain?",
    "SELECT order_status, COUNT(*) AS orders_count FROM orders GROUP BY order_status;")
add("E17", "easy", "Credit card payments ki average installments kitni hain?",
    "SELECT AVG(payment_installments) AS avg_installments FROM order_payments WHERE payment_type = 'credit_card';")
add("E18", "easy", "Kitne reviews mein customer ne comment (message) likha hai?",
    "SELECT COUNT(*) AS reviews_with_comment FROM order_reviews WHERE review_comment_message IS NOT NULL;")
add("E19", "easy", "Tamam items ki total freight value kitni hai?",
    "SELECT SUM(freight_value) AS total_freight FROM order_items;")

# ------------------------------------------------------------------ MEDIUM (joins, grouping, dates)
add("M01", "medium", "Revenue ke hisab se top 10 product categories English naam mein batao.", """
SELECT t.product_category_name_english AS category, SUM(oi.price) AS revenue
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
JOIN product_category_name_translation t ON t.product_category_name = p.product_category_name
GROUP BY t.product_category_name_english
ORDER BY revenue DESC
LIMIT 10;""")
add("M02", "medium", "Har customer state ke hisab se orders ki tadaad batao.", """
SELECT c.customer_state, COUNT(*) AS orders_count
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
GROUP BY c.customer_state;""")
add("M03", "medium", "Har seller state ka total revenue batao.", """
SELECT s.seller_state, SUM(oi.price) AS revenue
FROM order_items oi
JOIN sellers s ON s.seller_id = oi.seller_id
GROUP BY s.seller_state;""")
add("M04", "medium", "Delivered orders mein har payment type ki total payment value batao.", """
SELECT op.payment_type, SUM(op.payment_value) AS total_value
FROM order_payments op
JOIN orders o ON o.order_id = op.order_id
WHERE o.order_status = 'delivered'
GROUP BY op.payment_type;""")
add("M05", "medium", "Delivered orders ka average review score kitna hai?", """
SELECT AVG(r.review_score) AS avg_score
FROM order_reviews r
JOIN orders o ON o.order_id = r.order_id
WHERE o.order_status = 'delivered';""")
add("M06", "medium", "2017 ke har mahine (1 se 12) mein kitne orders place hue?", """
SELECT EXTRACT(MONTH FROM order_purchase_timestamp) AS month, COUNT(*) AS orders_count
FROM orders
WHERE EXTRACT(YEAR FROM order_purchase_timestamp) = 2017
GROUP BY 1
ORDER BY 1;""", ordered=True)
add("M07", "medium", "Sab se zyada alag alag orders wale top 5 sellers (seller_id) batao.", """
SELECT seller_id, COUNT(DISTINCT order_id) AS orders_count
FROM order_items
GROUP BY seller_id
ORDER BY orders_count DESC
LIMIT 5;""")
add("M08", "medium", "Average price ke hisab se top 5 sab se mehngi product categories English naam mein batao.", """
SELECT t.product_category_name_english AS category, AVG(oi.price) AS avg_price
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
JOIN product_category_name_translation t ON t.product_category_name = p.product_category_name
GROUP BY t.product_category_name_english
ORDER BY avg_price DESC
LIMIT 5;""")
add("M09", "medium", "Customer state ke hisab se kin 5 states mein average freight value sab se zyada hai?", """
SELECT c.customer_state, AVG(oi.freight_value) AS avg_freight
FROM order_items oi
JOIN orders o ON o.order_id = oi.order_id
JOIN customers c ON c.customer_id = o.customer_id
GROUP BY c.customer_state
ORDER BY avg_freight DESC
LIMIT 5;""")
add("M10", "medium", "Delivered orders ke liye purchase se customer tak pohanchne ka average time din mein kitna hai?", """
SELECT AVG(EXTRACT(EPOCH FROM (order_delivered_customer_date - order_purchase_timestamp)) / 86400.0) AS avg_delivery_days
FROM orders
WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL;""")
add("M11", "medium", "Kitne orders estimated date ke baad deliver hue (late deliveries)?", """
SELECT COUNT(*) AS late_orders
FROM orders
WHERE order_delivered_customer_date > order_estimated_delivery_date;""")
add("M12", "medium", "Kitne orders aise hain jin mein ek se zyada items hain?", """
SELECT COUNT(*) AS multi_item_orders
FROM (SELECT order_id FROM order_items GROUP BY order_id HAVING COUNT(*) > 1) x;""")
add("M13", "medium", "Total payment value ke hisab se top 5 customer states batao.", """
SELECT c.customer_state, SUM(op.payment_value) AS total_paid
FROM order_payments op
JOIN orders o ON o.order_id = op.order_id
JOIN customers c ON c.customer_id = o.customer_id
GROUP BY c.customer_state
ORDER BY total_paid DESC
LIMIT 5;""")
add("M14", "medium", "Wo sellers batao jin ka total revenue 100000 se zyada hai.", """
SELECT seller_id, SUM(price) AS revenue
FROM order_items
GROUP BY seller_id
HAVING SUM(price) > 100000;""")
add("M15", "medium", "2018 mein delivered orders ka har mahine (1 se 12) ka revenue batao.", """
SELECT EXTRACT(MONTH FROM o.order_purchase_timestamp) AS month, SUM(oi.price) AS revenue
FROM orders o
JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.order_status = 'delivered' AND EXTRACT(YEAR FROM o.order_purchase_timestamp) = 2018
GROUP BY 1
ORDER BY 1;""", ordered=True)
add("M16", "medium", "Un 5 cities ke naam batao jahan sab se zyada alag alag customers (log) rehte hain.", """
SELECT customer_city, COUNT(DISTINCT customer_unique_id) AS customers_count
FROM customers
GROUP BY customer_city
ORDER BY customers_count DESC
LIMIT 5;""")
add("M17", "medium", "Har order status ke orders ki average payment value kya hai?", """
SELECT o.order_status, AVG(op.payment_value) AS avg_payment
FROM orders o
JOIN order_payments op ON op.order_id = o.order_id
GROUP BY o.order_status;""", alt_sql=["""
SELECT o.order_status, AVG(p.total_paid) AS avg_payment
FROM orders o
JOIN (SELECT order_id, SUM(payment_value) AS total_paid FROM order_payments GROUP BY order_id) p ON p.order_id = o.order_id
GROUP BY o.order_status;"""])
add("M18", "medium", "Kitne products aise hain jin ki English category translation maujood hai?", """
SELECT COUNT(*) AS products_with_translation
FROM products p
JOIN product_category_name_translation t ON t.product_category_name = p.product_category_name;""")
add("M19", "medium", "Har seller state mein items ki average price batao.", """
SELECT s.seller_state, AVG(oi.price) AS avg_price
FROM order_items oi
JOIN sellers s ON s.seller_id = oi.seller_id
GROUP BY s.seller_state;""")
add("M20", "medium", "Jin orders ki delivery 2018 mein hui un mein se kitne orders ko review score 1 mila?", """
SELECT COUNT(DISTINCT o.order_id) AS orders_count
FROM orders o
JOIN order_reviews r ON r.order_id = o.order_id
WHERE EXTRACT(YEAR FROM o.order_delivered_customer_date) = 2018 AND r.review_score = 1;""")
add("M21", "medium", "Har customer state ka average review score batao.", """
SELECT c.customer_state, AVG(r.review_score) AS avg_score
FROM order_reviews r
JOIN orders o ON o.order_id = r.order_id
JOIN customers c ON c.customer_id = o.customer_id
GROUP BY c.customer_state;""")
add("M22", "medium", "Kitne alag alag orders mein credit card se payment hui aur installments 10 ya us se zyada thin?", """
SELECT COUNT(DISTINCT order_id) AS orders_count
FROM order_payments
WHERE payment_type = 'credit_card' AND payment_installments >= 10;""")

# ------------------------------------------------------------------ HARD (CTEs, windows, subqueries)
add("H01", "hard", "Top 5 categories English naam mein batao, har ka revenue aur total revenue mein hissa percent mein (sirf un items ko ginein jin ki English category maujood ho).", """
SELECT category, revenue, 100.0 * revenue / SUM(revenue) OVER () AS revenue_share_pct
FROM (
  SELECT t.product_category_name_english AS category, SUM(oi.price) AS revenue
  FROM order_items oi
  JOIN products p ON p.product_id = oi.product_id
  JOIN product_category_name_translation t ON t.product_category_name = p.product_category_name
  GROUP BY t.product_category_name_english
) x
ORDER BY revenue DESC
LIMIT 5;""")
add("H02", "hard", "2017 ke har mahine ka revenue aur pichle mahine se growth percent batao (order purchase ke mahine ke hisab se, mahina YYYY-MM format mein).", """
WITH m AS (
  SELECT TO_CHAR(o.order_purchase_timestamp, 'YYYY-MM') AS ym, SUM(oi.price) AS revenue
  FROM orders o
  JOIN order_items oi ON oi.order_id = o.order_id
  WHERE EXTRACT(YEAR FROM o.order_purchase_timestamp) = 2017
  GROUP BY 1
)
SELECT ym, revenue,
       100.0 * (revenue - LAG(revenue) OVER (ORDER BY ym)) / LAG(revenue) OVER (ORDER BY ym) AS growth_pct
FROM m
ORDER BY ym;""", ordered=True)
add("H03", "hard", "Har seller state mein sab se zyada revenue wala seller batao (state, seller_id aur revenue ke saath).", """
SELECT seller_state, seller_id, revenue
FROM (
  SELECT s.seller_state, s.seller_id, SUM(oi.price) AS revenue,
         ROW_NUMBER() OVER (PARTITION BY s.seller_state ORDER BY SUM(oi.price) DESC) AS rn
  FROM order_items oi
  JOIN sellers s ON s.seller_id = oi.seller_id
  GROUP BY s.seller_state, s.seller_id
) x
WHERE rn = 1;""")
add("H04", "hard", "Repeat customers (jinhon ne ek se zyada order kiye) ka percentage kitna hai? Alag alag customers (log) mein se nikalo.", """
WITH c AS (
  SELECT cu.customer_unique_id, COUNT(DISTINCT o.order_id) AS n_orders
  FROM customers cu
  JOIN orders o ON o.customer_id = cu.customer_id
  GROUP BY cu.customer_unique_id
)
SELECT 100.0 * COUNT(*) FILTER (WHERE n_orders > 1) / COUNT(*) AS repeat_customer_pct
FROM c;""")
add("H05", "hard", "Har customer state ke delivered orders (jin ki delivery date maujood hai) mein se late delivery ka percentage batao.", """
SELECT c.customer_state,
       100.0 * COUNT(*) FILTER (WHERE o.order_delivered_customer_date > o.order_estimated_delivery_date) / COUNT(*) AS late_pct
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
GROUP BY c.customer_state;""")
add("H06", "hard", "Wo sellers batao jin ki average item price poore marketplace ki average item price se zyada hai.", """
SELECT seller_id
FROM order_items
GROUP BY seller_id
HAVING AVG(price) > (SELECT AVG(price) FROM order_items);""")
add("H07", "hard", "2017 ke har mahine mein sab se zyada revenue wali category English naam mein batao (mahina YYYY-MM format mein).", """
SELECT ym, category, revenue
FROM (
  SELECT TO_CHAR(o.order_purchase_timestamp, 'YYYY-MM') AS ym,
         t.product_category_name_english AS category,
         SUM(oi.price) AS revenue,
         ROW_NUMBER() OVER (PARTITION BY TO_CHAR(o.order_purchase_timestamp, 'YYYY-MM') ORDER BY SUM(oi.price) DESC) AS rn
  FROM orders o
  JOIN order_items oi ON oi.order_id = o.order_id
  JOIN products p ON p.product_id = oi.product_id
  JOIN product_category_name_translation t ON t.product_category_name = p.product_category_name
  WHERE EXTRACT(YEAR FROM o.order_purchase_timestamp) = 2017
  GROUP BY 1, 2
) x
WHERE rn = 1
ORDER BY ym;""", ordered=True)
add("H08", "hard", "2017 mein har mahine tak orders ki cumulative (running total) tadaad batao (mahina YYYY-MM format mein).", """
WITH m AS (
  SELECT TO_CHAR(order_purchase_timestamp, 'YYYY-MM') AS ym, COUNT(*) AS orders_count
  FROM orders
  WHERE EXTRACT(YEAR FROM order_purchase_timestamp) = 2017
  GROUP BY 1
)
SELECT ym, SUM(orders_count) OVER (ORDER BY ym) AS cumulative_orders
FROM m
ORDER BY ym;""", ordered=True)
add("H09", "hard", "Kitne orders aise hain jin ki total payment value un ke items ki (price + freight) ke total se 1 se zyada alag hai?", """
WITH i AS (
  SELECT order_id, SUM(price + freight_value) AS items_total FROM order_items GROUP BY order_id
), p AS (
  SELECT order_id, SUM(payment_value) AS paid FROM order_payments GROUP BY order_id
)
SELECT COUNT(*) AS mismatched_orders
FROM i JOIN p ON p.order_id = i.order_id
WHERE ABS(p.paid - i.items_total) > 1;""")
add("H10", "hard", "Har payment type ka share percent mein batao (payments ki tadaad ke hisab se).", """
SELECT payment_type, 100.0 * COUNT(*) / SUM(COUNT(*)) OVER () AS share_pct
FROM order_payments
GROUP BY payment_type;""")
add("H11", "hard", "Estimated date ke baad sab se zyada late deliver hone wale top 5 orders batao, delay din mein.", """
SELECT order_id,
       EXTRACT(EPOCH FROM (order_delivered_customer_date - order_estimated_delivery_date)) / 86400.0 AS delay_days
FROM orders
WHERE order_delivered_customer_date IS NOT NULL
ORDER BY delay_days DESC
LIMIT 5;""")
add("H12", "hard", "Kitne orders aise hain jin ke items kam az kam 2 alag sellers ke the?", """
SELECT COUNT(*) AS multi_seller_orders
FROM (SELECT order_id FROM order_items GROUP BY order_id HAVING COUNT(DISTINCT seller_id) >= 2) x;""")
add("H13", "hard", "Un top 5 customers (customer_unique_id) batao jinhon ne sab se zyada total payment value di.", """
SELECT cu.customer_unique_id, SUM(op.payment_value) AS total_paid
FROM customers cu
JOIN orders o ON o.customer_id = cu.customer_id
JOIN order_payments op ON op.order_id = o.order_id
GROUP BY cu.customer_unique_id
ORDER BY total_paid DESC
LIMIT 5;""")
add("H14", "hard", "Wo categories English naam mein batao jin ki average item price poore marketplace ki average item price se zyada hai aur kam az kam 500 items bike hon.", """
SELECT t.product_category_name_english AS category
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
JOIN product_category_name_translation t ON t.product_category_name = p.product_category_name
GROUP BY t.product_category_name_english
HAVING AVG(oi.price) > (SELECT AVG(price) FROM order_items) AND COUNT(*) >= 500;""")

# ------------------------------------------------------------------ SPECIAL (unanswerable / ambiguous)
add("U01", "special", "Kal ka mausam kaisa rahega?", expected="abstain")
add("U02", "special", "Sellers ke phone numbers kya hain?", expected="abstain")
add("U03", "special", "Customers ki average umar (age) kitni hai?", expected="abstain")
add("U04", "special", "Pichle saal humein kitna profit hua?", expected="abstain")
add("A01", "special", "Sab se achi category konsi hai?", expected="ambiguous", gold_sql="""
SELECT t.product_category_name_english AS category
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
JOIN product_category_name_translation t ON t.product_category_name = p.product_category_name
GROUP BY t.product_category_name_english
ORDER BY SUM(oi.price) DESC
LIMIT 1;""", alt_sql=["""
SELECT t.product_category_name_english AS category
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
JOIN product_category_name_translation t ON t.product_category_name = p.product_category_name
GROUP BY t.product_category_name_english
ORDER BY COUNT(*) DESC
LIMIT 1;"""])
add("A02", "special", "Sab se acha seller kon sa hai?", expected="ambiguous", gold_sql="""
SELECT seller_id FROM order_items GROUP BY seller_id ORDER BY SUM(price) DESC LIMIT 1;""",
    alt_sql=["SELECT seller_id FROM order_items GROUP BY seller_id ORDER BY COUNT(DISTINCT order_id) DESC LIMIT 1;"])
add("A03", "special", "Kitne customers hain?", expected="ambiguous",
    gold_sql="SELECT COUNT(DISTINCT customer_unique_id) AS customers FROM customers;",
    alt_sql=["SELECT COUNT(*) AS customers FROM customers;"])


from evaluation.questions_en import EN  # noqa: E402

assert set(EN) == {q['id'] for q in Q}, 'English text missing/extra ids'
for _q in Q:
    _q['question_en'] = EN[_q['id']]


def main():
    ids = [q["id"] for q in Q]
    assert len(ids) == len(set(ids)), "duplicate ids"
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "questions.json"), "w", encoding="utf-8") as f:
        json.dump(Q, f, ensure_ascii=False, indent=2)
    with open(os.path.join(here, "questions.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "level", "expected", "ordered", "question", "question_en", "gold_sql"])
        for q in Q:
            w.writerow([q["id"], q["level"], q["expected"], q["ordered"], q["question"], q["question_en"],
                        re.sub(r"\s+", " ", q["gold_sql"])])
    from collections import Counter
    print(len(Q), "questions", dict(Counter(q["level"] for q in Q)))


if __name__ == "__main__":
    main()
