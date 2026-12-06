import plotly.express as px
import streamlit as st

from ui.components import (
    kpi_row,
    page_header,
    period_picker,
    placeholder_notice,
    sample_revenue_df,
)

page_header("Business Overview", "What changed in your shop, at a glance.")
placeholder_notice()

period_picker()

kpi_row(
    [
        ("Total Revenue", "₹2,50,000", "-12%"),
        ("Profit", "₹38,000", "-18%"),
        ("Orders", "1,250", "-5%"),
        ("Avg Order Value", "₹200", "-7%"),
    ]
)

st.subheader("Revenue trend")
fig = px.line(sample_revenue_df(), x="Date", y="Revenue")
st.plotly_chart(fig)

st.subheader("What changed? (AI findings)")
st.caption("This is where the investigation results will appear.")

findings = [
    (
        "Sunflower Oil sales fell 30%",
        "Units sold dropped from 300 to 210 while the price stayed the same.",
        "Check supplier stock and nearby competitor prices.",
    ),
    (
        "Profit margin fell 4 points",
        "Supplier cost rose from ₹118 to ₹131; the selling price was not changed.",
        "Review the selling price for items with rising costs.",
    ),
]
for title, evidence, recommendation in findings:
    with st.expander(title):
        st.write(f"**Evidence:** {evidence}")
        st.write(f"**Recommendation:** {recommendation}")
