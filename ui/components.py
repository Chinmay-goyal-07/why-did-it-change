"""Reusable interface pieces.

summarize() and product_changes() are TEMPORARY simple versions. When
analysis/metrics.py and analysis/contribution.py exist, swap them in here.
"""

import pandas as pd
import plotly.express as px
import streamlit as st

from core.data import get_data_end, get_sales
from core.periods import PERIOD_OPTIONS, Period, build_period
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


def pct_change(cur: float, prev: float):
    if prev == 0:
        return None
    return (cur - prev) / prev * 100


def delta_text(cur: float, prev: float):
    change = pct_change(cur, prev)
    return None if change is None else f"{change:+.1f}%"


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
    df = pd.DataFrame(
        {
            "Current": cur.groupby(by)["revenue"].sum(),
            "Previous": prev.groupby(by)["revenue"].sum(),
            "Units": cur.groupby(by)["quantity"].sum(),
        }
    ).fillna(0)
    df["Change"] = df["Current"] - df["Previous"]
    df["Change %"] = df.apply(lambda r: pct_change(r["Current"], r["Previous"]), axis=1)
    return df.reset_index().rename(columns={by: "Item"})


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
