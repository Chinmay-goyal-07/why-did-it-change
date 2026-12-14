"""Generate a synthetic shop dataset that matches core/schema.md.

Run from the project folder:
    py data/generate_sample.py
    py data/generate_sample.py --end 2026-12-08 --seed 42

Writes products.csv, sales.csv, purchases.csv and customers.csv to
data/processed/. All data is made up.

PLANTED CAUSES (so you can check the "why" engine finds them).
Compare the last 30 days with the 30 days before that:
  1. Diwali (8 Nov 2026) boosts the previous period; sales dip afterwards.
  2. Sunflower Oil: supplier cost rises from 118 to 131; selling price unchanged.
  3. Tea 500g: stock-out, so sales fall to zero for several days.
  4. Detergent 1kg: sales volume drops about 45% in the last 30 days.
  5. Notebook A4, Hair Oil 100ml, Sewing Kit: dead stock (no sales for 60+ days).
  6. Wheat Flour 5kg: price cut from 245 to 225 (18 days ago); volume rises 15%.
  7. Toor Dal 1kg: price raised from 155 to 165 (22 days ago); volume falls 10%.
"""

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

DAYS = 180
DEMAND_SCALE = 0.5  # scales all daily demand so revenue looks like a small shop
DIWALI = pd.Timestamp("2026-11-08")

# name, category, supplier, cost, price, base units/day, extras
PRODUCTS = [
    ("Basmati Rice 5kg", "Grocery", "Agro Traders", 380, 450, 6, {}),
    ("Sunflower Oil 1L", "Grocery", "Agro Traders", 118, 145, 9, {"cost_hike": (131, 35)}),
    ("Wheat Flour 5kg", "Grocery", "Agro Traders", 210, 245, 7, {"price_change": (225, 18, 1.15)}),
    ("Sugar 1kg", "Grocery", "Agro Traders", 42, 52, 10, {}),
    ("Toor Dal 1kg", "Grocery", "Agro Traders", 128, 155, 6, {"price_change": (165, 22, 0.9)}),
    ("Tea 500g", "Beverages", "Chai Distributors", 210, 260, 7, {"stockout": True}),
    ("Instant Coffee 100g", "Beverages", "Chai Distributors", 160, 205, 3, {}),
    ("Cold Drink 1L", "Beverages", "Fresh Beverages", 48, 60, 11, {}),
    ("Biscuits Family Pack", "Snacks", "Snack House", 24, 30, 14, {"festival": 0.9}),
    ("Namkeen 400g", "Snacks", "Snack House", 70, 90, 6, {"festival": 1.8}),
    ("Chips 50g", "Snacks", "Snack House", 8, 10, 25, {}),
    ("Chocolate Box", "Snacks", "Snack House", 150, 199, 2, {"festival": 3.0}),
    ("Detergent 1kg", "Household", "CleanCo", 82, 105, 5, {"volume_drop": 0.55}),
    ("Dishwash Liquid 500ml", "Household", "CleanCo", 70, 92, 4, {}),
    ("Floor Cleaner 1L", "Household", "CleanCo", 95, 125, 3, {}),
    ("Soap Pack of 4", "Personal Care", "CareMart", 110, 140, 6, {}),
    ("Shampoo 180ml", "Personal Care", "CareMart", 130, 170, 4, {}),
    ("Toothpaste 150g", "Personal Care", "CareMart", 75, 95, 7, {}),
    ("Milk 1L", "Dairy", "Local Dairy", 52, 60, 30, {"cover": 2, "lead": 1}),
    ("Butter 500g", "Dairy", "Local Dairy", 265, 310, 3, {"cover": 7}),
    ("Paneer 200g", "Dairy", "Local Dairy", 70, 90, 4, {"cover": 3, "lead": 1}),
    ("Gift Box Assorted", "Gifts", "Festive Supplies", 400, 550, 1.5, {"festival": 4.0}),
    ("Diya Pack", "Gifts", "Festive Supplies", 60, 99, 3, {"festival_only": True}),
    ("Notebook A4", "Stationery", "Paper Plus", 28, 40, 2, {"last_sale_days_ago": 70}),
    ("Hair Oil 100ml", "Personal Care", "CareMart", 60, 85, 2, {"last_sale_days_ago": 95}),
    ("Sewing Kit", "Household", "CleanCo", 45, 70, 1, {"last_sale_days_ago": 120}),
]


def demand_multiplier(day, end, extras):
    """Everything that changes how many units are wanted on a given day."""
    m = 1.15 if day.day_of_week >= 5 else 1.0  # weekend
    if day.day <= 5:
        m *= 1.12  # salary-day effect

    run_up = DIWALI - pd.Timedelta(days=17) <= day <= DIWALI
    after = day > DIWALI and day <= DIWALI + pd.Timedelta(days=21)
    f = extras.get("festival")
    if extras.get("festival_only"):
        return m * (3.0 if run_up else 0.0)
    if f is not None:
        if run_up:
            m *= f
        elif after:
            m *= 0.75
    elif run_up:
        m *= 1.1  # general shopping season

    if "volume_drop" in extras and day > end - pd.Timedelta(days=30):
        m *= extras["volume_drop"]
    pc = extras.get("price_change")
    if pc and day >= end - pd.Timedelta(days=pc[1]):
        m *= pc[2]  # demand reacts to the price change
    return m


