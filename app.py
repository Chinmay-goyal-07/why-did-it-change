"""WhyDidItChange? - entry point.

Run from the project folder with:
    streamlit run app.py
"""

import streamlit as st

st.set_page_config(
    page_title="WhyDidItChange",
    page_icon="📊",
    layout="wide",
)

st.title("WhyDidItChange? 📊")
st.subheader("AI-Powered Business Intelligence for Local Shops")

st.write("Understand what changed in your business, where it changed, and why.")

st.success("Hello, world! Your Streamlit setup is working.")

# Placeholder KPI cards. These numbers are made up and will be replaced
# with real values from core/data.py once the data layer exists.
col1, col2, col3 = st.columns(3)
col1.metric("Total Revenue", "₹2,50,000", "-12%")
col2.metric("Total Sales", "1,250", "-5%")
col3.metric("Products", "150", "+3")

st.caption("Illustrative placeholder data only.")
