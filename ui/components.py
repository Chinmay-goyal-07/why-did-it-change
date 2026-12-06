"""Reusable interface pieces and placeholder data.

Everything in sample_* is made-up data. Replace these calls with functions
from core/data.py once the data layer exists.
"""

import numpy as np
import pandas as pd
import streamlit as st


def page_header(title: str, subtitle: str | None = None) -> None:
    st.title(title)
    if subtitle:
        st.caption(subtitle)


def placeholder_notice() -> None:
    st.info("Placeholder content: all numbers below are illustrative, not real business data.")


def period_picker() -> str:
    """Period comparison control. Every page will use this later."""
    return st.selectbox(
        "Compare",
        [
            "This month vs last month",
            "This week vs last week",
            "Last 30 days vs previous 30 days",
        ],
    )


def kpi_row(items: list[tuple[str, str, str]]) -> None:
    """items: list of (label, value, delta)."""
    cols = st.columns(len(items))
    for col, (label, value, delta) in zip(cols, items):
        col.metric(label, value, delta)


def sample_revenue_df() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    dates = pd.date_range(end=pd.Timestamp.today().normalize(), periods=60)
    revenue = 8000 + rng.normal(0, 900, len(dates)).cumsum() * 0.2
    revenue[30:] -= 1500  # a visible dip in the second half
    return pd.DataFrame({"Date": dates, "Revenue": revenue.round(0)})


def sample_products_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Product": ["Basmati Rice 5kg", "Sunflower Oil 1L", "Tea 500g", "Biscuits", "Detergent 1kg"],
            "Category": ["Grocery", "Grocery", "Beverages", "Snacks", "Household"],
            "Units Sold": [320, 210, 180, 150, 90],
            "Revenue (₹)": [160000, 31500, 54000, 7500, 18000],
            "Change vs Last Period": ["-12%", "-30%", "+5%", "+2%", "-8%"],
        }
    )
