"""Checks for the analysis package against the sample data.

The sample data has planted causes (see data/generate_sample.py), so these
tests also confirm the engine finds them.
Run from the project folder with:  py -m pytest
"""

import pandas as pd
import pytest

from analysis.contributions import calculate_contributions, get_biggest_losers
from analysis.drivers import calculate_revenue_drivers
from analysis.metrics import calculate_metrics, compare_periods
from core.data import get_data_end, get_sales


@pytest.fixture(scope="module")
def periods():
    end = get_data_end()
    cur_start = end - pd.Timedelta(days=29)
    prev_end = cur_start - pd.Timedelta(days=1)
    prev_start = prev_end - pd.Timedelta(days=29)
    return get_sales(cur_start, end), get_sales(prev_start, prev_end)


# ---------- metrics ----------

def test_metrics_empty_frame_returns_zeros():
    assert calculate_metrics(pd.DataFrame())["revenue"] == 0.0


def test_metrics_missing_columns_raise_clear_error():
    with pytest.raises(ValueError):
        calculate_metrics(pd.DataFrame({"revenue": [1]}))


def test_revenue_and_margin_fall_in_last_30_days(periods):
    cmp = compare_periods(*periods)
    assert cmp["revenue"]["percentage_change"] < -10
    assert cmp["profit_margin"]["change"] < 0  # margin squeeze (e.g. oil cost rise)


# ---------- contributions ----------

def test_contribution_changes_add_up_to_total(periods):
    cur, prev = periods
    full = calculate_contributions(cur, prev, top_n=10**9)
    total = cur["revenue"].sum() - prev["revenue"].sum()
    assert full["change"].sum() == pytest.approx(total)
    assert full["share_of_total_change"].sum() == pytest.approx(100)


def test_planted_decliners_are_found(periods):
    losers = set(get_biggest_losers(*periods, top_n=6)["product_name"])
    assert {"Gift Box Assorted", "Tea 500g", "Diya Pack"} <= losers


# ---------- drivers ----------

def test_volume_plus_price_explains_revenue_change(periods):
    d = calculate_revenue_drivers(*periods)
    assert d["unexplained_difference"].abs().max() < 1e-6
    assert (d["volume_effect"] + d["price_effect"]).sum() == pytest.approx(
        d["revenue_change"].sum()
    )


def test_price_effect_detected_when_price_changes(periods):
    cur, prev = periods
    cur = cur.copy()
    mask = cur["product_name"] == "Basmati Rice 5kg"
    cur.loc[mask, "unit_price"] += 30
    cur["revenue"] = cur["quantity"] * cur["unit_price"]

    d = calculate_revenue_drivers(cur, prev).set_index("product_name")
    units = cur.loc[mask, "quantity"].sum()
    assert d.loc["Basmati Rice 5kg", "price_effect"] == pytest.approx(30 * units)
