"""Detectors for unusual events: stock-outs, margin squeezes and odd sales days.

Every function takes DataFrames and returns a DataFrame, so they are easy to test.
"""

import numpy as np
import pandas as pd


def detect_stockouts(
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
