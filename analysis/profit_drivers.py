"""Profit driver analysis: volume, price and cost effects."""

import pandas as pd


def calculate_profit_drivers(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
    group_by: str = "product_name",
) -> pd.DataFrame:
    """
    Split the change in profit into three effects, per product.

        Volume effect = (Q1 - Q0) * (P0 - C0)   selling more or fewer units
        Price effect  = (P1 - P0) * Q1          charging more or less
        Cost effect   = -(C1 - C0) * Q1         paying more or less per unit

    Q = units, P = average selling price, C = average cost per unit.
    The three effects add up exactly to the change in profit.

    Only product-level grouping is supported: at category level, "price" and
    "cost" would mix different products together.
    """
    if group_by not in {"product_id", "product_name"}:
        raise ValueError("group_by must be 'product_id' or 'product_name'")

    required = {group_by, "quantity", "revenue", "profit"}
    for frame in (current_sales, previous_sales):
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"Missing columns: {missing}")

    def aggregate(frame):
        g = frame.groupby(group_by).agg(
            quantity=("quantity", "sum"),
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
        )
        qty = g["quantity"].replace(0, float("nan"))
        g["price"] = g["revenue"] / qty
        g["cost"] = (g["revenue"] - g["profit"]) / qty
        return g

    cur = aggregate(current_sales).add_prefix("current_")
    prev = aggregate(previous_sales).add_prefix("previous_")
    r = cur.join(prev, how="outer").fillna(0)

    # If a product did not sell in one period, reuse the other period's price and cost.
    new = r["previous_quantity"] == 0
    gone = r["current_quantity"] == 0
    for col in ("price", "cost"):
        r.loc[new, f"previous_{col}"] = r.loc[new, f"current_{col}"]
        r.loc[gone, f"current_{col}"] = r.loc[gone, f"previous_{col}"]

    q0, q1 = r["previous_quantity"], r["current_quantity"]
    p0, p1 = r["previous_price"], r["current_price"]
    c0, c1 = r["previous_cost"], r["current_cost"]

    r["volume_effect"] = (q1 - q0) * (p0 - c0)
    r["price_effect"] = (p1 - p0) * q1
    r["cost_effect"] = -(c1 - c0) * q1
    r["profit_change"] = r["current_profit"] - r["previous_profit"]
    r["unexplained_difference"] = (
        r["profit_change"] - r["volume_effect"] - r["price_effect"] - r["cost_effect"]
    )
    return r.reset_index().sort_values("profit_change").reset_index(drop=True)
