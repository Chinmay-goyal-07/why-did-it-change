
"""Inventory intelligence: stockouts, low stock, dead stock and reorder recommendations."""

import pandas as pd


def _validate_products(products: pd.DataFrame):
    required = {
        "product_id",
        "name",
        "stock_qty",
        "reorder_level",
    }

    missing = required - set(products.columns)

    if missing:
        raise ValueError(f"Missing product columns: {missing}")


def detect_low_stock(products: pd.DataFrame) -> pd.DataFrame:
    """Identify products at or below their reorder level."""

    _validate_products(products)

    result = products.copy()

    result["stock_status"] = "Healthy"

    result.loc[
        result["stock_qty"] <= result["reorder_level"],
        "stock_status",
    ] = "Low Stock"

    result.loc[
        result["stock_qty"] <= 0,
        "stock_status",
    ] = "Out of Stock"

    return (
        result[result["stock_status"] != "Healthy"]
        .sort_values("stock_qty")
        .reset_index(drop=True)
    )


def detect_stockouts(products: pd.DataFrame) -> pd.DataFrame:
    """Identify products with zero or negative available stock."""

    _validate_products(products)

    result = products[products["stock_qty"] <= 0].copy()

    result["stock_status"] = "Out of Stock"

    return result.reset_index(drop=True)


def detect_dead_stock(
    products: pd.DataFrame,
    sales: pd.DataFrame,
    days: int = 60,
    reference_date=None,
) -> pd.DataFrame:
    """
    Identify products with no sales during the specified period.

    Products with no recorded sales are also included.
    """

    _validate_products(products)

    if days <= 0:
        raise ValueError("days must be greater than zero")

    required = {"product_id", "date"}

    missing = required - set(sales.columns)

    if missing:
        raise ValueError(f"Missing sales columns: {missing}")

    data = sales.copy()
    data["date"] = pd.to_datetime(data["date"])

    if reference_date is None:
        if data.empty:
            raise ValueError("reference_date is required when sales is empty")

        reference_date = data["date"].max()

    reference_date = pd.Timestamp(reference_date).normalize()
    cutoff_date = reference_date - pd.Timedelta(days=days)

    recent_sales = data[
        (data["date"] > cutoff_date)
        & (data["date"] <= reference_date)
    ]

    sold_product_ids = recent_sales["product_id"].unique()

    result = products[
        ~products["product_id"].isin(sold_product_ids)
    ].copy()

    result["stock_status"] = "No Sales in Period"
    result["days_without_sales"] = days

    return result.reset_index(drop=True)


def recommend_reorders(
    products: pd.DataFrame,
    daily_sales: pd.DataFrame,
    coverage_days: int = 14,
) -> pd.DataFrame:
    """
    Estimate reorder quantities using average daily sales.

    Reorder quantity = target stock - current stock.
    Target stock = average daily sales * coverage days.
    """

    _validate_products(products)

    if coverage_days <= 0:
        raise ValueError("coverage_days must be greater than zero")

    required = {"product_id", "quantity"}

    missing = required - set(daily_sales.columns)

    if missing:
        raise ValueError(f"Missing sales columns: {missing}")

    sales_summary = (
        daily_sales.groupby("product_id")
        .agg(
            total_quantity_sold=("quantity", "sum"),
            selling_days=("date", "nunique") if "date" in daily_sales.columns
            else ("quantity", "count"),
        )
        .reset_index()
    )

    result = products.merge(
        sales_summary,
        on="product_id",
        how="left",
    )

    result["total_quantity_sold"] = (
        result["total_quantity_sold"].fillna(0)
    )

    result["selling_days"] = result["selling_days"].fillna(0)

    result["average_daily_sales"] = (
        result["total_quantity_sold"]
        / result["selling_days"].replace(0, float("nan"))
    ).fillna(0)

    result["target_stock"] = (
        result["average_daily_sales"] * coverage_days
    ).apply(lambda value: int(value + 0.999999))

    result["reorder_quantity"] = (
        result["target_stock"] - result["stock_qty"]
    ).clip(lower=0)

    result["reorder_required"] = result["reorder_quantity"] > 0

    return (
        result[result["reorder_required"]]
        .sort_values("reorder_quantity", ascending=False)
        .reset_index(drop=True)
    )
