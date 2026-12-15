
from analysis.insights import generate_business_insights
from core.data import get_data_end, get_sales, get_products


def main():
    # Get the latest available date
    end_date = get_data_end()

    # Current 30-day period
    current_start = end_date - __import__("pandas").Timedelta(days=29)

    # Previous 30-day period
    previous_end = current_start - __import__("pandas").Timedelta(days=1)
    previous_start = previous_end - __import__("pandas").Timedelta(days=29)

    # Historical 180-day period
    history_start = end_date - __import__("pandas").Timedelta(days=179)

    current_sales = get_sales(current_start, end_date)
    previous_sales = get_sales(previous_start, previous_end)
    historical_sales = get_sales(history_start, end_date)
    products = get_products()

    # Generate insights
    result = generate_business_insights(
        current_sales=current_sales,
        previous_sales=previous_sales,
        products=products,
        historical_sales=historical_sales,
        reference_date=end_date,
        top_n=5,
        dead_stock_days=60,
    )

    # Basic validation
    assert "revenue" in result["comparisons"]
    assert "profit" in result["comparisons"]

    assert len(result["revenue_contributors"]) <= 5
    assert len(result["profit_contributors"]) <= 5

    assert isinstance(result["insights"], list)
    assert len(result["insights"]) > 0

    assert isinstance(result["low_stock"].shape, tuple)
    assert isinstance(result["dead_stock"].shape, tuple)
    assert isinstance(result["anomalies"].shape, tuple)

    # Print results
    print("\n========== BUSINESS INSIGHTS ==========")

    print("\nCURRENT PERIOD METRICS")
    for name, value in result["current_metrics"].items():
        print(f"{name}: {value:,.2f}")

    print("\nPREVIOUS PERIOD METRICS")
    for name, value in result["previous_metrics"].items():
        print(f"{name}: {value:,.2f}")

    print("\nPERIOD COMPARISON")
    for name, values in result["comparisons"].items():
        print(
            f"{name}: {values['change']:,.2f} "
            f"({values['percentage_change']})"
        )

    print("\nBIGGEST REVENUE CONTRIBUTORS")
    print(result["revenue_contributors"].to_string(index=False))

    print("\nBIGGEST PROFIT CONTRIBUTORS")
    print(result["profit_contributors"].to_string(index=False))

    print("\nLOW STOCK PRODUCTS")
    print(result["low_stock"].to_string(index=False))

    print("\nDEAD STOCK PRODUCTS")
    print(result["dead_stock"].to_string(index=False))

    print("\nANOMALY COUNT")
    print(
        int(result["anomalies"]["is_anomaly"].sum())
        if not result["anomalies"].empty else 0
    )

    print("\nGENERATED INSIGHTS")
    for insight in result["insights"]:
        print("-", insight)

    print("\nALL INSIGHTS TESTS PASSED")


if __name__ == "__main__":
    main()
