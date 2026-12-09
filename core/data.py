"""Data access layer. Pages call these functions and never read files directly.

Right now every function reads the CSV files in data/processed/. When the
database is ready, only this file needs to change.

All functions return pandas DataFrames. See core/schema.md for the columns.
"""

from functools import lru_cache
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "processed"


@lru_cache(maxsize=None)
def _read(name: str, date_cols: tuple = ()) -> pd.DataFrame:
    path = DATA_DIR / f"{name}.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Run 'py data/generate_sample.py' to create the sample data."
        )
    return pd.read_csv(path, parse_dates=list(date_cols))


def get_products() -> pd.DataFrame:
    return _read("products").copy()


def get_data_end() -> pd.Timestamp:
    """Latest date in the sales data. Periods are measured back from here."""
    return _read("sales", ("date",))["date"].max().normalize()


def get_sales(start, end) -> pd.DataFrame:
    """Sales between two dates (inclusive), with product name/category, revenue and profit."""
    sales = _read("sales", ("date",))
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    sales = sales[(sales["date"] >= start) & (sales["date"] <= end)].copy()

    products = _read("products")[["product_id", "name", "category"]].rename(
        columns={"name": "product_name"}
    )
    sales = sales.merge(products, on="product_id", how="left")
    sales["revenue"] = sales["quantity"] * sales["unit_price"]
    sales["profit"] = sales["quantity"] * (sales["unit_price"] - sales["unit_cost"])
    return sales


def get_purchases(start, end) -> pd.DataFrame:
    purchases = _read("purchases", ("date",))
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    return purchases[(purchases["date"] >= start) & (purchases["date"] <= end)].copy()


def get_low_stock() -> pd.DataFrame:
    """Products at or below their reorder level, most urgent first."""
    p = get_products()
    low = p[p["stock_qty"] <= p["reorder_level"]].copy()
    low["shortfall"] = low["reorder_level"] - low["stock_qty"]
    return low.sort_values("shortfall", ascending=False)


def get_dead_stock(days: int = 60) -> pd.DataFrame:
    """Products in stock that have not sold for at least `days` days."""
    as_of = get_data_end()
    sales = _read("sales", ("date",))
    last_sale = sales.groupby("product_id")["date"].max()

    p = get_products().set_index("product_id")
    p["last_sale"] = last_sale
    p["days_unsold"] = (as_of - p["last_sale"]).dt.days
    p["stock_value"] = p["stock_qty"] * p["cost_price"]

    dead = p[(p["days_unsold"] >= days) & (p["stock_qty"] > 0)].reset_index()
    return dead.sort_values("days_unsold", ascending=False)
