
import pandas as pd

from core.data import get_data_end, get_sales
from analysis.drivers import calculate_revenue_drivers

end_date = get_data_end()

current_start = end_date - pd.Timedelta(days=29)
previous_end = current_start - pd.Timedelta(days=1)
previous_start = previous_end - pd.Timedelta(days=29)

current_sales = get_sales(current_start, end_date)
previous_sales = get_sales(previous_start, previous_end)

drivers = calculate_revenue_drivers(
    current_sales,
    previous_sales,
)

print("\nPRODUCT REVENUE DRIVERS")
print(
    drivers[
        [
            "product_name",
            "volume_effect",
            "price_effect",
            "revenue_change",
            "unexplained_difference",
        ]
    ].to_string(index=False)
)

print("\nTOTAL REVENUE DRIVER SUMMARY")
print("Volume effect:", drivers["volume_effect"].sum())
print("Price effect:", drivers["price_effect"].sum())
print("Actual revenue change:", drivers["revenue_change"].sum())
print("Unexplained difference:", drivers["unexplained_difference"].sum())

print("\nTOP PRODUCTS AFFECTED BY VOLUME")
print(
    drivers.nsmallest(5, "volume_effect")[
        ["product_name", "volume_effect"]
    ].to_string(index=False)
)

print("\nTOP PRODUCTS AFFECTED BY PRICE")
print(
    drivers.nsmallest(5, "price_effect")[
        ["product_name", "price_effect"]
    ].to_string(index=False)
)
