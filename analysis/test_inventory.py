
"""Tests for inventory intelligence."""

import pandas as pd

from core.data import get_data_end, get_products, get_sales

from analysis.inventory import (
    detect_low_stock,
    detect_stockouts,
    detect_dead_stock,
    recommend_reorders,
)


# Load sample data
end_date = get_data_end()
start_date = end_date - pd.Timedelta(days=59)

products = get_products()
sales = get_sales(start_date, end_date)

print("\n========================================")
print("       INVENTORY INTELLIGENCE TEST")
print("========================================")


# 1. Low stock
low_stock = detect_low_stock(products)

print("\n--- LOW STOCK PRODUCTS ---")
if low_stock.empty:
    print("No low-stock products.")
else:
    print(
        low_stock[
            ["product_id", "name", "stock_qty", "reorder_level", "stock_status"]
        ].to_string(index=False)
    )


# 2. Stockouts
stockouts = detect_stockouts(products)

print("\n--- STOCKOUT PRODUCTS ---")
if stockouts.empty:
    print("No stockouts.")
else:
    print(
        stockouts[
            ["product_id", "name", "stock_qty", "stock_status"]
        ].to_string(index=False)
    )


# 3. Dead stock
dead_stock = detect_dead_stock(
    products=products,
    sales=sales,
    days=60,
    reference_date=end_date,
)

print("\n--- DEAD STOCK PRODUCTS ---")
if dead_stock.empty:
    print("No dead stock.")
else:
    print(
        dead_stock[
            ["product_id", "name", "stock_qty", "days_without_sales"]
        ].to_string(index=False)
    )


# 4. Reorder recommendations
reorders = recommend_reorders(
    products=products,
    daily_sales=sales,
    coverage_days=14,
)

print("\n--- REORDER RECOMMENDATIONS ---")
if reorders.empty:
    print("No reorder recommendations.")
else:
    print(
        reorders[
            [
                "product_id",
                "name",
                "stock_qty",
                "average_daily_sales",
                "target_stock",
                "reorder_quantity",
            ]
        ].to_string(index=False)
    )


# 5. Validation
print("\n--- VALIDATION ---")

assert (low_stock["stock_qty"] <= low_stock["reorder_level"]).all()
assert (stockouts["stock_qty"] <= 0).all()
assert (reorders["reorder_quantity"] > 0).all()

print("Low-stock validation: PASSED")
print("Stockout validation: PASSED")
print("Reorder validation: PASSED")

print("\n========================================")
print("       INVENTORY TEST COMPLETED")
print("========================================")
