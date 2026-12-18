"""Pytest checks for inventory, anomalies, investigation, profit drivers and insights.

Run from the project folder with:  py -m pytest
"""

import pandas as pd
import pytest

from analysis.anomalies import detect_daily_revenue_anomalies, investigate_revenue_anomaly
from analysis.insights import generate_business_insights
from analysis.inventory import (
    detect_dead_stock, detect_low_stock, detect_stockouts, recommend_reorders,
)
from analysis.investigation import investigate_category
from analysis.profit_drivers import (
    calculate_profit_drivers, get_biggest_cost_increases, get_biggest_profit_losers,
)
from core.data import get_data_end, get_products, get_sales
from core.periods import build_period


@pytest.fixture(scope="module")
def periods():
    end = get_data_end()
    p = build_period("Last 30 days vs previous 30 days", end)
    return get_sales(p.cur_start, p.cur_end), get_sales(p.prev_start, p.prev_end)


# ---------- inventory (small hand-made data) ----------

PRODUCTS = pd.DataFrame({
    "product_id": [1, 2, 3, 4],
    "name": ["A", "B", "C", "D"],
    "stock_qty": [0, 3, 50, 5],
    "reorder_level": [5, 5, 10, 5],
})
SALES = pd.DataFrame({
    "product_id": [2, 3, 4],
    "date": pd.to_datetime(["2026-12-10", "2026-12-12", "2026-10-01"]),
    "quantity": [2, 5, 10],
})


def test_stockouts_and_low_stock():
    assert detect_stockouts(PRODUCTS)["product_id"].tolist() == [1]
    assert set(detect_low_stock(PRODUCTS)["product_id"]) == {1, 2, 4}


def test_product_not_sold_recently_is_dead_stock():
    dead = detect_dead_stock(PRODUCTS, SALES, days=30, reference_date="2026-12-14")
    assert 4 in set(dead["product_id"]) and 3 not in set(dead["product_id"])


def test_reorder_quantities_are_positive():
    r = recommend_reorders(PRODUCTS, SALES, coverage_days=14)
    assert (r["reorder_quantity"] > 0).all()


def test_dead_stock_on_sample_data_matches_core():
    end = get_data_end()
    mine = detect_dead_stock(get_products(), get_sales(end - pd.Timedelta(days=59), end),
                             days=60, reference_date=end)
    assert {"Notebook A4", "Hair Oil 100ml", "Sewing Kit"} <= set(mine["name"])


# ---------- anomalies ----------

def test_global_zscore_flags_a_spike():
    dates = pd.date_range("2026-10-01", periods=41)
    qty = [10, 11] * 20 + [60]
    sales = pd.DataFrame({"date": dates, "quantity": qty, "unit_price": 100})
    out = detect_daily_revenue_anomalies(sales)
    assert out["is_anomaly"].sum() == 1 and out.iloc[-1]["is_anomaly"]


def test_anomaly_investigation_percentages_are_sane():
    end = get_data_end()
    sales = get_sales(end - pd.Timedelta(days=179), end)
    r = investigate_revenue_anomaly(sales, "2026-11-05", top_n=10)
    assert (r["contribution_percentage"] >= 0).all()
    assert r["contribution_percentage"].sum() <= 100.000001


# ---------- investigation ----------

def test_category_investigation_finds_snack_decline(periods):
    r = investigate_category(*periods, "snacks")
    assert r["found"] and r["summary"]["revenue_change"] < 0
    assert {"Chocolate Box", "Namkeen 400g"} <= set(r["biggest_revenue_losers"].index)


def test_unknown_category_is_reported(periods):
    assert investigate_category(*periods, "Toys")["found"] is False


# ---------- profit drivers ----------

def test_profit_effects_reconcile(periods):
    d = calculate_profit_drivers(*periods)
    assert d["unexplained_difference"].abs().max() < 1e-6


def test_oil_is_the_biggest_cost_increase(periods):
    assert get_biggest_cost_increases(*periods).iloc[0]["product_name"] == "Sunflower Oil 1L"
    assert not get_biggest_profit_losers(*periods).empty


# ---------- insights summary ----------

def test_business_insights_summary(periods):
    end = get_data_end()
    out = generate_business_insights(
        *periods, products=get_products(),
        historical_sales=get_sales(end - pd.Timedelta(days=179), end),
        reference_date=end,
    )
    assert out["insights"][0].startswith("Revenue decreased")
    assert out["comparisons"]["revenue"]["percentage_change"] < 0
