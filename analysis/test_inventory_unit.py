import pandas as pd

from analysis.inventory import (
    detect_low_stock,
    detect_stockouts,
    detect_dead_stock,
    recommend_reorders,
)


products = pd.DataFrame({
    "product_id": [1, 2, 3, 4],
    "name": ["Product A", "Product B", "Product C", "Product D"],
    "stock_qty": [0, 3, 50, 5],
    "reorder_level": [5, 5, 10, 5],
})

sales = pd.DataFrame({
    "product_id": [2, 3, 4],
    "date": pd.to_datetime([
        "2026-12-10",
        "2026-12-12",
        "2026-10-01",
    ]),
    "quantity": [2, 5, 10],
})


# Stockout test
stockouts = detect_stockouts(products)
assert stockouts["product_id"].tolist() == [1]


# Low-stock test
low_stock = detect_low_stock(products)
assert set(low_stock["product_id"]) == {1, 2, 4}


# Dead-stock test
dead_stock = detect_dead_stock(
    products,
    sales,
    days=30,
    reference_date="2026-12-14",
)

assert set(dead_stock["product_id"]) == {1, 4}


# Reorder test
reorders = recommend_reorders(
    products,
    sales,
    coverage_days=14,
)

assert (reorders["reorder_quantity"] > 0).all()

print("Stockout unit test: PASSED")
print("Low-stock unit test: PASSED")
print("Dead-stock unit test: PASSED")
print("Reorder unit test: PASSED")
print("\nALL INVENTORY UNIT TESTS PASSED")