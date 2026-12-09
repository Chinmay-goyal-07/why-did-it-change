
"""Product and category contribution analysis."""

import pandas as pd


def calculate_contributions(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
    group_by: str = "product_name",
    metric: str = "revenue",
    top_n: int = 10,
) -> pd.DataFrame:
    """
    Compare a metric across two periods, grouped by product or category.

    share_of_total_change:
        Positive = contributed in the direction of the overall change.
        Negative = offset the overall change.
    """

    allowed_groups = {"product_id", "product_name", "category"}
    allowed_metrics = {"revenue", "profit", "quantity"}

    if group_by not in allowed_groups:
        raise ValueError(f"group_by must be one of {allowed_groups}")

    if metric not in allowed_metrics:
        raise ValueError(f"metric must be one of {allowed_metrics}")

    required = {group_by, metric}

    for frame in (current_sales, previous_sales):
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"Missing columns: {missing}")

    current = (
        current_sales.groupby(group_by)[metric]
        .sum()
        .rename("current")
    )

    previous = (
        previous_sales.groupby(group_by)[metric]
        .sum()
        .rename("previous")
    )

    result = pd.concat([current, previous], axis=1).fillna(0)

    result["change"] = result["current"] - result["previous"]

    total_change = (
        current_sales[metric].sum() - previous_sales[metric].sum()
    )

    if total_change != 0:
        result["share_of_total_change"] = (
            result["change"] / total_change * 100
        )
    else:
        result["share_of_total_change"] = 0.0

    result["percentage_change"] = (
        result["change"] / result["previous"].abs().replace(0, float("nan")) * 100
    )

    result = result.sort_values("change", ascending=True)

    return result.head(top_n).reset_index()


def get_biggest_gainers(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
    group_by: str = "product_name",
    metric: str = "revenue",
    top_n: int = 10,
) -> pd.DataFrame:
    """Return groups with the largest positive changes."""

    result = calculate_contributions(
        current_sales, previous_sales, group_by, metric, top_n=10**9
    )

    return (
        result[result["change"] > 0]
        .sort_values("change", ascending=False)
        .head(top_n)
        .reset_index(drop=True)
    )


def get_biggest_losers(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
    group_by: str = "product_name",
    metric: str = "revenue",
    top_n: int = 10,
) -> pd.DataFrame:
    """Return groups with the largest negative changes."""

    result = calculate_contributions(
        current_sales, previous_sales, group_by, metric, top_n=10**9
    )

    return (
        result[result["change"] < 0]
        .sort_values("change")
        .head(top_n)
        .reset_index(drop=True)
    )
