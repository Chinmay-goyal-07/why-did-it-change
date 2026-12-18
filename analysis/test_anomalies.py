"""Tests for daily revenue anomaly detection."""

import pandas as pd

from core.data import get_data_end, get_sales

from analysis.anomalies import (
    detect_daily_revenue_anomalies,
    investigate_revenue_anomaly,
)


# --------------------------------------------------
# 1. LOAD SAMPLE DATA
# --------------------------------------------------

end_date = get_data_end()
start_date = end_date - pd.Timedelta(days=179)

sales = get_sales(start_date, end_date)

print("\n========================================")
print("       ANOMALY DETECTION TEST")
print("========================================")


# --------------------------------------------------
# 2. DAILY REVENUE ANOMALIES
# --------------------------------------------------

anomalies = detect_daily_revenue_anomalies(sales)

detected = anomalies[anomalies["is_anomaly"]]

print("\n--- DAILY REVENUE SUMMARY ---")
print(f"Total days analysed: {len(anomalies)}")
print(f"Anomalies detected: {len(detected)}")

print("\n--- DETECTED ANOMALIES ---")

if detected.empty:
    print("No anomalies detected.")
else:
    print(
        detected[
            ["date", "revenue", "z_score", "anomaly_type"]
        ].to_string(index=False)
    )


# --------------------------------------------------
# 3. HIGHEST AND LOWEST REVENUE DAYS
# --------------------------------------------------

print("\n--- HIGHEST REVENUE DAYS ---")

print(
    anomalies.nlargest(5, "revenue")[
        ["date", "revenue", "z_score"]
    ].to_string(index=False)
)

print("\n--- LOWEST REVENUE DAYS ---")

print(
    anomalies.nsmallest(5, "revenue")[
        ["date", "revenue", "z_score"]
    ].to_string(index=False)
)


# --------------------------------------------------
# 4. PRODUCT INVESTIGATION
# --------------------------------------------------

def investigate_and_print(date):
    print(f"\n--- PRODUCT INVESTIGATION: {date} ---")

    result = investigate_revenue_anomaly(
        sales=sales,
        anomaly_date=date,
        group_by="product_name",
        top_n=10,
    )

    columns = [
        "product_name",
        "actual_revenue",
        "average_daily_revenue",
        "revenue_above_average",
        "contribution_percentage",
    ]

    print(result[columns].to_string(index=False))

    print(
        "\nTop 10 contribution percentages total: "
        f"{result['contribution_percentage'].sum():.2f}%"
    )

    return result


november_5 = investigate_and_print("2026-11-05")
november_7 = investigate_and_print("2026-11-07")


# --------------------------------------------------
# 5. VALIDATION
# --------------------------------------------------

print("\n--- VALIDATION CHECKS ---")

assert len(anomalies) == 180, "Expected 180 days of data"

assert anomalies["is_anomaly"].dtype == bool

assert (november_5["contribution_percentage"] >= 0).all()

assert (november_7["contribution_percentage"] >= 0).all()

assert november_5["contribution_percentage"].sum() <= 100.000001

assert november_7["contribution_percentage"].sum() <= 100.000001

print("Daily anomaly detection: PASSED")
print("Product investigation: PASSED")
print("Contribution percentage validation: PASSED")

print("\n========================================")
print("          ALL TESTS COMPLETED")
print("========================================")