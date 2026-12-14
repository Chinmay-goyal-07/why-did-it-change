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

from core.data import get_products  # noqa: E402
from ui.components import period_selector  # noqa: E402

# Stop early with a clear message if the data files are missing.
try:
    get_products()
except FileNotFoundError as error:
    st.error(str(error))
    st.stop()

pages = [
    st.Page("pages/overview.py", title="Overview", icon="🏠", default=True),
    st.Page("pages/findings.py", title="Findings", icon="🔎"),
    st.Page("pages/sales_analytics.py", title="Sales Analytics", icon="📈"),
    st.Page("pages/inventory.py", title="Inventory", icon="📦"),
    st.Page("pages/ai_assistant.py", title="AI Assistant", icon="🤖"),
]

st.sidebar.title("WhyDidItChange?")
st.sidebar.caption("AI-powered business intelligence for local shops")

# One comparison control shared by every page.
period_selector()

st.navigation(pages).run()
