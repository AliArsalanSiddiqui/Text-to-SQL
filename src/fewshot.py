"""Few-shot examples (Roman Urdu question -> SQL).

IMPORTANT: none of these questions may appear in the evaluation set
(tests/test_leakage.py enforces this).
"""

FEW_SHOT_EXAMPLES = [
    {
        "question": "Kitne products ka weight 5000 gram se zyada hai?",
        "sql": "SELECT COUNT(*) AS heavy_products\nFROM products\nWHERE product_weight_g > 5000;",
    },
    {
        "question": "Top 5 seller cities batao jahan sab se zyada sellers hain.",
        "sql": "SELECT seller_city, COUNT(*) AS seller_count\nFROM sellers\nGROUP BY seller_city\nORDER BY seller_count DESC\nLIMIT 5;",
    },
    {
        "question": "Sab se zyada items bechne wali top 3 categories English naam ke saath batao.",
        "sql": ("SELECT t.product_category_name_english AS category, COUNT(*) AS items_sold\n"
                "FROM order_items oi\n"
                "JOIN products p ON p.product_id = oi.product_id\n"
                "JOIN product_category_name_translation t ON t.product_category_name = p.product_category_name\n"
                "GROUP BY t.product_category_name_english\nORDER BY items_sold DESC\nLIMIT 3;"),
    },
    {
        "question": "2017 ke har mahine (1 se 12) mein kitne orders approve hue?",
        "sql": ("SELECT EXTRACT(MONTH FROM order_approved_at) AS month, COUNT(*) AS approved_orders\n"
                "FROM orders\nWHERE EXTRACT(YEAR FROM order_approved_at) = 2017\n"
                "GROUP BY 1\nORDER BY 1;"),
    },
    {
        "question": "Har customer state mein kitne percent orders cancel hue?",
        "sql": ("SELECT c.customer_state,\n"
                "       100.0 * COUNT(*) FILTER (WHERE o.order_status = 'canceled') / COUNT(*) AS canceled_pct\n"
                "FROM orders o\nJOIN customers c ON c.customer_id = o.customer_id\n"
                "GROUP BY c.customer_state\nORDER BY canceled_pct DESC;"),
    },
    {
        "question": "Customers ke email address kya hain?",
        "sql": "UNANSWERABLE: Database mein customers ka email address maujood nahi hai.",
    },
]
