import pandas as pd
import streamlit as st

from ui.components import kpi_row, page_header, placeholder_notice

page_header("Inventory", "Stock levels, low stock and slow-moving items.")
placeholder_notice()

kpi_row(
    [
        ("Total Products", "150", ""),
        ("Low Stock Items", "8", "+3"),
        ("Dead Stock (60+ days)", "12", "+2"),
        ("Stock Value", "₹4,20,000", "-3%"),
    ]
)

low_stock = pd.DataFrame(
    {
        "Product": ["Sunflower Oil 1L", "Tea 500g", "Detergent 1kg"],
        "In Stock": [6, 4, 9],
        "Reorder Level": [20, 15, 10],
        "Suggested Reorder": [40, 30, 20],
    }
)

dead_stock = pd.DataFrame(
    {
        "Product": ["Gift Box Assorted", "Winter Socks", "Notebook A4"],
        "Days Unsold": [92, 75, 64],
        "Stock Value (₹)": [12000, 6500, 3200],
    }
)

st.subheader("Low stock: reorder soon")
st.dataframe(low_stock, hide_index=True)

st.subheader("Dead stock: not sold in 60+ days")
st.dataframe(dead_stock, hide_index=True)
