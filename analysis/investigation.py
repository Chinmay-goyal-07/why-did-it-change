
"""Cross-analysis tools for investigating business performance."""

import pandas as pd


def investigate_category(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
    category: str,
    top_n: int = 5,
) -> dict:
    """
    Investigate a category by comparing its products across two periods.

    Returns category-level changes and product-level contributors.
    """

    required = {
        "category",
        "product_name",
        "quantity",
        "revenue",
        "profit",
        "unit_price",
    }

    for label, frame in [
        ("current_sales", current_sales),
        ("previous_sales", previous_sales),
    ]:
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(
                f"{label} is missing required columns: {sorted(missing)}"
            )

    current = current_sales[
        current_sales["category"].str.casefold() == category.casefold()
    ].copy()

    previous = previous_sales[
        previous_sales["category"].str.casefold() == category.casefold()
    ].copy()

    if current.empty and previous.empty:
        return {
            "category": category,
            "found": False,
            "message": f"No sales data found for category '{category}'.",
        }

    def aggregate(frame, suffix):
        if frame.empty:
            return pd.DataFrame(
                columns=[
                    f"revenue_{suffix}",
                    f"profit_{suffix}",
                    f"quantity_{suffix}",
                    f"avg_price_{suffix}",
                ]
            )

        grouped = frame.groupby("product_name").agg(
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
            quantity=("quantity", "sum"),
        )

        grouped[f"avg_price_{suffix}"] = (
            grouped["revenue"] / grouped["quantity"].replace(0, pd.NA)
        )

        grouped = grouped.rename(columns={
            "revenue": f"revenue_{suffix}",
            "profit": f"profit_{suffix}",
            "quantity": f"quantity_{suffix}",
        })

        return grouped

    current_products = aggregate(current, "current")
    previous_products = aggregate(previous, "previous")

    products = current_products.join(
        previous_products,
        how="outer",
    ).fillna(0)

    for metric in ["revenue", "profit", "quantity"]:
        products[f"{metric}_change"] = (
            products[f"{metric}_current"]
            - products[f"{metric}_previous"]
        )

    products["revenue_change_pct"] = (
        products["revenue_change"]
        / products["revenue_previous"].replace(0, pd.NA)
        * 100
    )

    products["profit_change_pct"] = (
        products["profit_change"]
        / products["profit_previous"].replace(0, pd.NA)
        * 100
    )

    category_summary = {
        "current_revenue": current["revenue"].sum(),
        "previous_revenue": previous["revenue"].sum(),
        "revenue_change": (
            current["revenue"].sum() - previous["revenue"].sum()
        ),
        "current_profit": current["profit"].sum(),
        "previous_profit": previous["profit"].sum(),
        "profit_change": (
            current["profit"].sum() - previous["profit"].sum()
        ),
        "current_quantity": current["quantity"].sum(),
        "previous_quantity": previous["quantity"].sum(),
        "quantity_change": (
            current["quantity"].sum() - previous["quantity"].sum()
        ),
    }

    biggest_revenue_losers = (
        products[products["revenue_change"] < 0]
        .sort_values("revenue_change")
        .head(top_n)
    )

    biggest_profit_losers = (
        products[products["profit_change"] < 0]
        .sort_values("profit_change")
        .head(top_n)
    )

    biggest_quantity_drops = (
        products[products["quantity_change"] < 0]
        .sort_values("quantity_change")
        .head(top_n)
    )

    return {
        "category": category,
        "found": True,
        "summary": category_summary,
        "products": products,
        "biggest_revenue_losers": biggest_revenue_losers,
        "biggest_profit_losers": biggest_profit_losers,
        "biggest_quantity_drops": biggest_quantity_drops,
    }
