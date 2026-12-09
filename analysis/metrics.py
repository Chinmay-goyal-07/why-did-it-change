
"""Core business metrics and period-over-period comparisons."""

import pandas as pd


def calculate_metrics(sales: pd.DataFrame) -> dict:
    """
    Calculate business metrics from a sales DataFrame.

    Expected columns:
    quantity, revenue, profit
    Optional column: sale_id
    """

    if sales.empty:
        return {
            "revenue": 0.0,
            "profit": 0.0,
            "quantity": 0,
            "orders": 0,
            "profit_margin": 0.0,
        }
    missing = {"revenue", "profit", "quantity"} - set(sales.columns)
    if missing:
        raise ValueError(f"Missing columns: {missing}")
        
    revenue = float(sales["revenue"].sum())
    profit = float(sales["profit"].sum())
    quantity = int(sales["quantity"].sum())

    # Count unique orders if sale IDs are available.
    orders = (
        int(sales["sale_id"].nunique())
        if "sale_id" in sales.columns
        else len(sales)
    )

    profit_margin = (profit / revenue * 100) if revenue else 0.0

    return {
        "revenue": revenue,
        "profit": profit,
        "quantity": quantity,
        "orders": orders,
        "profit_margin": profit_margin,
    }


def compare_values(current: float, previous: float) -> dict:
    """Calculate absolute and percentage change."""

    change = current - previous

    if previous == 0:
        percentage_change = 0.0 if current == 0 else None
    else:
        percentage_change = (change / abs(previous)) * 100

    return {
        "current": current,
        "previous": previous,
        "change": change,
        "percentage_change": percentage_change,
    }


def compare_periods(
    current_sales: pd.DataFrame,
    previous_sales: pd.DataFrame,
) -> dict:
    """Compare business performance across two periods."""

    current = calculate_metrics(current_sales)
    previous = calculate_metrics(previous_sales)

    comparison = {}

    for metric in ["revenue", "profit", "quantity", "orders"]:
        comparison[metric] = compare_values(
            current[metric],
            previous[metric],
        )

    # Margin change is expressed in percentage points.
    comparison["profit_margin"] = {
        "current": current["profit_margin"],
        "previous": previous["profit_margin"],
        "change": (
            current["profit_margin"] - previous["profit_margin"]
        ),
    }

    return comparison
