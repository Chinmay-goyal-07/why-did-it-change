"""Anomaly detection: unusual sales days, stock-out gaps and margin squeezes."""

import numpy as np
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


# ======================================================================
# Findings-engine detectors (used by analysis/findings.py)
# ======================================================================


def detect_stockout_gaps(
    history: pd.DataFrame,
    purchases: pd.DataFrame,
    products: pd.DataFrame,
    as_of,
    lookback_days: int = 60,
    min_gap_days: int = 4,
    min_daily_units: float = 1.0,
    restock_window_days: int = 3,
) -> pd.DataFrame:
    """
    Find products that normally sell every day but had a run of zero-sale days
    AND were then restocked (or are out of stock right now).

    Not the same as analysis.inventory.detect_stockouts(), which only lists
    products whose stock is zero today. This one looks back through the sales
    history for gaps that explain a past drop in sales.

    The restock check separates a stock-out from dead stock or a seasonal item,
    which also stop selling but are not restocked.
    """
    columns = [
        "product_id", "product_name", "start", "end", "days", "baseline_daily_units",
        "baseline_daily_revenue", "lost_units", "lost_revenue", "restock_date", "ongoing",
    ]
    as_of = pd.Timestamp(as_of).normalize()
    days = pd.date_range(as_of - pd.Timedelta(days=lookback_days - 1), as_of)
    h = history[history["date"].between(days[0], days[-1])]
    if h.empty:
        return pd.DataFrame(columns=columns)

    units = h.pivot_table(index="product_id", columns="date", values="quantity",
                          aggfunc="sum", fill_value=0).reindex(columns=days, fill_value=0)
    revenue = h.pivot_table(index="product_id", columns="date", values="revenue",
                            aggfunc="sum", fill_value=0).reindex(columns=days, fill_value=0)
    names = products.set_index("product_id")["name"]
    stock = products.set_index("product_id")["stock_qty"]

    rows = []
    for pid, series in units.iterrows():
        vals = series.values
        i = 0
        while i < len(vals):
            if vals[i] != 0:
                i += 1
                continue
            j = i
            while j + 1 < len(vals) and vals[j + 1] == 0:
                j += 1
            length = j - i + 1
            outside_days = len(vals) - length
            baseline = vals.sum() / outside_days if outside_days > 0 else 0.0
            if length >= min_gap_days and baseline >= min_daily_units:
                start, end = days[i], days[j]
                ongoing = j == len(vals) - 1
                restock_date = pd.NaT
                if ongoing:
                    confirmed = stock.get(pid, 1) == 0
                else:
                    later = purchases[
                        (purchases["product_id"] == pid)
                        & (purchases["date"] > end)
                        & (purchases["date"] <= end + pd.Timedelta(days=restock_window_days))
                    ]
                    confirmed = not later.empty
                    if confirmed:
                        restock_date = later["date"].min()
                if confirmed:
                    base_rev = revenue.loc[pid].sum() / outside_days
                    rows.append({
                        "product_id": pid,
                        "product_name": names.get(pid, str(pid)),
                        "start": start, "end": end, "days": length,
                        "baseline_daily_units": float(baseline),
                        "baseline_daily_revenue": float(base_rev),
                        "lost_units": float(baseline * length),
                        "lost_revenue": float(base_rev * length),
                        "restock_date": restock_date,
                        "ongoing": ongoing,
                    })
            i = j + 1
    return pd.DataFrame(rows, columns=columns)


def detect_margin_squeezes(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
    min_drop_pts: float = 3.0,
    min_units: int = 5,
) -> pd.DataFrame:
    """Products whose profit margin fell by at least `min_drop_pts` percentage points."""

    def aggregate(frame):
        g = frame.groupby("product_name").agg(
            quantity=("quantity", "sum"),
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
        )
        g = g[g["quantity"] >= min_units]
        g["price"] = g["revenue"] / g["quantity"]
        g["cost"] = (g["revenue"] - g["profit"]) / g["quantity"]
        g["margin"] = g["profit"] / g["revenue"] * 100
        return g

    c, p = aggregate(current_sales), aggregate(previous_sales)
    both = c.merge(p, left_index=True, right_index=True, how="inner", suffixes=("_cur", "_prev"))
    out = pd.DataFrame(
        {
            "previous_margin": both["margin_prev"],
            "current_margin": both["margin_cur"],
            "previous_cost": both["cost_prev"],
            "current_cost": both["cost_cur"],
            "previous_price": both["price_prev"],
            "current_price": both["price_cur"],
            "units": both["quantity_cur"],
        }
    )
    out["drop_pts"] = out["previous_margin"] - out["current_margin"]
    out["cost_effect"] = -(out["current_cost"] - out["previous_cost"]) * out["units"]
    out["price_effect"] = (out["current_price"] - out["previous_price"]) * out["units"]

    cost_up = out["current_cost"] > out["previous_cost"] * 1.005
    price_down = out["current_price"] < out["previous_price"] * 0.995
    out["cause"] = np.select(
        [cost_up & price_down, cost_up, price_down],
        ["both", "cost_increase", "price_cut"],
        default="other",
    )
    out = out[out["drop_pts"] >= min_drop_pts]
    return out.sort_values("cost_effect").reset_index().rename(columns={"index": "product_name"})


def detect_daily_anomalies(
    history: pd.DataFrame,
    as_of,
    report_days: int = 30,
    baseline_days: int = 28,
    z_threshold: float = 2.5,
) -> pd.DataFrame:
    """
    Days whose total revenue is far from what recent days would suggest.
    Unlike detect_daily_revenue_anomalies(), which compares every day with the
    overall average, this compares each day with the 28 days before it.
    Weekday effects are removed first, so a busy Saturday is not flagged.
    """
    as_of = pd.Timestamp(as_of).normalize()
    daily = history.groupby("date")["revenue"].sum()
    full = pd.date_range(daily.index.min(), as_of)
    daily = daily.reindex(full, fill_value=0.0)

    weekday_factor = daily.groupby(daily.index.day_of_week).mean() / daily.mean()
    adjusted = daily / daily.index.day_of_week.map(weekday_factor).values

    rows = []
    for day in pd.date_range(as_of - pd.Timedelta(days=report_days - 1), as_of):
        window = adjusted.loc[day - pd.Timedelta(days=baseline_days): day - pd.Timedelta(days=1)]
        if len(window) < baseline_days // 2 or window.std() == 0:
            continue
        z = (adjusted.loc[day] - window.mean()) / window.std()
        if abs(z) >= z_threshold:
            expected = window.mean() * weekday_factor[day.day_of_week]
            rows.append({
                "date": day,
                "revenue": float(daily.loc[day]),
                "expected": float(expected),
                "z_score": float(z),
                "direction": "high" if z > 0 else "low",
            })
    return pd.DataFrame(rows, columns=["date", "revenue", "expected", "z_score", "direction"])
