
from core.data import get_data_end, get_sales
from analysis.metrics import compare_periods

# Latest available date
end_date = get_data_end()

# Compare the latest 30 days with the previous 30 days
current_start = end_date - __import__("pandas").Timedelta(days=29)
previous_end = current_start - __import__("pandas").Timedelta(days=1)
previous_start = previous_end - __import__("pandas").Timedelta(days=29)

current_sales = get_sales(current_start, end_date)
previous_sales = get_sales(previous_start, previous_end)

results = compare_periods(current_sales, previous_sales)

print("DATA END DATE:", end_date.date())
print("\nCURRENT PERIOD:", current_start.date(), "to", end_date.date())
print("PREVIOUS PERIOD:", previous_start.date(), "to", previous_end.date())

print("\nBUSINESS PERFORMANCE COMPARISON")
for metric, values in results.items():
    print(f"\n{metric.upper()}")
    for key, value in values.items():
        print(f"  {key}: {value}")
