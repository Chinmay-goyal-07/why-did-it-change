"""Daily revenue anomaly detection and product-level investigation."""

import pandas as pd


def detect_daily_revenue_anomalies(
    sales: pd.DataFrame,
    threshold: float = 2.5,
) -> pd.DataFrame:
    """
    Detect unusually high or low daily revenue using Z-score.
    """

    required = {"date", "quantity", "unit_price"}
    missing = required - set(sales.columns)

    if missing:
        raise ValueError(f"Missing columns: {missing}")

    if threshold <= 0:
        raise ValueError("threshold must be greater than zero")

    data = sales.copy()

    data["date"] = pd.to_datetime(data["date"]).dt.normalize()
    data["revenue"] = data["quantity"] * data["unit_price"]

    daily = (
        data.groupby("date")["revenue"]
        .sum()
        .reset_index()
    )

    mean_revenue = daily["revenue"].mean()
    std_revenue = daily["revenue"].std()

    if pd.isna(std_revenue) or std_revenue == 0:
        daily["z_score"] = 0.0
    else:
        daily["z_score"] = (
            daily["revenue"] - mean_revenue
        ) / std_revenue

    daily["is_anomaly"] = daily["z_score"].abs() >= threshold

    daily["anomaly_type"] = "Normal"

    daily.loc[
        daily["is_anomaly"] & (daily["z_score"] > 0),
        "anomaly_type",
    ] = "Unusually High Revenue"

    daily.loc[
        daily["is_anomaly"] & (daily["z_score"] < 0),
        "anomaly_type",
    ] = "Unusually Low Revenue"

    return daily.sort_values("date").reset_index(drop=True)


def investigate_revenue_anomaly(
    sales: pd.DataFrame,
    anomaly_date,
    group_by: str = "product_name",
    top_n: int = 10,
) -> pd.DataFrame:
    """
    Identify products contributing most to revenue above
    their average daily revenue on a selected date.

    Contribution percentages are calculated using positive
    product-level deviations only.
    """

    allowed_groups = {"product_id", "product_name", "category"}

    if group_by not in allowed_groups:
        raise ValueError("Invalid group_by column")

    if top_n <= 0:
        raise ValueError("top_n must be greater than zero")

    required = {"date", group_by, "quantity", "unit_price"}
    missing = required - set(sales.columns)

    if missing:
        raise ValueError(f"Missing columns: {missing}")

    data = sales.copy()

    data["date"] = pd.to_datetime(data["date"]).dt.normalize()
    data["revenue"] = data["quantity"] * data["unit_price"]

    target_date = pd.Timestamp(anomaly_date).normalize()

    if target_date not in set(data["date"]):
        raise ValueError("Selected date is not present in sales data")

    daily = data.pivot_table(
        index=group_by,
        columns="date",
        values="revenue",
        aggfunc="sum",
        fill_value=0,
    )

    if daily.shape[1] < 2:
        raise ValueError("At least two dates are required")

    actual = daily[target_date]
    baseline = daily.drop(columns=target_date).mean(axis=1)

    result = pd.DataFrame({
        group_by: daily.index,
        "actual_revenue": actual.values,
        "average_daily_revenue": baseline.values,
    })

    result["revenue_above_average"] = (
        result["actual_revenue"]
        - result["average_daily_revenue"]
    )

    result["positive_contribution"] = (
        result["revenue_above_average"].clip(lower=0)
    )

    total_positive = result["positive_contribution"].sum()

    if total_positive > 0:
        result["contribution_percentage"] = (
            result["positive_contribution"]
            / total_positive
            * 100
        )
    else:
        result["contribution_percentage"] = 0.0

    return (
        result.sort_values(
            "positive_contribution",
            ascending=False,
        )
        .head(top_n)
        .reset_index(drop=True)
    )