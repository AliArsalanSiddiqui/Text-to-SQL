# Dataset instructions

1. Create a free Kaggle account and open https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
2. Download and unzip. Copy these 9 CSVs into `data/raw/` (folder is git-ignored):
   `olist_customers_dataset.csv`, `olist_geolocation_dataset.csv`, `olist_order_items_dataset.csv`,
   `olist_order_payments_dataset.csv`, `olist_order_reviews_dataset.csv`, `olist_orders_dataset.csv`,
   `olist_products_dataset.csv`, `olist_sellers_dataset.csv`, `product_category_name_translation.csv`
3. Preview the cleaning without a database: `python -m src.load_data --dry-run`
4. Load into PostgreSQL: `python -m src.load_data --ro-password 'Your-Strong-Pass-1'`
