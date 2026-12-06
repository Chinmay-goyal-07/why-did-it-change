"""WhyDidItChange? - entry point and page router.

Run from the project folder with:
    py -m streamlit run app.py
"""

import streamlit as st

st.set_page_config(
    page_title="WhyDidItChange",
    page_icon="📊",
    layout="wide",
)

pages = [
    st.Page("pages/overview.py", title="Overview", icon="🏠", default=True),
    st.Page("pages/sales_analytics.py", title="Sales Analytics", icon="📈"),
    st.Page("pages/inventory.py", title="Inventory", icon="📦"),
    st.Page("pages/ai_assistant.py", title="AI Assistant", icon="🤖"),
]

st.sidebar.title("WhyDidItChange?")
st.sidebar.caption("AI-powered business intelligence for local shops")

st.navigation(pages).run()
