
import pandas as pd

from analysis.contributions import calculate_contributions
from analysis.inventory import detect_low_stock, detect_dead_stock
from analysis.anomalies import detect_daily_revenue_anomalies


def _calculate_metrics(sales):
    """Calculate basic business metrics from sales data."""

    if sales.empty:
        return {
            "revenue": 0.0,
            "profit": 0.0,
            "quantity": 0,
            "orders": 0,
            "profit_margin": 0.0,
        }

    revenue = (sales["quantity"] * sales["unit_price"]).sum()
    profit = (
        sales["quantity"] *
        (sales["unit_price"] - sales["unit_cost"])
    ).sum()

    quantity = sales["quantity"].sum()
    orders = sales["sale_id"].nunique() if "sale_id" in sales.columns else len(sales)

    margin = (profit / revenue * 100) if revenue != 0 else 0.0

    return {
        "revenue": float(revenue),
        "profit": float(profit),
        "quantity": int(quantity),
        "orders": int(orders),
        "profit_margin": float(margin),
    }


def _compare_metrics(current, previous):
    """Compare current and previous period metrics."""

    comparison = {}

    for metric in current:
        current_value = current[metric]
        previous_value = previous[metric]

        change = current_value - previous_value

        if previous_value != 0:
            percentage_change = (change / abs(previous_value)) * 100
        else:
            percentage_change = None

        comparison[metric] = {
            "current": current_value,
            "previous": previous_value,
            "change": float(change),
            "percentage_change": (
                float(percentage_change)
                if percentage_change is not None else None
            ),
        }

    return comparison


def _format_change(name, result):
    """Create a readable summary of a metric change."""

    change = result["change"]
    percentage = result["percentage_change"]

    if percentage is None:
        percentage_text = "percentage change unavailable"
    else:
        percentage_text = f"{abs(percentage):.2f}%"

    if change < 0:
        direction = "decreased"
    elif change > 0:
        direction = "increased"
    else:
        direction = "remained unchanged"

    return (
        f"{name.capitalize()} {direction} by "
        f"₹{abs(change):,.2f} ({percentage_text})."
        if name in ("revenue", "profit")
        else f"{name.capitalize()} {direction} by "
             f"{abs(change):,.2f} ({percentage_text})."
    )


def generate_business_insights(
    current_sales,
    previous_sales,
    products=None,
    historical_sales=None,
    reference_date=None,
    top_n=5,
    dead_stock_days=60,
):
    """
    Generate evidence-based business insights.

    Parameters
    ----------
    current_sales : DataFrame
        Sales data for the current comparison period.

    previous_sales : DataFrame
        Sales data for the previous comparison period.

    products : DataFrame, optional
        Current product and inventory information.

    historical_sales : DataFrame, optional
        Wider sales history used for anomaly and dead-stock detection.

    reference_date : date or string, optional
        Reference date for dead-stock detection.

    top_n : int
        Number of biggest product contributors to return.

    dead_stock_days : int
        Number of days without sales used to identify dead stock.

    Returns
    -------
    dict
        Structured metrics, comparisons, product contributors,
        inventory findings, anomalies and readable insights.
    """

    if top_n < 1:
        raise ValueError("top_n must be at least 1.")

    if dead_stock_days < 1:
        raise ValueError("dead_stock_days must be at least 1.")

    current_metrics = _calculate_metrics(current_sales)
    previous_metrics = _calculate_metrics(previous_sales)

    comparisons = _compare_metrics(
        current_metrics,
        previous_metrics,
    )

    insights = []

    # Revenue and profit summaries
    insights.append(_format_change("revenue", comparisons["revenue"]))
    insights.append(_format_change("profit", comparisons["profit"]))

    # Product contribution analysis
    revenue_contributors = calculate_contributions(
        current_sales,
        previous_sales,
        group_by="product_name",
        metric="revenue",
        top_n=top_n,
    )

    profit_contributors = calculate_contributions(
        current_sales,
        previous_sales,
        group_by="product_name",
        metric="profit",
        top_n=top_n,
    )

    biggest_revenue_loser = None

    if not revenue_contributors.empty:
        biggest_revenue_loser = revenue_contributors.iloc[0].to_dict()

        if biggest_revenue_loser["change"] < 0:
            insights.append(
                f"{biggest_revenue_loser['product_name']} had the "
                f"largest negative product-level revenue contribution, "
                f"with a decline of "
                f"₹{abs(biggest_revenue_loser['change']):,.2f}."
            )

    biggest_profit_loser = None

    if not profit_contributors.empty:
        biggest_profit_loser = profit_contributors.iloc[0].to_dict()

        if biggest_profit_loser["change"] < 0:
            insights.append(
                f"{biggest_profit_loser['product_name']} had the "
                f"largest negative product-level profit contribution, "
                f"with a decline of "
                f"₹{abs(biggest_profit_loser['change']):,.2f}."
            )

    # Inventory analysis
    low_stock = pd.DataFrame()
    dead_stock = pd.DataFrame()

    if products is not None:
        low_stock = detect_low_stock(products)

        if not low_stock.empty:
            insights.append(
                f"{len(low_stock)} products are currently at or below "
                f"their reorder levels."
            )
        else:
            insights.append("No products are currently below their reorder levels.")

        if historical_sales is not None:
            dead_stock = detect_dead_stock(
                products,
                historical_sales,
                days=dead_stock_days,
                reference_date=reference_date,
            )

            if not dead_stock.empty:
                insights.append(
                    f"{len(dead_stock)} products have had no recorded "
                    f"sales in the last {dead_stock_days} days."
                )
            else:
                insights.append(
                    f"No dead-stock products were detected using the "
                    f"{dead_stock_days}-day threshold."
                )

    # Revenue anomaly detection
    anomalies = pd.DataFrame()

    if historical_sales is not None and not historical_sales.empty:
        anomalies = detect_daily_revenue_anomalies(historical_sales)

        anomaly_count = (
            int(anomalies["is_anomaly"].sum())
            if "is_anomaly" in anomalies.columns else 0
        )

        insights.append(
            f"{anomaly_count} unusual daily revenue events were detected "
            f"in the supplied historical sales data."
        )

    return {
        "current_metrics": current_metrics,
        "previous_metrics": previous_metrics,
        "comparisons": comparisons,
        "revenue_contributors": revenue_contributors,
        "profit_contributors": profit_contributors,
        "biggest_revenue_loser": biggest_revenue_loser,
        "biggest_profit_loser": biggest_profit_loser,
        "low_stock": low_stock,
        "dead_stock": dead_stock,
        "anomalies": anomalies,
        "insights": insights,
    }
