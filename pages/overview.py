import streamlit as st

from ui.components import (
    current_period,
    daily_comparison_chart,
    kpi_cards,
    load_findings,
    load_period_sales,
    movers_chart,
    drivers_chart,
    inr,
    page_header,
    product_changes,
    render_findings,
    revenue_drivers,
)

period = current_period()
cur, prev = load_period_sales(period)

page_header("Business Overview", f"{period.label}  |  {period.describe()}")

if cur.empty:
    st.warning("No sales found in the current period.")
    st.stop()

kpi_cards(cur, prev)

st.subheader("Key findings")
findings = load_findings(period, cur, prev)
render_findings(findings, limit=4)
st.page_link("pages/findings.py", label=f"See all {len(findings)} findings", icon="🔎")

st.subheader("Revenue by day")
st.plotly_chart(daily_comparison_chart(cur, prev, period))

st.subheader("Biggest movers")
st.caption(
    "Which products gained or lost the most revenue compared with the previous period. "
    "This is a simple first version; the full 'why' analysis will replace it."
)
st.plotly_chart(movers_chart(product_changes(cur, prev)))

st.subheader("What drove the change?")
drivers = revenue_drivers(cur, prev)
volume_total = float(drivers["volume_effect"].sum())
price_total = float(drivers["price_effect"].sum())

left, right = st.columns(2)
left.metric("Volume effect (units sold)", inr(volume_total))
right.metric("Price effect (selling prices)", inr(price_total))
st.caption(
    "Volume effect is the revenue gained or lost because more or fewer units were sold. "
    "Price effect is the revenue gained or lost because selling prices changed. "
    "Together they add up to the total revenue change."
)
st.plotly_chart(drivers_chart(drivers))
