"""Hand-written documentation of the Olist schema (used from config C3 onwards).

These descriptions encode knowledge that is NOT visible from column names/types alone:
allowed values, nullability, grain of each table and traps that cause wrong SQL.
"""

TABLE_DESCRIPTIONS = {
    "customers": "One row per customer_id. NOTE: customer_id is created per order; the same real person can have several customer_id values but ONE customer_unique_id.",
    "orders": "One row per order (~99k). Central table; links to customers, items, payments and reviews through order_id.",
    "order_items": "One row per item line inside an order (an order can have many rows). Holds price and freight per item.",
    "order_payments": "One row per payment instalment/method used for an order (an order can have several rows).",
    "order_reviews": "Customer reviews. An order can have more than one review (rare); not every order has one.",
    "products": "One row per product (~33k).",
    "sellers": "One row per seller (~3k).",
    "product_category_name_translation": "Maps Portuguese product_category_name to an English name.",
    "geolocation": "One row per zip-code prefix (deduplicated: mean lat/lng, most frequent city/state).",
}

COLUMN_DESCRIPTIONS = {
    "customers": {
        "customer_id": "Key used by orders.customer_id. Unique per order, NOT per person.",
        "customer_unique_id": "Identifies a real customer across orders. Use COUNT(DISTINCT customer_unique_id) for 'number of customers'.",
        "customer_zip_code_prefix": "First 5 digits of customer zip code.",
        "customer_city": "City name, lowercase Portuguese, often without accents.",
        "customer_state": "2-letter Brazilian state code, e.g. 'SP', 'RJ', 'MG'.",
    },
    "orders": {
        "order_id": "Primary key.",
        "customer_id": "FK to customers.customer_id.",
        "order_status": "One of: delivered, shipped, canceled, unavailable, invoiced, processing, created, approved. (~97% are 'delivered').",
        "order_purchase_timestamp": "When the order was placed. Use this for 'orders in a month/year'. Data spans 2016-09 to 2018-10 (almost all 2017-2018).",
        "order_approved_at": "Payment approval time. May be NULL.",
        "order_delivered_carrier_date": "Handed to logistics partner. May be NULL.",
        "order_delivered_customer_date": "Actual delivery to the customer. NULL when not delivered (and for a few delivered orders).",
        "order_estimated_delivery_date": "Delivery date promised to the customer. Late delivery = order_delivered_customer_date > order_estimated_delivery_date.",
    },
    "order_items": {
        "order_id": "FK to orders.",
        "order_item_id": "Sequential number of the item inside the order (1, 2, 3 ...). Each row is one item unit.",
        "product_id": "FK to products.",
        "seller_id": "FK to sellers.",
        "shipping_limit_date": "Seller deadline to hand the item to the carrier.",
        "price": "Item price in Brazilian Real (BRL), EXCLUDING freight. Revenue/sales = SUM(price).",
        "freight_value": "Shipping cost of this item in BRL.",
    },
    "order_payments": {
        "order_id": "FK to orders.",
        "payment_sequential": "1, 2, ... when the customer used several payment methods for one order.",
        "payment_type": "One of: credit_card, boleto, voucher, debit_card, not_defined.",
        "payment_installments": "Number of instalments chosen (>=1 normally).",
        "payment_value": "Amount paid in BRL (includes freight; vouchers included).",
    },
    "order_reviews": {
        "review_id": "Review identifier.",
        "order_id": "FK to orders.",
        "review_score": "Integer 1 (worst) to 5 (best).",
        "review_comment_title": "Optional title, mostly NULL, Portuguese.",
        "review_comment_message": "Optional free-text comment in Portuguese, often NULL.",
        "review_creation_date": "When the satisfaction survey was sent.",
        "review_answer_timestamp": "When the customer answered.",
    },
    "products": {
        "product_id": "Primary key.",
        "product_category_name": "Category in PORTUGUESE (e.g. 'beleza_saude'). NULL for ~600 products. Join product_category_name_translation for English.",
        "product_name_length": "Number of characters in the product name.",
        "product_description_length": "Number of characters in the description.",
        "product_photos_qty": "Number of photos.",
        "product_weight_g": "Weight in grams.",
        "product_length_cm": "Length in cm.",
        "product_height_cm": "Height in cm.",
        "product_width_cm": "Width in cm.",
    },
    "sellers": {
        "seller_id": "Primary key.",
        "seller_zip_code_prefix": "First 5 digits of seller zip code.",
        "seller_city": "City, lowercase Portuguese.",
        "seller_state": "2-letter Brazilian state code.",
    },
    "product_category_name_translation": {
        "product_category_name": "Portuguese category name (key).",
        "product_category_name_english": "English category name.",
    },
    "geolocation": {
        "geolocation_zip_code_prefix": "Primary key (zip prefix).",
        "geolocation_lat": "Mean latitude for the prefix.",
        "geolocation_lng": "Mean longitude for the prefix.",
        "geolocation_city": "Most frequent city name for the prefix.",
        "geolocation_state": "Most frequent state code for the prefix.",
    },
}

BUSINESS_RULES = [
    "Currency is Brazilian Real (BRL). Revenue / sales / bikri = SUM(order_items.price); add freight_value only if 'freight/shipping included' is asked.",
    "English category names: JOIN products p ON p.product_id = oi.product_id JOIN product_category_name_translation t ON t.product_category_name = p.product_category_name and use t.product_category_name_english.",
    "FAN-OUT TRAP: an order has many item rows, many payment rows and sometimes many reviews. Never JOIN order_items with order_payments (or order_reviews) and then SUM/COUNT; aggregate each table in its own subquery/CTE first, then join on order_id.",
    "'Number of customers/people' means COUNT(DISTINCT customer_unique_id); customer_id is per order.",
    "Delivery time (days) = EXTRACT(EPOCH FROM (order_delivered_customer_date - order_purchase_timestamp)) / 86400.0; only meaningful when order_delivered_customer_date IS NOT NULL.",
    "Timestamps have no time zone. Use EXTRACT(YEAR/MONTH FROM ...), DATE_TRUNC('month', ...) or TO_CHAR(..., 'YYYY-MM') for time grouping (PostgreSQL syntax).",
    "For percentages in PostgreSQL multiply by 100.0 (not 100) to avoid integer division.",
    "The database contains NO information about: profit/cost, customer age/gender/email/phone, seller contact details, weather, stock levels, marketing. Such questions are UNANSWERABLE.",
]
