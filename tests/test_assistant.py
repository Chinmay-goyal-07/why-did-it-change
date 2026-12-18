"""Tests for the AI assistant page (pages/ai_assistant.py).

The page runs Streamlit code when imported, so Streamlit is replaced by a
stub while it loads. Run from the project folder with:  py -m pytest
"""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

PAGE = Path(__file__).resolve().parent.parent / "pages" / "ai_assistant.py"


class _SessionState(dict):
    __getattr__ = dict.get

    def __setattr__(self, key, value):
        self[key] = value


@pytest.fixture(scope="module")
def assistant():
    st = MagicMock()
    st.cache_data = lambda *a, **k: (lambda f: f)
    st.session_state = _SessionState()
    st.columns = lambda n, **k: [MagicMock() for _ in range(n)]
    st.chat_input = lambda *a, **k: None
    stubs = {"streamlit": st, "plotly": MagicMock(), "plotly.express": MagicMock()}
    with patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location("assistant_page_under_test", PAGE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        ctx = SimpleNamespace(**module.load_context())
    return module, ctx


def route(assistant, question):
    module, ctx = assistant
    return module.route_question(question, ctx.product_names, ctx.category_names)


def ask(assistant, question):
    module, ctx = assistant
    return module.answer_question(question, ctx)


# ---------- routing ----------

def test_full_product_name_routes_to_that_product(assistant):
    r = route(assistant, "Why did Tea 500g sales drop?")
    assert r.handler == "product" and r.products == ["Tea 500g"]


@pytest.mark.parametrize("question, product", [
    ("Why did Tea sales drop?", "Tea 500g"),
    ("Did the price of Sunflower Oil change?", "Sunflower Oil 1L"),
    ("how is milk selling", "Milk 1L"),
])
def test_everyday_names_without_pack_size_find_the_product(assistant, question, product):
    r = route(assistant, question)
    assert r.handler == "product" and r.products == [product]


def test_misspelt_name_asks_instead_of_guessing(assistant):
    r = route(assistant, "Gift Box Asorted sales")
    assert r.handler == "clarify" and "Gift Box Assorted" in r.suggestions


def test_off_topic_question_gets_the_help_text(assistant):
    assert "I can answer questions about" in ask(assistant, "what is the weather")


def test_answer_question_never_raises(assistant):
    for q in ["", "???", "a" * 500, "drop table sales", "Why did Toys sales fall?"]:
        assert isinstance(ask(assistant, q), str)


# ---------- the numbers ----------

def test_revenue_answer_matches_the_app_numbers(assistant):
    a = ask(assistant, "Why did my sales decrease this month?")
    assert "-₹64,604" in a and "Gift Box Assorted" in a


def test_margin_split_reconciles(assistant):
    module, ctx = assistant
    bridge = module.margin_bridge(ctx.product_profit)
    change = ctx.insights["comparisons"]["profit_margin"]["change"]
    assert bridge["rate_pp"] + bridge["mix_pp"] == pytest.approx(change)


def test_category_profit_effects_are_summed_from_products(assistant):
    module, ctx = assistant
    row = module._category_profit_row(ctx, "Grocery")
    products = ctx.products.loc[ctx.products["category"] == "Grocery", "name"]
    like_for_like = ctx.product_profit[ctx.product_profit["product_name"].isin(products)]
    assert row["price_effect"] == pytest.approx(like_for_like["price_effect"].sum())
    assert row["cost_effect"] == pytest.approx(like_for_like["cost_effect"].sum())
    # Only Wheat Flour and Toor Dal changed price; a mix-driven figure would be about +8,000.
    assert abs(row["price_effect"]) < 1500
    assert abs(row["unexplained_difference"]) < 1e-6


# ---------- what the findings engine adds ----------

def test_tea_answer_reports_the_stockout(assistant):
    a = ask(assistant, "Why did Tea sales drop?")
    assert "ran out of stock for 8 days" in a
    assert "cannot establish whether a stockout occurred" not in a


def test_festival_slowdown_is_mentioned_for_the_revenue_drop(assistant):
    assert "Diwali" in ask(assistant, "Why did my sales decrease this month?")


def test_margin_answer_names_the_oil_cost_rise(assistant):
    a = ask(assistant, "What caused my profit margin to decrease?")
    assert "Sunflower Oil 1L" in a and "₹121 to ₹131" in a
