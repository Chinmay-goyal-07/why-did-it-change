"""Reusable interface pieces.

The numbers come from the analysis package (metrics, contributions, drivers).
This file only reshapes them for display.
"""

import pandas as pd
import plotly.express as px
import streamlit as st

from core.data import get_data_end, get_dead_stock, get_products, get_purchases, get_sales
from core.formatting import inr  # noqa: F401  (pages import inr from here)
from core.periods import PERIOD_OPTIONS, Period, build_period
from analysis.contributions import calculate_contributions
from analysis.drivers import calculate_revenue_drivers
from analysis.insights import generate_findings
from analysis.metrics import compare_periods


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


# ---------- findings ----------

SEVERITY_ICONS = {"high": "🔴", "medium": "🟠", "low": "🟡"}
TYPE_LABELS = {
    "summary": "Summary",
    "product_change": "Products",
    "stockout": "Stock-outs",
    "margin": "Margins",
    "price_change": "Pricing",
    "dead_stock": "Dead stock",
    "low_stock": "Low stock",
    "anomaly": "Unusual days",
}


def load_findings(period: Period, cur: pd.DataFrame, prev: pd.DataFrame) -> list[dict]:
    """Run the findings engine on the data for the chosen period."""
    start = "2000-01-01"
    return generate_findings(
        period, cur, prev,
        history=get_sales(start, period.cur_end),
        products=get_products(),
        purchases=get_purchases(start, period.cur_end),
        dead_stock=get_dead_stock(60),
    )


def render_findings(findings: list[dict], limit: int | None = None, expand_first: int = 2) -> None:
    """Show findings as expandable cards: evidence first, then what to do."""
    shown = findings if limit is None else findings[:limit]
    for i, f in enumerate(shown):
        with st.expander(f"{SEVERITY_ICONS[f['severity']]} {f['title']}", expanded=i < expand_first):
            st.write(f"**Evidence:** {f['evidence']}")
            st.write(f"**Recommendation:** {f['recommendation']}")
            st.caption(f"{TYPE_LABELS.get(f['type'], f['type'])} | {f['severity'].title()} priority")
