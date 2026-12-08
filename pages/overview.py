import streamlit as st

from ui.components import (
    current_period,
    daily_comparison_chart,
    kpi_cards,
    load_period_sales,
    movers_chart,
    page_header,
    product_changes,
)

period = current_period()
cur, prev = load_period_sales(period)

page_header("Business Overview", f"{period.label}  |  {period.describe()}")

if cur.empty:
    st.warning("No sales found in the current period.")
    st.stop()

kpi_cards(cur, prev)

st.subheader("Revenue by day")
st.plotly_chart(daily_comparison_chart(cur, prev, period))

st.subheader("Biggest movers")
st.caption(
    "Which products gained or lost the most revenue compared with the previous period. "
    "This is a simple first version; the full 'why' analysis will replace it."
)
st.plotly_chart(movers_chart(product_changes(cur, prev)))
