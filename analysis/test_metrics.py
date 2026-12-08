
import pandas as pd

from analysis.metrics import calculate_metrics, compare_periods

# Sample current-period sales
current_sales = pd.DataFrame({
    "sale_id": [1, 2, 3],
    "quantity": [10, 20, 15],
    "revenue": [1000, 2000, 1500],
    "profit": [200, 400, 300],
})

# Sample previous-period sales
previous_sales = pd.DataFrame({
    "sale_id": [4, 5, 6],
    "quantity": [15, 25, 20],
    "revenue": [1500, 2500, 2000],
    "profit": [375, 625, 500],
})

print("CURRENT METRICS")
print(calculate_metrics(current_sales))

print("\nPERIOD COMPARISON")
print(compare_periods(current_sales, previous_sales))
