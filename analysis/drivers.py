
"""Revenue driver analysis: separates price and volume effects."""

import pandas as pd


def calculate_revenue_drivers(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
    group_by: str = "product_name",
) -> pd.DataFrame:
    """
    Decompose revenue change into volume and price effects.

    Uses:
        Volume effect = (Q1 - Q0) * P0
        Price effect  = (P1 - P0) * Q1

    Q = total quantity
    P = quantity-weighted average selling price
    """

    allowed_groups = {"product_id", "product_name", "category"}

    if group_by not in allowed_groups:
        raise ValueError(f"group_by must be one of {allowed_groups}")

    required = {group_by, "quantity", "unit_price", "revenue"}

    for frame in (current_sales, previous_sales):
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"Missing columns: {missing}")

    def aggregate(frame):
        result = (
            frame.groupby(group_by)
            .agg(
                quantity=("quantity", "sum"),
                revenue=("revenue", "sum"),
            )
        )
        result["average_price"] = (
            result["revenue"] / result["quantity"].replace(0, float("nan"))
        )
        return result

    current = aggregate(current_sales).add_prefix("current_")
    previous = aggregate(previous_sales).add_prefix("previous_")

    result = current.join(previous, how="outer").fillna(0)

    # Use the observed price from the other period when a product
    # has zero quantity in one period.
    result["previous_price"] = result["previous_average_price"]
    result["current_price"] = result["current_average_price"]

    result.loc[
        result["previous_quantity"] == 0, "previous_price"
    ] = result["current_price"]

    result.loc[
        result["current_quantity"] == 0, "current_price"
    ] = result["previous_price"]

    result["volume_effect"] = (
        result["current_quantity"] - result["previous_quantity"]
    ) * result["previous_price"]

    result["price_effect"] = (
        result["current_price"] - result["previous_price"]
    ) * result["current_quantity"]

    result["revenue_change"] = (
        result["current_revenue"] - result["previous_revenue"]
    )

    # Check that the two effects explain the total revenue change.
    result["unexplained_difference"] = (
        result["revenue_change"]
        - result["volume_effect"]
        - result["price_effect"]
    )

    return (
        result.reset_index()
        .sort_values("revenue_change")
        .reset_index(drop=True)
    )
