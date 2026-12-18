import pandas as pd

from core.data import get_data_end, get_sales
from analysis.profit_drivers import (
    calculate_profit_drivers,
    get_biggest_profit_losers,
    get_biggest_cost_increases,
)


end_date = get_data_end()
current_start = end_date - pd.Timedelta(days=29)
previous_end = current_start - pd.Timedelta(days=1)
previous_start = previous_end - pd.Timedelta(days=29)

current_sales = get_sales(current_start, end_date)
previous_sales = get_sales(previous_start, previous_end)

drivers = calculate_profit_drivers(current_sales, previous_sales)

print("\n--- PROFIT DRIVERS ---")
print(
    drivers[
        [
            "product_name",
            "volume_effect",
            "price_effect",
            "cost_effect",
            "profit_change",
            "unexplained_difference",
        ]
    ].to_string(index=False)
)

print("\n--- TOTAL EFFECTS ---")
for column in [
    "volume_effect",
    "price_effect",
    "cost_effect",
    "profit_change",
    "unexplained_difference",
]:
    print(f"{column}: {drivers[column].sum():,.2f}")

print("\n--- BIGGEST PROFIT LOSERS ---")
print(get_biggest_profit_losers(current_sales, previous_sales).to_string(index=False))

print("\n--- BIGGEST UNIT COST INCREASES ---")
print(get_biggest_cost_increases(current_sales, previous_sales).to_string(index=False))

print("\n--- SUNFLOWER OIL CHECK ---")
sunflower = drivers[
    drivers["product_name"].str.contains("Sunflower Oil", case=False, na=False)
]
print(sunflower.to_string(index=False))

max_error = drivers["unexplained_difference"].abs().max()
print(f"\nMaximum reconciliation error: {max_error:.10f}")

if max_error < 1e-6:
    print("RECONCILIATION PASSED")
else:
    print("RECONCILIATION FAILED")