def generate(end, seed):
    rng = np.random.default_rng(seed)
    start = end - pd.Timedelta(days=DAYS - 1)
    dates = pd.date_range(start, end)

    products, sales, purchases = [], [], []
    sale_id = purchase_id = 1

    # customer pool with a few regulars who buy more often
    n_customers = 250
    weights = 1 / np.arange(1, n_customers + 1) ** 0.7
    weights /= weights.sum()

    for pid, (name, cat, supplier, cost, price, base, ex) in enumerate(PRODUCTS, start=1):
        base = base * DEMAND_SCALE
        cover = ex.get("cover", 14)
        lead = ex.get("lead", 2)
        reorder_level = max(3, math.ceil(base * (lead + 2)))
        order_qty = max(10, math.ceil(base * cover))
        stock = order_qty + reorder_level
        current_cost = cost
        pending = None  # (arrival_date, qty, unit_cost)

        price_new, price_days_ago, _ = ex.get("price_change", (None, None, 1.0))
        price_date = end - pd.Timedelta(days=price_days_ago) if price_days_ago else None
        current_price = price

        hike_cost, hike_days_ago = ex.get("cost_hike", (None, None))
        hike_date = end - pd.Timedelta(days=hike_days_ago) if hike_days_ago else None
        last_sale = (
            end - pd.Timedelta(days=ex["last_sale_days_ago"])
            if "last_sale_days_ago" in ex else None
        )
        # Tea: no restock orders for a stretch, so stock runs out
        block_from = end - pd.Timedelta(days=14)
        block_to = end - pd.Timedelta(days=9)

        for day in dates:
            if hike_date is not None and day >= hike_date:
                current_cost = hike_cost
            if price_date is not None and day >= price_date:
                current_price = price_new
            if ex.get("stockout") and day == block_from:
                stock, pending = 0, None  # the shelf is empty from this day

            if pending and day >= pending[0]:
                _, qty, ucost = pending
                stock += qty
                purchases.append(
                    (purchase_id, day.date(), pid, qty, ucost, supplier)
                )
                purchase_id += 1
                pending = None

            can_sell = last_sale is None or day <= last_sale
            lam = base * demand_multiplier(day, end, ex) if can_sell else 0.0
            demand = int(rng.poisson(lam)) if lam > 0 else 0
            sold = min(demand, stock)
            stock -= sold

            # split into individual bills of 1-4 units
            while sold > 0:
                q = int(min(sold, rng.integers(1, 5)))
                sold -= q
                customer = (
                    int(rng.choice(n_customers, p=weights)) + 1
                    if rng.random() < 0.7 else None
                )
                region = "Home Delivery" if rng.random() < 0.25 else "Walk-in"
                sales.append(
                    (sale_id, day.date(), pid, q, current_price, current_cost, customer, region)
                )
                sale_id += 1

            blocked = ex.get("stockout") and block_from <= day <= block_to
            if pending is None and stock <= reorder_level and not blocked and can_sell:
                arrive = day + pd.Timedelta(days=lead)
                pending = (arrive, order_qty, current_cost)

        products.append(
            (pid, name, cat, supplier, current_cost, current_price, stock, reorder_level)
        )

    products_df = pd.DataFrame(
        products,
        columns=["product_id", "name", "category", "supplier",
                 "cost_price", "selling_price", "stock_qty", "reorder_level"],
    )
    sales_df = pd.DataFrame(
        sales,
        columns=["sale_id", "date", "product_id", "quantity", "unit_price",
                 "unit_cost", "customer_id", "region"],
    )
    sales_df["customer_id"] = sales_df["customer_id"].astype("Int64")
    purchases_df = pd.DataFrame(
        purchases,
        columns=["purchase_id", "date", "product_id", "quantity", "unit_cost", "supplier"],
    )
    first = sales_df.groupby("customer_id")["date"].min().reset_index()
    customers_df = pd.DataFrame(
        {
            "customer_id": first["customer_id"].astype(int),
            "name": ["Customer " + str(int(c)) for c in first["customer_id"]],
            "first_purchase_date": first["date"],
        }
    )
    return products_df, sales_df, purchases_df, customers_df


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", default="2026-12-08", help="last date of data (YYYY-MM-DD)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    out = Path(__file__).resolve().parent / "processed"
    out.mkdir(parents=True, exist_ok=True)

    products, sales, purchases, customers = generate(pd.Timestamp(args.end), args.seed)
    products.to_csv(out / "products.csv", index=False)
    sales.to_csv(out / "sales.csv", index=False)
    purchases.to_csv(out / "purchases.csv", index=False)
    customers.to_csv(out / "customers.csv", index=False)

    print(f"Wrote data to {out}")
    print(f"  products:  {len(products)}")
    print(f"  sales:     {len(sales)}")
    print(f"  purchases: {len(purchases)}")
    print(f"  customers: {len(customers)}")


if __name__ == "__main__":
    main()
