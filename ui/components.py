"""Reusable interface pieces.

The numbers come from the analysis package (metrics, contributions, drivers).
This file only reshapes them for display.
"""

import pandas as pd
import plotly.express as px
import streamlit as st

from core.data import get_data_end, get_sales
from core.periods import PERIOD_OPTIONS, Period, build_period
from analysis.contributions import calculate_contributions
from analysis.drivers import calculate_revenue_drivers
from analysis.metrics import compare_periods


# ---------- formatting ----------

def inr(value: float) -> str:
    """Format a number with Indian digit grouping, e.g. ₹2,50,000."""
    n = int(round(value))
    sign = "-" if n < 0 else ""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return f"{sign}₹{s}"


# ---------- layout ----------

def page_header(title: str, subtitle: str | None = None) -> None:
    st.title(title)
    if subtitle:
        st.caption(subtitle)


# ---------- period selection ----------

def period_selector() -> Period:
    """Sidebar control shown on every page. Stores the choice for the pages to read."""
    label = st.sidebar.selectbox("Compare", PERIOD_OPTIONS, index=1)
    period = build_period(label, get_data_end())
    st.sidebar.caption(period.describe())
    st.session_state["period"] = period
    return period


def current_period() -> Period:
    return st.session_state["period"]


def load_period_sales(period: Period) -> tuple[pd.DataFrame, pd.DataFrame]:
    cur = get_sales(period.cur_start, period.cur_end)
    prev = get_sales(period.prev_start, period.prev_end)
    return cur, prev


# ---------- numbers ----------

def kpi_cards(cur, prev):
    cmp = compare_periods(cur, prev)

    def pct(metric):
        v = cmp[metric]["percentage_change"]
        return None if v is None else f"{v:+.1f}%"

    cols = st.columns(4)
    cols[0].metric("Revenue", inr(cmp["revenue"]["current"]), pct("revenue"))
    cols[1].metric("Profit", inr(cmp["profit"]["current"]), pct("profit"))
    cols[2].metric("Orders", f"{cmp['orders']['current']:,}", pct("orders"))
    m = cmp["profit_margin"]
    cols[3].metric("Profit margin", f"{m['current']:.1f}%", f"{m['change']:+.1f} pts")


def product_changes(cur: pd.DataFrame, prev: pd.DataFrame, by: str = "product_name") -> pd.DataFrame:
    """Revenue per product (or category) in both periods and how much it changed."""
    df = calculate_contributions(cur, prev, group_by=by, metric="revenue", top_n=10**9)
    df = df.rename(
        columns={
            by: "Item",
            "current": "Current",
            "previous": "Previous",
            "change": "Change",
            "percentage_change": "Change %",
        }
    )
    df["Units"] = df["Item"].map(cur.groupby(by)["quantity"].sum()).fillna(0).astype(int)
    return df[["Item", "Current", "Previous", "Units", "Change", "Change %"]]


def revenue_drivers(cur: pd.DataFrame, prev: pd.DataFrame) -> pd.DataFrame:
    """Per-product split of the revenue change into volume and price effects."""
    return calculate_revenue_drivers(cur, prev, group_by="product_name")


# ---------- charts ----------

def daily_comparison_chart(cur: pd.DataFrame, prev: pd.DataFrame, period: Period):
    """Current and previous period daily revenue, lined up by day number."""

    def daily(df, start, end):
        days = pd.date_range(start, end)
        s = df.groupby("date")["revenue"].sum().reindex(days, fill_value=0)
        return s.values

    cur_values = daily(cur, period.cur_start, period.cur_end)
    prev_values = daily(prev, period.prev_start, period.prev_end)
    n = max(len(cur_values), len(prev_values))

    rows = []
    for i, v in enumerate(prev_values, start=1):
        rows.append({"Day": i, "Revenue": v, "Period": "Previous"})
    for i, v in enumerate(cur_values, start=1):
        rows.append({"Day": i, "Revenue": v, "Period": "Current"})
    df = pd.DataFrame(rows)

    fig = px.line(
        df, x="Day", y="Revenue", color="Period",
        color_discrete_map={"Current": "#1f77b4", "Previous": "#aaaaaa"},
    )
    fig.update_xaxes(range=[1, n])
    return fig


def movers_chart(changes: pd.DataFrame, top: int = 5):
    """Biggest decreases and increases in revenue."""
    down = changes.nsmallest(top, "Change")
    up = changes.nlargest(top, "Change")
    df = pd.concat([down, up]).drop_duplicates("Item")
    df = df[df["Change"] != 0].copy()
    df["Direction"] = df["Change"].apply(lambda x: "Up" if x > 0 else "Down")
    fig = px.bar(
        df, x="Change", y="Item", orientation="h", color="Direction",
        color_discrete_map={"Up": "#2ca02c", "Down": "#d62728"},
        labels={"Change": "Revenue change (₹)", "Item": ""},
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"}, showlegend=False)
    return fig


def drivers_chart(drivers: pd.DataFrame, top: int = 8):
    """Volume and price effect for the products whose revenue changed the most."""
    order = drivers["revenue_change"].abs().sort_values(ascending=False).head(top).index
    chosen = drivers.loc[order]
    long = chosen.melt(
        id_vars="product_name",
        value_vars=["volume_effect", "price_effect"],
        var_name="Effect",
        value_name="Revenue effect",
    )
    long["Effect"] = long["Effect"].map(
        {"volume_effect": "Volume (units sold)", "price_effect": "Price"}
    )
    fig = px.bar(
        long, x="Revenue effect", y="product_name", color="Effect", orientation="h",
        barmode="relative",
        color_discrete_map={"Volume (units sold)": "#1f77b4", "Price": "#ff7f0e"},
        labels={"Revenue effect": "Revenue effect (₹)", "product_name": ""},
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"})
    return fig
