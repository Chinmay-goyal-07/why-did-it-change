import plotly.express as px
import streamlit as st

from ui.components import (
    current_period,
    daily_comparison_chart,
    kpi_cards,
    load_period_sales,
    page_header,
    product_changes,
)

period = current_period()
cur, prev = load_period_sales(period)

page_header("Sales Analytics", f"{period.label}  |  {period.describe()}")

if cur.empty:
    st.warning("No sales found in the current period.")
    st.stop()

kpi_cards(cur, prev)

st.subheader("Revenue by day")
st.plotly_chart(daily_comparison_chart(cur, prev, period))

left, right = st.columns(2)

products = product_changes(cur, prev, by="product_name")
categories = product_changes(cur, prev, by="category")

with left:
    st.subheader("Top products by revenue")
    top = products.nlargest(10, "Current")
    st.plotly_chart(
        px.bar(top, x="Current", y="Item", orientation="h",
               labels={"Current": "Revenue (₹)", "Item": ""})
        .update_layout(yaxis={"categoryorder": "total ascending"})
    )

with right:
    st.subheader("Revenue by category")
    cat = categories.melt(
        id_vars="Item", value_vars=["Previous", "Current"],
        var_name="Period", value_name="Revenue",
    )
    st.plotly_chart(
        px.bar(cat, x="Item", y="Revenue", color="Period", barmode="group",
               color_discrete_map={"Current": "#1f77b4", "Previous": "#aaaaaa"},
               labels={"Item": "", "Revenue": "Revenue (₹)"})
    )

st.subheader("Product performance")
table = products.sort_values("Current", ascending=False).rename(
    columns={"Item": "Product", "Current": "Revenue (₹)", "Previous": "Previous (₹)",
             "Change": "Change (₹)"}
)
st.dataframe(
    table, hide_index=True,
    column_config={
        "Revenue (₹)": st.column_config.NumberColumn(format="%d"),
        "Previous (₹)": st.column_config.NumberColumn(format="%d"),
        "Change (₹)": st.column_config.NumberColumn(format="%d"),
        "Change %": st.column_config.NumberColumn(format="%.1f%%"),
    },
)
