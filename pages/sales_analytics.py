import plotly.express as px
import streamlit as st

from ui.components import (
    kpi_row,
    page_header,
    period_picker,
    placeholder_notice,
    sample_products_df,
    sample_revenue_df,
)

page_header("Sales Analytics", "Revenue, products and categories.")
placeholder_notice()

period_picker()

kpi_row(
    [
        ("Revenue", "₹2,50,000", "-12%"),
        ("Units Sold", "950", "-6%"),
        ("Best Seller", "Basmati Rice 5kg", ""),
    ]
)

products = sample_products_df()

left, right = st.columns(2)

with left:
    st.subheader("Daily revenue")
    st.plotly_chart(px.area(sample_revenue_df(), x="Date", y="Revenue"))

with right:
    st.subheader("Revenue by product")
    st.plotly_chart(px.bar(products, x="Product", y="Revenue (₹)"))

st.subheader("Product performance")
st.dataframe(products, hide_index=True)
