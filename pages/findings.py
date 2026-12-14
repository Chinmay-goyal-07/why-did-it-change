import streamlit as st

from ui.components import (
    TYPE_LABELS,
    current_period,
    load_findings,
    load_period_sales,
    page_header,
    render_findings,
)

period = current_period()
cur, prev = load_period_sales(period)

page_header("Findings", f"What changed and why  |  {period.label}  |  {period.describe()}")

if cur.empty:
    st.warning("No sales found in the current period.")
    st.stop()

findings = load_findings(period, cur, prev)

counts = {level: sum(f["severity"] == level for f in findings) for level in ("high", "medium", "low")}
cols = st.columns(3)
cols[0].metric("🔴 High priority", counts["high"])
cols[1].metric("🟠 Medium priority", counts["medium"])
cols[2].metric("🟡 Low priority", counts["low"])

types = [t for t in TYPE_LABELS if any(f["type"] == t for f in findings)]
selected = st.multiselect("Show", types, default=types, format_func=lambda t: TYPE_LABELS[t])

render_findings([f for f in findings if f["type"] in selected], expand_first=3)
st.caption(
    "Every number comes from your data. Estimates (such as lost sales during a "
    "stock-out) are marked as estimates."
)
