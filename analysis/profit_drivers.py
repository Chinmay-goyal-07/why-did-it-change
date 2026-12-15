
"""Profit driver analysis: separates volume, price and cost effects."""

import pandas as pd

def calculate_profit_drivers(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
    group_by: str = "product_name",
) -> pd.DataFrame:
    """
    Decompose profit change into volume, selling price and cost effects.

    Profit = Quantity * (Selling Price - Unit Cost)

    Uses quantity-weighted average selling prices and unit costs.

    Volume effect = (Q1 - Q0) * (P0 - C0)
    Price effect  = (P1 - P0) * Q1
    Cost effect   = (C0 - C1) * Q1

    The three effects should sum to the actual profit change.
    """

    allowed_groups = {"product_id", "product_name", "category"}

    if group_by not in allowed_groups:
        raise ValueError(f"group_by must be one of {allowed_groups}")

    required = {group_by, "quantity", "unit_price", "unit_cost"}

    for frame in (current_sales, previous_sales):
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"Missing columns: {missing}")

    def aggregate(frame):
        data = frame.copy()

        data["revenue"] = data["quantity"] * data["unit_price"]
        data["profit"] = (
            data["quantity"] * (data["unit_price"] - data["unit_cost"])
        )

        result = data.groupby(group_by).agg(
            quantity=("quantity", "sum"),
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
        )

        result["average_price"] = (
            result["revenue"]
            / result["quantity"].replace(0, float("nan"))
        )

        result["average_cost"] = (
            (result["revenue"] - result["profit"])
            / result["quantity"].replace(0, float("nan"))
        )

        return result

    current = aggregate(current_sales).add_prefix("current_")
    previous = aggregate(previous_sales).add_prefix("previous_")

    result = current.join(previous, how="outer").fillna(0)

    # Establish comparison prices and costs for new or discontinued products.
    result["previous_price"] = result["previous_average_price"]
    result["current_price"] = result["current_average_price"]

    result["previous_cost"] = result["previous_average_cost"]
    result["current_cost"] = result["current_average_cost"]

    new_products = result["previous_quantity"] == 0
    discontinued = result["current_quantity"] == 0

    result.loc[new_products, "previous_price"] = result.loc[
        new_products, "current_price"
    ]
    result.loc[new_products, "previous_cost"] = result.loc[
        new_products, "current_cost"
    ]

    result.loc[discontinued, "current_price"] = result.loc[
        discontinued, "previous_price"
    ]
    result.loc[discontinued, "current_cost"] = result.loc[
        discontinued, "previous_cost"
    ]

    q0 = result["previous_quantity"]
    q1 = result["current_quantity"]
    p0 = result["previous_price"]
    p1 = result["current_price"]
    c0 = result["previous_cost"]
    c1 = result["current_cost"]

    # Separate the causes of profit change.
    result["volume_effect"] = (q1 - q0) * (p0 - c0)

    result["price_effect"] = (p1 - p0) * q1

    result["cost_effect"] = (c0 - c1) * q1

    result["profit_change"] = (
        result["current_profit"] - result["previous_profit"]
    )

    result["unexplained_difference"] = (
        result["profit_change"]
        - result["volume_effect"]
        - result["price_effect"]
        - result["cost_effect"]
    )

    return (
        result.reset_index()
        .sort_values("profit_change")
        .reset_index(drop=True)
    )

def get_biggest_profit_losers(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
    group_by: str = "product_name",
    top_n: int = 10,
) -> pd.DataFrame:
    """Return products with the largest decreases in profit."""

    result = calculate_profit_drivers(
        current_sales, previous_sales, group_by
    )

    return (
        result[result["profit_change"] < 0]
        .sort_values("profit_change")
        .head(top_n)
        .reset_index(drop=True)
    )

def get_biggest_cost_increases(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
    group_by: str = "product_name",
    top_n: int = 10,
) -> pd.DataFrame:
    """Return products with the largest increases in unit cost."""

    result = calculate_profit_drivers(
        current_sales, previous_sales, group_by
    )

    result["unit_cost_change"] = (
        result["current_cost"] - result["previous_cost"]
    )

    return (
        result[result["unit_cost_change"] > 0]
        .sort_values("unit_cost_change", ascending=False)
        .head(top_n)
        .reset_index(drop=True)
    )