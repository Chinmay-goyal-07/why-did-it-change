import streamlit as st

from core.data import get_dead_stock, get_low_stock, get_products
from ui.components import inr, page_header

page_header("Inventory", "Current stock position. This page does not depend on the comparison period.")

products = get_products()
low = get_low_stock()

days = st.slider("Count an item as dead stock after this many days without a sale", 30, 120, 60, step=15)
dead = get_dead_stock(days)

stock_value = float((products["stock_qty"] * products["cost_price"]).sum())

cols = st.columns(4)
cols[0].metric("Total products", f"{len(products):,}")
cols[1].metric("Low stock items", f"{len(low):,}")
cols[2].metric(f"Dead stock ({days}+ days)", f"{len(dead):,}")
cols[3].metric("Stock value (at cost)", inr(stock_value))

st.subheader("Low stock: reorder soon")
if low.empty:
    st.success("Nothing is below its reorder level.")
else:
    table = low[["name", "category", "stock_qty", "reorder_level"]].rename(
        columns={"name": "Product", "category": "Category",
                 "stock_qty": "In stock", "reorder_level": "Reorder level"}
    )
    st.dataframe(table, hide_index=True)

st.subheader(f"Dead stock: not sold in {days}+ days")
if dead.empty:
    st.success("No dead stock at this threshold.")
else:
    table = dead[["name", "category", "days_unsold", "stock_qty", "stock_value"]].rename(
        columns={"name": "Product", "category": "Category", "days_unsold": "Days unsold",
                 "stock_qty": "In stock", "stock_value": "Stock value (₹)"}
    )
    st.dataframe(table, hide_index=True)
