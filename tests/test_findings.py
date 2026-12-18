"""Tests for the detectors and the findings engine.

Run from the project folder with:  py -m pytest
"""

import pandas as pd
import pytest

from analysis.anomalies import detect_daily_anomalies, detect_stockout_gaps
from analysis.findings import generate_findings
from analysis.profit_drivers import calculate_profit_drivers
from core.data import (
    get_data_end, get_dead_stock, get_products, get_purchases, get_sales,
)
from core.formatting import inr
from core.periods import build_period

REQUIRED_KEYS = {
    "type", "severity", "title", "metric", "change_amount", "change_percent",
    "share_of_total_change", "evidence", "recommendation", "impact",
}


@pytest.fixture(scope="module")
def findings():
    end = get_data_end()
    p = build_period("Last 30 days vs previous 30 days", end)
    cur = get_sales(p.cur_start, p.cur_end)
    prev = get_sales(p.prev_start, p.prev_end)
    return generate_findings(
        p, cur, prev,
        history=get_sales("2000-01-01", end),
        products=get_products(),
        purchases=get_purchases("2000-01-01", end),
        dead_stock=get_dead_stock(60),
    )


def titles(findings, type_):
    return [f["title"] for f in findings if f["type"] == type_]


# ---------- the engine finds the planted causes ----------

def test_every_finding_has_the_agreed_fields(findings):
    assert findings
    assert all(set(f) == REQUIRED_KEYS for f in findings)


def test_findings_are_sorted_by_priority(findings):
    order = {"high": 0, "medium": 1, "low": 2}
    ranks = [order[f["severity"]] for f in findings]
    assert ranks == sorted(ranks)


def test_summary_mentions_festival_slowdown(findings):
    summary = next(f for f in findings if f["type"] == "summary")
    assert "Diwali" in summary["evidence"]


def test_tea_stockout_found(findings):
    assert any("Tea 500g" in t for t in titles(findings, "stockout"))


def test_oil_margin_squeeze_found(findings):
    assert any("Sunflower Oil" in t for t in titles(findings, "margin"))


def test_wheat_flour_price_cut_found(findings):
    assert any("Wheat Flour" in t and "cut" in t for t in titles(findings, "price_change"))


def test_dead_stock_found(findings):
    assert titles(findings, "dead_stock")


# ---------- detectors on small synthetic data ----------

def _history(units_by_day, price=100):
    days = pd.date_range("2026-10-01", periods=len(units_by_day))
    return pd.DataFrame({
        "date": days, "product_id": 1,
        "quantity": units_by_day, "revenue": [u * price for u in units_by_day],
    })


PRODUCTS = pd.DataFrame({"product_id": [1], "name": ["Item"], "stock_qty": [20]})
NO_PURCHASES = pd.DataFrame(columns=["product_id", "date"])


def test_stockout_needs_a_restock_to_count():
    units = [3] * 20 + [0] * 5 + [3] * 5
    history = _history(units)
    as_of = history["date"].max()
    restock = pd.DataFrame({"product_id": [1], "date": [pd.Timestamp("2026-10-26")]})
    assert len(detect_stockout_gaps(history, restock, PRODUCTS, as_of)) == 1
    # Same gap without a restock is dead stock or seasonal, not a stock-out.
    assert detect_stockout_gaps(history, NO_PURCHASES, PRODUCTS, as_of).empty


def test_daily_spike_is_flagged():
    values = [950, 1050] * 20 + [5000]
    history = pd.DataFrame({
        "date": pd.date_range("2026-10-01", periods=len(values)),
        "revenue": values,
    })
    odd = detect_daily_anomalies(history, history["date"].max(), report_days=5)
    assert len(odd) == 1 and odd.iloc[0]["direction"] == "high"


def test_profit_effects_add_up_exactly():
    end = get_data_end()
    p = build_period("Last 30 days vs previous 30 days", end)
    d = calculate_profit_drivers(get_sales(p.cur_start, p.cur_end), get_sales(p.prev_start, p.prev_end))
    assert d["unexplained_difference"].abs().max() < 1e-6
    oil = d.set_index("product_name").loc["Sunflower Oil 1L"]
    assert oil["cost_effect"] < 0 and abs(oil["price_effect"]) < 1e-6


def test_inr_uses_indian_grouping():
    assert inr(250000) == "₹2,50,000"
    assert inr(-4500) == "-₹4,500"
