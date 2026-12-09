
from core.data import get_data_end, get_sales
from analysis.contributions import (
    calculate_contributions,
    get_biggest_gainers,
    get_biggest_losers,
)
import pandas as pd

end_date = get_data_end()

current_start = end_date - pd.Timedelta(days=29)
previous_end = current_start - pd.Timedelta(days=1)
previous_start = previous_end - pd.Timedelta(days=29)

current_sales = get_sales(current_start, end_date)
previous_sales = get_sales(previous_start, previous_end)

print("\nTOP PRODUCTS CONTRIBUTING TO REVENUE CHANGE")
print(
    calculate_contributions(
        current_sales, previous_sales,
        group_by="product_name",
        metric="revenue",
    ).to_string(index=False)
)

print("\nBIGGEST REVENUE LOSERS")
print(
    get_biggest_losers(
        current_sales, previous_sales
    ).to_string(index=False)
)

print("\nBIGGEST REVENUE GAINERS")
print(
    get_biggest_gainers(
        current_sales, previous_sales
    ).to_string(index=False)
)

print("\nCATEGORY CONTRIBUTIONS")
print(
    calculate_contributions(
        current_sales, previous_sales,
        group_by="category",
        metric="revenue",
    ).to_string(index=False)
)
