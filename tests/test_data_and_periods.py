import pandas as pd

from core.data import get_dead_stock, get_low_stock, get_sales
from core.periods import build_period

AS_OF = "2026-12-08"


def test_last_30_days_ranges():
    p = build_period("Last 30 days vs previous 30 days", AS_OF)
    assert p.cur_end == pd.Timestamp(AS_OF)
    assert p.cur_days == 30
    assert p.prev_end == p.cur_start - pd.Timedelta(days=1)
    assert (p.prev_end - p.prev_start).days == 29


def test_this_month_vs_last_month():
    p = build_period("This month vs last month", AS_OF)
    assert p.cur_start == pd.Timestamp("2026-12-01")
    assert p.prev_start == pd.Timestamp("2026-11-01")
    assert p.prev_end == pd.Timestamp("2026-11-08")


def test_different_periods_give_different_numbers():
    a = build_period("Last 7 days vs previous 7 days", AS_OF)
    b = build_period("Last 30 days vs previous 30 days", AS_OF)
    rev_a = get_sales(a.cur_start, a.cur_end)["revenue"].sum()
    rev_b = get_sales(b.cur_start, b.cur_end)["revenue"].sum()
    assert rev_a != rev_b


def test_sales_columns_and_dates():
    p = build_period("Last 7 days vs previous 7 days", AS_OF)
    df = get_sales(p.cur_start, p.cur_end)
    assert {"product_name", "category", "revenue", "profit"} <= set(df.columns)
    assert df["date"].min() >= p.cur_start and df["date"].max() <= p.cur_end


def test_inventory_helpers():
    assert not get_low_stock().empty
    assert "Notebook A4" in set(get_dead_stock(60)["name"])
