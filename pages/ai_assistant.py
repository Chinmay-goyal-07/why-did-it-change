"""AI Business Assistant for "Why Did It Change?".

This is a deterministic, rules-based assistant. It is NOT an LLM: every answer
is computed with pandas by the modules in ``analysis/`` and then written out as
text from fixed templates. Nothing in a reply is invented.

How a question is answered
--------------------------
1. ``route_question`` normalises the question and looks for real product and
   category names from the data (longest name first, so overlapping names such
   as "Rice" / "Basmati Rice" resolve correctly). Names are found BEFORE any
   keyword such as "sales" or "revenue", so a question about a named product
   can never fall through to the shop-wide revenue answer.
2. If no name is found, keywords pick a shop-wide handler in a fixed priority
   order (see ``route_question``).
3. The chosen handler formats results from the existing analysis modules.

Every comparison is the latest 30 days against the 30 days before them.
"""

import difflib
import logging
import re
from dataclasses import dataclass, field
from types import SimpleNamespace

import pandas as pd
import streamlit as st

from analysis.anomalies import investigate_revenue_anomaly
from analysis.contributions import (
    calculate_contributions,
    get_biggest_gainers,
    get_biggest_losers,
)
from analysis.drivers import calculate_revenue_drivers
from analysis.findings import generate_findings
from analysis.insights import generate_business_insights
from analysis.inventory import recommend_reorders
from analysis.investigation import investigate_category
from analysis.profit_drivers import (
    calculate_profit_drivers,
    get_biggest_cost_increases,
)
from core.data import get_data_end, get_dead_stock, get_products, get_purchases, get_sales
from ui.components import inr, page_header

logger = logging.getLogger(__name__)


# --------------------------------------------------
# SETTINGS
# --------------------------------------------------

PERIOD_DAYS = 30          # length of the current and the previous window
HISTORY_DAYS = 180        # history used for anomalies, dead stock, last-sale dates
DEAD_STOCK_DAYS = 60      # "not selling" threshold used by analysis/inventory.py
TOP_N = 5                 # rows shown in ranked lists
MAX_ENTITIES = 3          # most products / categories answered in one reply
FUZZY_CUTOFF = 0.88       # similarity needed to suggest a misspelt name
DATA_IS_SAMPLE = True     # set to False once the app runs on real shop data

SUGGESTIONS = [
    "Why did my sales decrease this month?",
    "Which products are not selling?",
    "Which products should I restock?",
    "What caused my profit margin to decrease?",
]

REQUIRED_SALES_COLUMNS = {
    "sale_id", "date", "product_id", "quantity", "unit_price", "unit_cost",
    "product_name", "category", "revenue", "profit",
}
REQUIRED_PRODUCT_COLUMNS = {
    "product_id", "name", "category", "stock_qty", "reorder_level",
}

CAUSE_NOTE = (
    "*These figures show what changed and by how much. They do not, on their "
    "own, establish why it changed.*"
)


# --------------------------------------------------
# FORMATTING HELPERS
# --------------------------------------------------

def _missing(value) -> bool:
    return value is None or pd.isna(value)


def _money(value) -> str:
    """Whole-rupee amount with Indian digit grouping (uses ui.components.inr)."""
    return "n/a" if _missing(value) else inr(float(value))


def _signed_money(value) -> str:
    if _missing(value):
        return "n/a"
    return f"+{inr(float(value))}" if round(float(value)) > 0 else inr(float(value))


def _unit(value) -> str:
    """Per-unit amount, keeping paise."""
    return "n/a" if _missing(value) else f"₹{float(value):,.2f}"


def _signed_unit(value) -> str:
    if _missing(value):
        return "n/a"
    value = float(value)
    return f"+₹{value:,.2f}" if value > 0.005 else (
        f"-₹{abs(value):,.2f}" if value < -0.005 else "₹0.00"
    )


def _pct(value) -> str:
    return "n/a" if _missing(value) else f"{float(value):+.1f}%"


def _pct_change(current, previous):
    """Percentage change, or None when there is no base to compare with."""
    if _missing(current) or _missing(previous) or previous == 0:
        return None
    return (current - previous) / abs(previous) * 100


def _paren_pct(current, previous) -> str:
    """" (+12.0%)" for headlines, or nothing when there is no previous base."""
    value = _pct_change(current, previous)
    return "" if value is None else f" ({_pct(value)})"


def _moved(delta, up="rose", down="fell", flat="did not change") -> str:
    if _missing(delta) or abs(delta) < 0.005:
        return flat
    return up if delta > 0 else down


def _date(ts) -> str:
    return f"{ts.day} {ts:%b %Y}"


def _table(headers, rows, left=1) -> list[str]:
    """Markdown table. `left` is the number of left-aligned leading columns,
    or a set of column indexes to left-align; the rest are right-aligned."""
    left_set = set(range(left)) if isinstance(left, int) else set(left)

    def clean(cell):
        return str(cell).replace("|", "\\|")

    divider = "|" + "|".join(
        "---" if i in left_set else "---:" for i in range(len(headers))
    ) + "|"
    lines = ["| " + " | ".join(clean(h) for h in headers) + " |", divider]
    lines += ["| " + " | ".join(clean(c) for c in row) + " |" for row in rows]
    return lines


def _lookup(frame: pd.DataFrame, column: str, value):
    """First row of `frame` where `column == value`, or None."""
    if frame is None or frame.empty or column not in frame.columns:
        return None
    hit = frame[frame[column] == value]
    return None if hit.empty else hit.iloc[0]


# --------------------------------------------------
# LOAD DATA AND RUN THE EXISTING ANALYSIS MODULES ONCE
# --------------------------------------------------

@st.cache_data(show_spinner=False)
def load_context() -> dict:
    """Load sales and products, then run the analysis modules once."""

    end = get_data_end()
    current_start = end - pd.Timedelta(days=PERIOD_DAYS - 1)
    previous_end = current_start - pd.Timedelta(days=1)
    previous_start = previous_end - pd.Timedelta(days=PERIOD_DAYS - 1)
    history_start = end - pd.Timedelta(days=HISTORY_DAYS - 1)

    current = get_sales(current_start, end)
    previous = get_sales(previous_start, previous_end)
    history = get_sales(history_start, end)
    products = get_products()

    for label, frame, required in [
        ("sales", history, REQUIRED_SALES_COLUMNS),
        ("products", products, REQUIRED_PRODUCT_COLUMNS),
    ]:
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"{label} data is missing columns: {sorted(missing)}")

    insights = generate_business_insights(
        current_sales=current,
        previous_sales=previous,
        products=products,
        historical_sales=history,
        reference_date=end,
        top_n=TOP_N,
        dead_stock_days=DEAD_STOCK_DAYS,
    )

    # Data coverage: separate "no sales" from "no data for those days".
    data_start = history["date"].min() if not history.empty else None

    def covered_days(start, stop) -> int:
        if data_start is None or data_start > stop:
            return 0
        return max(0, (stop - max(start, data_start)).days + 1)

    coverage_warnings = []
    for label, start, stop in [
        ("previous", previous_start, previous_end),
        ("latest", current_start, end),
    ]:
        days = covered_days(start, stop)
        if days < PERIOD_DAYS:
            first = _date(data_start) if data_start is not None else "an unknown date"
            coverage_warnings.append(
                f"⚠️ Sales data begins on {first}, so the {label} period has "
                f"data for only {days} of {PERIOD_DAYS} days. Changes may be "
                f"overstated."
            )

    # Findings engine: stock-out gaps, festival effects and price verdicts.
    window = SimpleNamespace(
        cur_start=current_start, cur_end=end,
        prev_start=previous_start, prev_end=previous_end, cur_days=PERIOD_DAYS,
    )
    findings = generate_findings(
        window, current, previous, history, products,
        get_purchases("2000-01-01", end), get_dead_stock(DEAD_STOCK_DAYS),
    )

    return {
        "findings": findings,
        "end": end,
        "current_start": current_start,
        "previous_start": previous_start,
        "previous_end": previous_end,
        "data_days": (end - data_start).days + 1 if data_start is not None else 0,
        "coverage_warnings": coverage_warnings,
        "current": current,
        "previous": previous,
        "history": history,
        "products": products,
        "insights": insights,
        "product_profit": calculate_profit_drivers(current, previous, "product_name"),
        "category_profit": calculate_profit_drivers(current, previous, "category"),
        "product_revenue": calculate_revenue_drivers(current, previous, "product_name"),
        "category_revenue": calculate_revenue_drivers(current, previous, "category"),
        "cost_increases": get_biggest_cost_increases(
            current, previous, "product_name", top_n=TOP_N
        ),
        # Names come from the data, never from a hardcoded list.
        "product_names": sorted(products["name"].dropna().astype(str).unique()),
        "category_names": sorted(products["category"].dropna().astype(str).unique()),
    }


# --------------------------------------------------
# ENTITY DETECTION (product and category names)
# --------------------------------------------------

def normalise(text) -> str:
    """Lower-case, strip punctuation, collapse spaces ("isn't" -> "isn t")."""
    text = re.sub(r"[\W_]+", " ", str(text).casefold())
    return re.sub(r"\s+", " ", text).strip()


def _name_pattern(normalised_name: str) -> str:
    """Whole-word regex for a name, tolerating a simple plural ("gift"/"gifts")."""
    words = normalised_name.split()
    last = words[-1]
    if len(last) > 3 and last.endswith("s"):
        last = last[:-1]
    escaped = [re.escape(w) for w in words[:-1]] + [re.escape(last)]
    return r"\b" + r"\s+".join(escaped) + r"s?\b"


SIZE_TOKEN = re.compile(r"^\d+(?:\.\d+)?(?:kg|gm|g|ltr|l|ml|pcs?)$")


def _short_aliases(product_names) -> dict:
    """Everyday names without the pack size: "Tea 500g" -> "tea".

    Only aliases that point at exactly one product are used, so an ambiguous
    word never picks a product by itself.
    """
    found: dict[str, list[str]] = {}
    for name in product_names:
        words = normalise(name).split()
        while words and SIZE_TOKEN.match(words[-1]):
            words.pop()
        alias = " ".join(words)
        if alias and alias != normalise(name):
            found.setdefault(alias, []).append(name)
    return {a: names[0] for a, names in found.items()
            if len(names) == 1 and a not in STOPWORDS}


def find_entities(question: str, product_names, category_names):
    """Return (products, categories) named in the question.

    Longest names are matched first and each match is blanked out, so a short
    name that sits inside a longer one ("Rice" inside "Basmati Rice") is not
    matched a second time. Products are checked before categories on ties.
    """
    text = f" {normalise(question)} "
    candidates = [("product", n, normalise(n)) for n in product_names]
    candidates += [("product", full, alias)
                   for alias, full in _short_aliases(product_names).items()]
    candidates += [("category", n, normalise(n)) for n in category_names]
    candidates.sort(key=lambda c: len(c[2]), reverse=True)

    products, categories = [], []
    for kind, name, norm in candidates:
        if not norm:
            continue
        matches = list(re.finditer(_name_pattern(norm), text))
        if not matches:
            continue
        for m in matches:
            text = text[:m.start()] + " " * (m.end() - m.start()) + text[m.end():]
        target = products if kind == "product" else categories
        if name not in target:
            target.append(name)
    return products, categories


# Words that are part of the vocabulary of questions, not of product names.
STOPWORDS = set("""
a an the and or of in on for to is are was were did do does why what which who how when my me i we our your this
that these those it its with by from any there than has have had be been give show tell compare comparison vs
versus caused cause because reason change changed changes increase increased decrease decreased decline declined
drop dropped fall fell rise rose lower higher month week last latest previous current period shop store business
performance overview summary summarise summarize sales sale revenue profit profits margin margins cost costs price
prices unit units quantity stock inventory restock products product category categories item items average selling
sold sell unusual anomaly anomalies days day most biggest top lost stopped stop not no so much many more less
between above below up down out into about over under here can could should would will please explain list find
""".split())


def suggest_entities(question: str, product_names, category_names, limit: int = 4,
                     min_words: int = 1):
    """Close-but-not-exact names, used to ask the user to clarify.

    Only called when no product matched exactly. It never picks a match itself.
    With min_words=2 only multi-word phrases count (a lone word such as "gift"
    is too weak to override an exact category match).
    """
    tokens = normalise(question).split()
    names = list(product_names) + list(category_names)
    norm = {name: normalise(name) for name in names}
    suggestions: list[str] = []

    def add(name):
        if name not in suggestions:
            suggestions.append(name)

    # Partial names: "gift box" -> every name containing those words together.
    for size in (3, 2):
        for i in range(len(tokens) - size + 1):
            gram = tokens[i:i + size]
            if any(t in STOPWORDS for t in gram):
                continue
            phrase = " ".join(gram)
            for name in names:
                if f" {phrase} " in f" {norm[name]} ":
                    add(name)
    if min_words <= 1:
        for token in tokens:
            if len(token) >= 4 and token not in STOPWORDS:
                for name in names:
                    if token in norm[name].split():
                        add(name)

    # Likely typos: only for reasonably long names, to avoid "price" ~ "Rice".
    for name in names:
        words = norm[name].split()
        if len(norm[name]) < 6 or len(words) < min_words:
            continue
        size = len(words)
        for i in range(len(tokens) - size + 1):
            gram = tokens[i:i + size]
            if any(t in STOPWORDS for t in gram):
                continue
            ratio = difflib.SequenceMatcher(None, " ".join(gram), norm[name]).ratio()
            if ratio >= FUZZY_CUTOFF:
                add(name)
    return suggestions[:limit]


# --------------------------------------------------
# QUESTION ROUTING
# --------------------------------------------------

def _kw(*alternatives: str) -> re.Pattern:
    return re.compile(r"\b(?:" + "|".join(alternatives) + r")\b")


# Applied to normalised text (lower case, no punctuation).
KW_MARGIN = _kw(r"margins?")
KW_PROFIT = _kw(r"profits?", r"profitab\w*", r"earnings?")
KW_COST = _kw(r"costs?", r"costing", r"expensive")
KW_PRICE = _kw(r"prices?", r"priced", r"pricing")
KW_NOT_SELLING = _kw(
    r"not selling", r"isn t selling", r"aren t selling", r"stopped selling",
    r"stop selling", r"stopped sell\w*", r"no longer sell\w*", r"dead stock",
    r"dead inventory", r"slow movers?", r"slow moving", r"not moving",
    r"unsold", r"no sales", r"never sold", r"haven t sold", r"hasn t sold",
    r"not sold", r"not being sold",
)
KW_STOCK = _kw(
    r"restock\w*", r"reorder\w*", r"re order\w*", r"stock\w*", r"inventory",
    r"running out", r"run out", r"replenish\w*", r"shortages?",
)
KW_ANOMALY = _kw(
    r"anomal\w*", r"unusual\w*", r"outliers?", r"spikes?", r"abnormal\w*",
    r"irregular\w*",
)
KW_SALES = _kw(r"sales?", r"revenues?", r"turnover", r"income", r"takings")
KW_QUANTITY = _kw(r"quantit\w*", r"volumes?", r"units?")
KW_OVERVIEW = _kw(
    r"overview", r"summar\w*", r"performance", r"snapshot", r"how am i doing",
    r"how is my (?:business|shop|store)", r"how s my (?:business|shop|store)",
)
KW_CATEGORY = _kw(r"categor(?:y|ies)")
KW_PRODUCTS = _kw(r"products?", r"items?", r"skus?")
KW_DECLINE = _kw(
    r"declin\w*", r"decreas\w*", r"drops?", r"dropped", r"fell", r"fall\w*",
    r"lost", r"loser\w*", r"biggest", r"worst", r"lowest", r"most",
)


@dataclass
class Route:
    """The handler chosen for a question, plus what it needs."""

    handler: str
    products: list = field(default_factory=list)
    categories: list = field(default_factory=list)
    focus: str = "overview"
    suggestions: list = field(default_factory=list)


def detect_focus(q: str) -> str:
    """Which metric a named product / category question is about."""
    if KW_MARGIN.search(q) or KW_PROFIT.search(q):
        return "profit"
    if KW_COST.search(q):
        return "cost"
    if KW_PRICE.search(q):
        return "price"
    if KW_STOCK.search(q) and not KW_SALES.search(q):
        return "inventory"
    if KW_QUANTITY.search(q):
        return "quantity"
    if KW_NOT_SELLING.search(q):
        return "overview"
    if KW_SALES.search(q):
        return "revenue"
    return "overview"


def route_question(question: str, product_names, category_names) -> Route:
    """Choose the handler. Priority, highest first:

    1. Named product            -> product investigation
    2. Named category           -> category investigation (stock questions
                                   about a category go to the stock handlers)
    -  Near-miss names          -> ask the user to clarify
    -  "category" with no name  -> category ranking
    -  Anomaly words            -> unusual revenue days
    3. Profit margin, profit    -> margin / profit handlers
    4. Cost, price              -> cost / price handlers
    5. Inventory                -> not selling / restock
    6. Revenue + volume/price   -> volume-vs-price handler
    7. Sales / revenue          -> contributors / revenue handlers
    8. Overview
    9. Anything else            -> unsupported
    """
    q = normalise(question)
    if not q:
        return Route("unsupported")

    products, categories = find_entities(question, product_names, category_names)
    focus = detect_focus(q)

    # 1. Named product always wins.
    if products:
        return Route("product", products=products, focus=focus)

    # 2. Named category. A multi-word near-match on a product ("gift box",
    #    "Gift Box Asorted") beats a category word inside it ("gift" ~ Gifts).
    if categories:
        near = suggest_entities(question, product_names, [], min_words=2)
        if near:
            return Route("clarify", suggestions=near)
        if KW_NOT_SELLING.search(q):
            return Route("not_selling", categories=categories)
        if KW_STOCK.search(q) and not KW_SALES.search(q):
            return Route("restock", categories=categories)
        return Route("category", categories=categories, focus=focus)

    # A name was probably meant but not matched: ask, never guess.
    suggestions = suggest_entities(question, product_names, category_names)
    if suggestions:
        return Route("clarify", suggestions=suggestions)

    if KW_CATEGORY.search(q):
        return Route("category_ranking", focus="profit" if KW_PROFIT.search(q) else "revenue")
    if KW_ANOMALY.search(q):
        return Route("anomalies")

    # 3. Profit questions.
    if KW_MARGIN.search(q):
        return Route("margin")
    if KW_PROFIT.search(q):
        if KW_PRODUCTS.search(q) and KW_DECLINE.search(q):
            return Route("profit_decliners")
        return Route("profit")

    # 4. Cost and price questions.
    if KW_COST.search(q):
        return Route("cost_increases")
    if KW_PRICE.search(q):
        return Route("price_volume")

    # 5. Inventory questions.
    if KW_NOT_SELLING.search(q):
        return Route("not_selling")
    if KW_STOCK.search(q):
        return Route("restock")

    # 6. Revenue: volume versus price.
    if KW_SALES.search(q) and KW_QUANTITY.search(q):
        return Route("price_volume")

    # 7. General sales and revenue.
    if KW_SALES.search(q):
        if KW_PRODUCTS.search(q):
            return Route("revenue_contributors")
        return Route("revenue")

    # 8. Overview.
    if KW_OVERVIEW.search(q):
        return Route("overview")

    # 9. Unsupported.
    return Route("unsupported")


# --------------------------------------------------
# SHARED ANSWER PIECES
# --------------------------------------------------

def _window_lines(ctx) -> list[str]:
    """States exactly which dates are compared (it is not a calendar month)."""
    lines = [
        f"Comparing the **latest {PERIOD_DAYS} days** "
        f"({_date(ctx.current_start)} – {_date(ctx.end)}) with the "
        f"**previous {PERIOD_DAYS} days** "
        f"({_date(ctx.previous_start)} – {_date(ctx.previous_end)}).",
    ]
    lines += ctx.coverage_warnings
    return lines


def _avg(row, period: str, kind: str):
    """Weighted average price or cost, or None when no units were sold."""
    if not row[f"{period}_quantity"]:
        return None
    return row[f"{period}_average_{kind}"]


def _summary_rows(p, unit_rows: bool = True) -> list[list[str]]:
    """Previous / current / change rows for one product or category row of
    calculate_profit_drivers(). Average price and cost rows are left out when
    unit_rows is False (category level, where they mostly reflect product mix)."""
    pq, cq = p["previous_quantity"], p["current_quantity"]
    pr, cr = p["previous_revenue"], p["current_revenue"]
    pp, cp = p["previous_profit"], p["current_profit"]

    def money_row(label, prev, cur):
        return [label, _money(prev), _money(cur), _signed_money(cur - prev),
                _pct(_pct_change(cur, prev))]

    def unit_row(label, prev, cur):
        if prev is None or cur is None:
            # No units sold in one period: there is no average to compare.
            return [label, _unit(prev), _unit(cur), "n/a", "n/a"]
        return [label, _unit(prev), _unit(cur), _signed_unit(cur - prev),
                _pct(_pct_change(cur, prev))]

    prev_margin = pp / pr * 100 if pr > 0 else None
    cur_margin = cp / cr * 100 if cr > 0 else None
    margin_change = (
        f"{cur_margin - prev_margin:+.1f} pts"
        if prev_margin is not None and cur_margin is not None else "n/a"
    )

    rows = [
        money_row("Revenue", pr, cr),
        ["Units sold", f"{pq:,.0f}", f"{cq:,.0f}", f"{cq - pq:+,.0f}",
         _pct(_pct_change(cq, pq))],
    ]
    if unit_rows:
        rows += [
            unit_row("Avg selling price", _avg(p, "previous", "price"), _avg(p, "current", "price")),
            unit_row("Avg unit cost", _avg(p, "previous", "cost"), _avg(p, "current", "cost")),
        ]
    rows += [
        money_row("Profit", pp, cp),
        ["Profit margin",
         "n/a" if prev_margin is None else f"{prev_margin:.1f}%",
         "n/a" if cur_margin is None else f"{cur_margin:.1f}%",
         margin_change, ""],
    ]
    return rows


def _summary_table(p, unit_rows: bool = True) -> list[str]:
    return _table(
        ["Metric", f"Previous {PERIOD_DAYS} days", f"Latest {PERIOD_DAYS} days",
         "Change", "% change"],
        _summary_rows(p, unit_rows),
    )


def _driver_sentence(volume, price, label: str) -> str:
    """Plain description of which effect dominates an arithmetic split."""
    total = abs(volume) + abs(price)
    if total < 0.5:
        return f"Neither units sold nor selling price moved enough to change {label}."
    share = abs(volume) / total
    if share >= 0.8:
        main = "almost entirely from the volume effect (change in units sold)"
    elif share <= 0.2:
        main = "almost entirely from the price effect (change in average selling price)"
    else:
        main = "from both the volume effect and the price effect"
    return f"The change in {label} comes {main}."


def _revenue_split_lines(r, who: str) -> list[str]:
    """Volume / price split of a revenue change for one product or category."""
    volume, price = r["volume_effect"], r["price_effect"]
    rows = [
        ["Volume effect (change in units sold)", _signed_money(volume)],
        ["Price effect (change in average selling price)", _signed_money(price)],
        ["Unreconciled difference", _signed_money(r["unexplained_difference"])],
        ["**Total revenue change**", f"**{_signed_money(r['revenue_change'])}**"],
    ]
    lines = _table(["Revenue effect", "Amount"], rows)
    lines += ["", _driver_sentence(volume, price, "revenue")]
    if not r["previous_quantity"] or not r["current_quantity"]:
        lines.append(
            f"{who} had no sales in one of the two periods, so there is no "
            "like-for-like price comparison; the whole change is a volume effect."
        )
    lines += [
        "",
        "*Arithmetic split: volume effect = change in units × previous average "
        "price; price effect = change in average price × current units.*",
    ]
    return lines


def _profit_split_lines(p, who: str) -> list[str]:
    """Volume / price / cost split of a profit change (not of the margin ratio)."""
    rows = [
        ["Volume effect (change in units sold)", _signed_money(p["volume_effect"])],
        ["Price effect (change in average selling price)", _signed_money(p["price_effect"])],
        ["Cost effect (change in average unit cost; negative = higher cost)",
         _signed_money(p["cost_effect"])],
        ["Unreconciled difference", _signed_money(p["unexplained_difference"])],
        ["**Total profit change**", f"**{_signed_money(p['profit_change'])}**"],
    ]
    lines = _table(["Profit effect", "Amount"], rows)
    if not p["previous_quantity"] or not p["current_quantity"]:
        lines += [
            "",
            f"{who} had no sales in one of the two periods, so there is no "
            "like-for-like price or cost comparison; the whole change is a "
            "volume effect.",
        ]
    lines += [
        "",
        "*Arithmetic split of the change in total profit in rupees. It is not a "
        "decomposition of the profit-margin percentage.*",
    ]
    return lines


def _price_movers_lines(frame: pd.DataFrame, top_n: int = TOP_N) -> list[str]:
    """Products whose weighted average selling price changed (sold in both periods)."""
    if frame is None or frame.empty:
        return ["No products with sales in both periods were found."]
    both = frame[(frame["previous_quantity"] > 0) & (frame["current_quantity"] > 0)].copy()
    both["price_change"] = both["current_average_price"] - both["previous_average_price"]
    moved = both[both["price_change"].abs() > 0.005]
    if moved.empty:
        return [
            "No product's average selling price changed between the two periods "
            "(compared for products sold in both)."
        ]
    moved = moved.reindex(moved["price_effect"].abs().sort_values(ascending=False).index).head(top_n)
    rows = [
        [r["product_name"], _unit(r["previous_average_price"]),
         _unit(r["current_average_price"]),
         _pct(_pct_change(r["current_average_price"], r["previous_average_price"])),
         _signed_money(r["price_effect"])]
        for _, r in moved.iterrows()
    ]
    return _table(
        ["Product", "Previous avg price", "Latest avg price", "% change",
         "Revenue price effect"], rows)


def _cost_movers_lines(frame: pd.DataFrame, top_n: int = TOP_N) -> list[str]:
    """Products whose weighted average unit cost changed (sold in both periods)."""
    if frame is None or frame.empty:
        return ["No products with sales in both periods were found."]
    both = frame[(frame["previous_quantity"] > 0) & (frame["current_quantity"] > 0)].copy()
    both["cost_change"] = both["current_average_cost"] - both["previous_average_cost"]
    moved = both[both["cost_change"].abs() > 0.005]
    if moved.empty:
        return [
            "No product's average unit cost changed between the two periods "
            "(compared for products sold in both)."
        ]
    moved = moved.reindex(moved["cost_effect"].abs().sort_values(ascending=False).index).head(top_n)
    rows = [
        [r["product_name"], _unit(r["previous_average_cost"]),
         _unit(r["current_average_cost"]),
         _pct(_pct_change(r["current_average_cost"], r["previous_average_cost"])),
         _signed_money(r["cost_effect"])]
        for _, r in moved.iterrows()
    ]
    return _table(
        ["Product", "Previous avg cost", "Latest avg cost", "% change",
         "Profit cost effect"], rows)


SHARE_NOTE = ("*Share is each item's change as a percentage of the net change. Shares can "
              "total more than 100% when other items moved the opposite way.*")


def _movers_table(frame: pd.DataFrame, label: str, show_share: bool) -> list[str]:
    """Rows from calculate_contributions(): item, previous, current, change."""
    headers = [label, "Previous", "Latest", "Change", "% change"]
    if show_share:
        headers.append("Share of net change")
    rows = []
    for _, r in frame.iterrows():
        row = [r[frame.columns[0]], _money(r["previous"]), _money(r["current"]),
               _signed_money(r["change"]), _pct(r["percentage_change"])]
        if show_share:
            row.append(f"{r['share_of_total_change']:.1f}%")
        rows.append(row)
    lines = _table(headers, rows)
    return lines + ["", SHARE_NOTE] if show_share else lines


# --------------------------------------------------
# PRODUCT HANDLER
# --------------------------------------------------

def _headline(focus: str, name: str, p) -> str:
    pq, cq = p["previous_quantity"], p["current_quantity"]
    if focus == "profit":
        delta = p["current_profit"] - p["previous_profit"]
        return (f"Profit on **{name}** {_moved(delta)} by **{_money(abs(delta))}**"
                f"{_paren_pct(p['current_profit'], p['previous_profit'])}, "
                f"from {_money(p['previous_profit'])} to {_money(p['current_profit'])}.")
    if focus in ("price", "cost"):
        kind = "price" if focus == "price" else "cost"
        prev, cur = _avg(p, "previous", kind), _avg(p, "current", kind)
        what = "average selling price" if kind == "price" else "average unit cost"
        if prev is None or cur is None:
            return (f"The {what} of **{name}** cannot be compared because it had "
                    f"no sales in one of the two periods.")
        verb = _moved(cur - prev, "rose", "fell", "did not change")
        if verb == "did not change":
            return f"The {what} of **{name}** did not change ({_unit(cur)})."
        return (f"The {what} of **{name}** {verb} from {_unit(prev)} to {_unit(cur)} "
                f"({_pct(_pct_change(cur, prev))}).")
    delta = p["current_revenue"] - p["previous_revenue"]
    return (f"Revenue for **{name}** {_moved(delta)} by **{_money(abs(delta))}**"
            f"{_paren_pct(p['current_revenue'], p['previous_revenue'])}, "
            f"from {_money(p['previous_revenue'])} to {_money(p['current_revenue'])}. "
            f"Units sold went from {pq:,.0f} to {cq:,.0f}.")


def _stock_snapshot(ctx, name: str):
    rows = ctx.products[ctx.products["name"] == name]
    if rows.empty:
        return None
    return {
        "stock": rows["stock_qty"].sum(),
        "reorder": rows["reorder_level"].sum(),
        "category": rows["category"].iloc[0],
    }


def _section_summary(ctx, name, p, r, focus):
    return ["### " + f"Latest {PERIOD_DAYS} days vs previous {PERIOD_DAYS} days", "",
            _headline(focus, name, p), ""] + _summary_table(p)


def _section_revenue_split(ctx, name, p, r, focus):
    return ["### What drove the revenue change", ""] + _revenue_split_lines(r, name)


def _section_profit_split(ctx, name, p, r, focus):
    return ["### What drove the profit change", ""] + _profit_split_lines(p, name)


def _section_price(ctx, name, p, r, focus):
    cur = ctx.current[ctx.current["product_name"] == name]
    prev = ctx.previous[ctx.previous["product_name"] == name]

    def spread(frame):
        if frame.empty:
            return "no sales"
        lo, hi = frame["unit_price"].min(), frame["unit_price"].max()
        return _unit(lo) if abs(hi - lo) < 0.005 else f"{_unit(lo)} – {_unit(hi)}"

    rows = [
        [f"Previous {PERIOD_DAYS} days", _unit(_avg(p, "previous", "price")),
         spread(prev), f"{p['previous_quantity']:,.0f}"],
        [f"Latest {PERIOD_DAYS} days", _unit(_avg(p, "current", "price")),
         spread(cur), f"{p['current_quantity']:,.0f}"],
    ]
    lines = ["### Selling price detail", ""]
    lines += _table(["Period", "Avg selling price", "Prices charged", "Units sold"], rows)
    prev_price, cur_price = _avg(p, "previous", "price"), _avg(p, "current", "price")
    if prev_price is not None and cur_price is not None:
        price_moved = abs(cur_price - prev_price) > 0.005
        units_moved = p["current_quantity"] != p["previous_quantity"]
        if price_moved and units_moved:
            lines += ["", "Both the average price and the units sold changed. The data "
                          "alone cannot show that one caused the other."]
        elif not price_moved and units_moved:
            lines += ["", "The average selling price did not change, so a price change "
                          "does not explain the movement in units sold."]
    return lines


def _section_cost(ctx, name, p, r, focus):
    cur = ctx.current[ctx.current["product_name"] == name]
    prev = ctx.previous[ctx.previous["product_name"] == name]

    def spread(frame):
        if frame.empty:
            return "no sales"
        lo, hi = frame["unit_cost"].min(), frame["unit_cost"].max()
        return _unit(lo) if abs(hi - lo) < 0.005 else f"{_unit(lo)} – {_unit(hi)}"

    rows = [
        [f"Previous {PERIOD_DAYS} days", _unit(_avg(p, "previous", "cost")),
         spread(prev), f"{p['previous_quantity']:,.0f}"],
        [f"Latest {PERIOD_DAYS} days", _unit(_avg(p, "current", "cost")),
         spread(cur), f"{p['current_quantity']:,.0f}"],
    ]
    lines = ["### Unit cost detail", ""]
    lines += _table(["Period", "Avg unit cost", "Unit costs recorded", "Units sold"], rows)
    if _avg(p, "previous", "cost") is not None and _avg(p, "current", "cost") is not None:
        lines += ["", f"At the latest period's volume, the change in unit cost moved "
                      f"profit by {_signed_money(p['cost_effect'])}."]
    return lines


def _section_activity(ctx, name, p, r, focus):
    cur = ctx.current[ctx.current["product_name"] == name]
    prev = ctx.previous[ctx.previous["product_name"] == name]
    hist = ctx.history[ctx.history["product_name"] == name]

    def records(frame):
        return frame["sale_id"].nunique() if "sale_id" in frame.columns else len(frame)

    rows = [
        ["Days with at least one sale", f"{prev['date'].nunique()} of {PERIOD_DAYS}",
         f"{cur['date'].nunique()} of {PERIOD_DAYS}"],
        ["Sale records", f"{records(prev):,}", f"{records(cur):,}"],
    ]
    lines = ["### Sales activity", ""]
    lines += _table(["", f"Previous {PERIOD_DAYS} days", f"Latest {PERIOD_DAYS} days"], rows)
    if hist.empty:
        lines += ["", "No sales are recorded for this product in the available history."]
    else:
        last = hist["date"].max()
        gap = (ctx.end - last).days
        lines += ["", f"Last recorded sale: **{_date(last)}** "
                      f"({'on the last day of data' if gap == 0 else f'{gap} days before the end of the data'})."]
    return lines


def _section_inventory(ctx, name, p, r, focus):
    snap = _stock_snapshot(ctx, name)
    lines = ["### Inventory"]
    if snap is not None:
        stock, reorder = snap["stock"], snap["reorder"]
        if stock <= 0:
            status = "**out of stock**"
        elif stock <= reorder:
            status = "**at or below its reorder level**"
        else:
            status = "above its reorder level"
        lines += ["", f"Current stock: **{stock:,.0f} units** (reorder level {reorder:,.0f}), "
                      f"which is {status}."]
    gap = any(f["type"] == "stockout" and f["title"].startswith(name)
              for f in getattr(ctx, "findings", []))
    if gap:
        lines += [
            "",
            "Stock levels over time are not recorded, but the sales and restock "
            "history show a **stock-out for this product** (details below).",
        ]
    else:
        lines += [
            "",
            "Only the current stock level is available, not stock over time. The "
            "data therefore **cannot establish whether a stockout occurred** in "
            "either period, and this answer does not assume one.",
        ]
    return lines


PRODUCT_SECTIONS = {
    "revenue": [_section_summary, _section_revenue_split, _section_activity, _section_inventory],
    "quantity": [_section_summary, _section_activity, _section_revenue_split, _section_inventory],
    "price": [_section_summary, _section_price, _section_revenue_split],
    "cost": [_section_summary, _section_cost, _section_profit_split],
    "profit": [_section_summary, _section_profit_split],
    "inventory": [_section_summary, _section_activity, _section_inventory],
    "overview": [_section_summary, _section_revenue_split, _section_profit_split,
                 _section_activity, _section_inventory],
}


def _product_answer(name: str, focus: str, ctx) -> str:
    p = _lookup(ctx.product_profit, "product_name", name)
    r = _lookup(ctx.product_revenue, "product_name", name)
    snap = _stock_snapshot(ctx, name)
    title = f"## {name}" + (f" ({snap['category']})" if snap else "")
    lines = [title, "", *_window_lines(ctx), ""]

    if p is None or r is None:
        # In the product list but absent from both windows: no recorded sales.
        lines += [f"**{name}** is in your product list but has **no recorded sales** "
                  f"in either {PERIOD_DAYS}-day window, so there is no revenue, price "
                  f"or cost to compare.", ""]
        empty = {"previous_quantity": 0, "current_quantity": 0}
        lines += _section_activity(ctx, name, empty, None, focus) + [""]
        lines += _section_inventory(ctx, name, empty, None, focus)
        return "\n".join(lines)

    for section in PRODUCT_SECTIONS.get(focus, PRODUCT_SECTIONS["overview"]):
        lines += section(ctx, name, p, r, focus) + [""]
    lines.append(CAUSE_NOTE)
    return "\n".join(lines)


def handle_product(route: Route, ctx) -> str:
    names = route.products[:MAX_ENTITIES]
    blocks = [_product_answer(n, route.focus, ctx) for n in names]
    if len(route.products) > MAX_ENTITIES:
        blocks.append(f"*I answered for the first {MAX_ENTITIES} products you named. "
                      f"Ask again for the others.*")
    return "\n\n---\n\n".join(blocks)


# --------------------------------------------------
# CATEGORY HANDLERS
# --------------------------------------------------

def _investigation_table(frame: pd.DataFrame, metric: str, category_change=None) -> list[str]:
    """Product rows from investigate_category() for one metric."""
    rows = []
    for product, r in frame.iterrows():
        row = [product, _money(r[f"{metric}_previous"]), _money(r[f"{metric}_current"]),
               _signed_money(r[f"{metric}_change"]), f"{r['quantity_change']:+,.0f}"]
        if category_change is not None and category_change < 0:
            row.append(f"{r[f'{metric}_change'] / category_change * 100:.1f}%")
        rows.append(row)
    headers = ["Product", "Previous", "Latest", f"{metric.capitalize()} change", "Units change"]
    if category_change is not None and category_change < 0:
        headers.append("Share of category decline")
    return _table(headers, rows)


def _category_profit_row(ctx, category: str):
    """Profit figures for a category, summed from its products.

    Price and cost effects are only meaningful per product. Computed on the
    category's average price, they pick up the shift between cheap and
    expensive products and can show a price or cost effect that never happened.
    """
    names = ctx.products.loc[ctx.products["category"] == category, "name"]
    rows = ctx.product_profit[ctx.product_profit["product_name"].isin(names)]
    if rows.empty:
        return None
    return rows[[
        "previous_quantity", "current_quantity", "previous_revenue", "current_revenue",
        "previous_profit", "current_profit", "volume_effect", "price_effect",
        "cost_effect", "profit_change", "unexplained_difference",
    ]].sum()


def _category_answer(category: str, focus: str, ctx) -> str:
    inv = investigate_category(ctx.current, ctx.previous, category, top_n=TOP_N)
    lines = [f"## {category} (category)", "", *_window_lines(ctx), ""]
    if not inv.get("found"):
        lines.append(inv.get("message", f"No sales data found for {category}."))
        return "\n".join(lines)

    s = inv["summary"]
    rev_delta, profit_delta = s["revenue_change"], s["profit_change"]
    lines += [
        f"Revenue in **{category}** {_moved(rev_delta)} by **{_money(abs(rev_delta))}**"
        f"{_paren_pct(s['current_revenue'], s['previous_revenue'])}, from "
        f"{_money(s['previous_revenue'])} to {_money(s['current_revenue'])}. "
        f"Profit {_moved(profit_delta)} by {_money(abs(profit_delta))} and units sold went "
        f"from {s['previous_quantity']:,.0f} to {s['current_quantity']:,.0f}.",
        "",
    ]

    row = _category_profit_row(ctx, category)
    if row is not None:
        lines += _summary_table(row, unit_rows=False) + [""]

    product_names = ctx.products.loc[ctx.products["category"] == category, "name"]
    if focus == "profit":
        lines += ["### Products with the biggest profit declines", ""]
        losers = inv["biggest_profit_losers"]
        lines += (_investigation_table(losers, "profit") if not losers.empty
                  else ["No product in this category had lower profit."])
        if row is not None:
            lines += ["", "### What drove the category profit change", ""]
            lines += _profit_split_lines(row, f"{category}")
    elif focus == "quantity":
        lines += ["### Products with the biggest drops in units sold", ""]
        drops = inv["biggest_quantity_drops"]
        lines += (_investigation_table(drops, "revenue") if not drops.empty
                  else ["No product in this category sold fewer units."])
    elif focus == "price":
        lines += ["### Products whose selling price changed", ""]
        lines += _price_movers_lines(
            ctx.product_revenue[ctx.product_revenue["product_name"].isin(product_names)])
    elif focus == "cost":
        lines += ["### Products whose unit cost changed", ""]
        lines += _cost_movers_lines(
            ctx.product_profit[ctx.product_profit["product_name"].isin(product_names)])
    else:
        lines += ["### Products contributing to the revenue decline", ""]
        losers = inv["biggest_revenue_losers"]
        lines += (_investigation_table(losers, "revenue", rev_delta) if not losers.empty
                  else ["No product in this category had lower revenue."])
        if not losers.empty and rev_delta < 0:
            lines += ["", SHARE_NOTE.replace("net change", "category decline")]
        if focus == "overview":
            profit_losers = inv["biggest_profit_losers"]
            if not profit_losers.empty:
                lines += ["", "### Products with the biggest profit declines", ""]
                lines += _investigation_table(profit_losers, "profit")

    lines += [
        "",
        "*Volume, price and cost effects are summed over individual products. Average price "
        "and cost are not shown at category level because they shift "
        "with the mix of products sold. Ask \"Did " + category + " prices change?\" for a "
        "like-for-like check. These figures identify which products are associated "
        "with the change; they do not establish the business cause.*",
    ]
    return "\n".join(lines)


def handle_category(route: Route, ctx) -> str:
    names = route.categories[:MAX_ENTITIES]
    blocks = [_category_answer(n, route.focus, ctx) for n in names]
    if len(route.categories) > MAX_ENTITIES:
        blocks.append(f"*I answered for the first {MAX_ENTITIES} categories you named.*")
    return "\n\n---\n\n".join(blocks)


def handle_category_ranking(route: Route, ctx) -> str:
    metric = "profit" if route.focus == "profit" else "revenue"
    losers = get_biggest_losers(ctx.current, ctx.previous, "category", metric, top_n=TOP_N)
    lines = [f"## Categories with the biggest {metric} declines", "", *_window_lines(ctx), ""]
    if losers.empty:
        lines.append(f"No category had lower {metric} than in the previous period.")
        return "\n".join(lines)
    total = ctx.insights["comparisons"][metric]["change"]
    lines += _movers_table(losers, "Category", show_share=total < 0)
    top = losers.iloc[0]
    lines += ["", f"**Biggest decline:** {top['category']}, with {metric} down by "
                  f"{_money(abs(top['change']))}. Ask about it by name for a "
                  f"product-level breakdown."]
    return "\n".join(lines)


# --------------------------------------------------
# SHOP-WIDE REVENUE HANDLERS
# --------------------------------------------------

def _revenue_split_totals(ctx):
    """Sum of product-level volume and price effects (price = like-for-like)."""
    d = ctx.product_revenue
    return d["volume_effect"].sum(), d["price_effect"].sum(), d["unexplained_difference"].sum()


def handle_revenue(route: Route, ctx) -> str:
    comp = ctx.insights["comparisons"]
    revenue, units, orders = comp["revenue"], comp["quantity"], comp["orders"]
    delta = revenue["change"]
    lines = ["## Revenue performance", "", *_window_lines(ctx), ""]
    if abs(delta) < 0.5:
        lines.append("Revenue did not change between the two periods.")
    else:
        lines.append(f"Revenue {_moved(delta)} by **{_money(abs(delta))}**"
                     f"{_paren_pct(revenue['current'], revenue['previous'])}.")
    lines += [""] + _table(
        ["Metric", "Previous", "Latest", "Change", "% change"],
        [["Revenue", _money(revenue["previous"]), _money(revenue["current"]),
          _signed_money(delta), _pct(revenue["percentage_change"])],
         ["Units sold", f"{units['previous']:,.0f}", f"{units['current']:,.0f}",
          f"{units['change']:+,.0f}", _pct(units["percentage_change"])],
         ["Sale records", f"{orders['previous']:,.0f}", f"{orders['current']:,.0f}",
          f"{orders['change']:+,.0f}", _pct(orders["percentage_change"])]])

    volume, price, unexplained = _revenue_split_totals(ctx)
    lines += ["", "### Volume versus price", ""]
    lines += _table(["Revenue effect", "Amount"], [
        ["Volume effect (units sold, including product mix)", _signed_money(volume)],
        ["Price effect (like-for-like selling price changes)", _signed_money(price)],
        ["Unreconciled difference", _signed_money(unexplained)],
        ["**Total revenue change**", f"**{_signed_money(delta)}**"],
    ])
    lines += ["", _driver_sentence(volume, price, "revenue")]

    # Drivers in the direction of the change, then what offset them.
    main_fn, offset_fn = (get_biggest_losers, get_biggest_gainers) if delta < 0 else (
        get_biggest_gainers, get_biggest_losers)
    main = main_fn(ctx.current, ctx.previous, "product_name", "revenue", top_n=TOP_N)
    offset = offset_fn(ctx.current, ctx.previous, "product_name", "revenue", top_n=3)
    if not main.empty:
        title = "Products with the biggest revenue declines" if delta < 0 else \
            "Products with the biggest revenue gains"
        lines += ["", f"### {title}", ""] + _movers_table(main, "Product", show_share=True)
    if not offset.empty:
        title = "Partly offset by gains in" if delta < 0 else "Partly offset by declines in"
        lines += ["", f"### {title}", ""] + _movers_table(offset, "Product", show_share=False)

    lines += ["", "*Ask about a specific product or category by name to investigate it.* "
                  + CAUSE_NOTE]
    return "\n".join(lines)


def handle_revenue_contributors(route: Route, ctx) -> str:
    delta = ctx.insights["comparisons"]["revenue"]["change"]
    fn = get_biggest_losers if delta <= 0 else get_biggest_gainers
    frame = fn(ctx.current, ctx.previous, "product_name", "revenue", top_n=TOP_N)
    word = "declines" if delta <= 0 else "gains"
    lines = [f"## Products with the biggest revenue {word}", "", *_window_lines(ctx), ""]
    lines.append(f"Total revenue {_moved(delta)} by {_money(abs(delta))}.")
    if frame.empty:
        lines += ["", f"No product had a revenue {word[:-1]}."]
        return "\n".join(lines)
    lines += [""] + _movers_table(frame, "Product", show_share=True)
    return "\n".join(lines)


def handle_price_volume(route: Route, ctx) -> str:
    delta = ctx.insights["comparisons"]["revenue"]["change"]
    volume, price, unexplained = _revenue_split_totals(ctx)
    lines = ["## Revenue: volume versus price", "", *_window_lines(ctx), ""]
    lines += _table(["Revenue effect", "Amount"], [
        ["Volume effect (units sold, including product mix)", _signed_money(volume)],
        ["Price effect (like-for-like selling price changes)", _signed_money(price)],
        ["Unreconciled difference", _signed_money(unexplained)],
        ["**Total revenue change**", f"**{_signed_money(delta)}**"],
    ])
    lines += ["", _driver_sentence(volume, price, "revenue"), "",
              "### Products whose average selling price changed", ""]
    lines += _price_movers_lines(ctx.product_revenue)
    lines += ["", "*Arithmetic split, summed over products. It shows how much of the change "
                  "is arithmetically linked to units versus price, not why either moved.*"]
    return "\n".join(lines)


# --------------------------------------------------
# PROFIT, MARGIN AND COST HANDLERS
# --------------------------------------------------

def handle_profit(route: Route, ctx) -> str:
    comp = ctx.insights["comparisons"]
    profit, margin = comp["profit"], comp["profit_margin"]
    d = ctx.product_profit
    volume, price, cost = d["volume_effect"].sum(), d["price_effect"].sum(), d["cost_effect"].sum()
    delta = profit["change"]
    unexplained = delta - volume - price - cost

    lines = ["## Profit performance", "", *_window_lines(ctx), ""]
    if abs(delta) < 0.5:
        lines.append("Profit did not change between the two periods.")
    else:
        lines.append(f"Profit {_moved(delta)} by **{_money(abs(delta))}**"
                     f"{_paren_pct(profit['current'], profit['previous'])}, from "
                     f"{_money(profit['previous'])} to {_money(profit['current'])}.")
    lines += ["", "### What drove the change", ""]
    lines += _table(["Profit effect", "Amount"], [
        ["Volume effect (units sold, including product mix)", _signed_money(volume)],
        ["Price effect (change in selling prices)", _signed_money(price)],
        ["Cost effect (change in unit costs; negative = higher cost)", _signed_money(cost)],
        ["Unreconciled difference", _signed_money(unexplained)],
        ["**Total profit change**", f"**{_signed_money(delta)}**"],
    ])
    bullets = []
    for amount, text_up, text_down in [
        (volume, "Higher sales volume added {x} to profit.", "Lower sales volume reduced profit by {x}."),
        (price, "Higher selling prices added {x} to profit.", "Lower selling prices reduced profit by {x}."),
        (cost, "Lower unit costs added {x} to profit.", "Higher unit costs reduced profit by {x}."),
    ]:
        if round(amount) != 0:
            bullets.append("- " + (text_up if amount > 0 else text_down).format(x=_money(abs(amount))))
    if bullets:
        lines += [""] + bullets

    losers = d[d["profit_change"] < 0].sort_values("profit_change").head(TOP_N)
    if not losers.empty:
        lines += ["", "### Products with the biggest profit declines", ""]
        lines += _table(["Product", "Profit change", "Volume", "Price", "Cost"], [
            [r["product_name"], _signed_money(r["profit_change"]), _signed_money(r["volume_effect"]),
             _signed_money(r["price_effect"]), _signed_money(r["cost_effect"])]
            for _, r in losers.iterrows()])

    if not ctx.cost_increases.empty:
        lines += ["", "### Products with higher unit costs", ""]
        lines += _cost_increase_table(ctx.cost_increases)

    lines += ["", f"Profit margin moved from {margin['previous']:.1f}% to "
                  f"{margin['current']:.1f}% ({margin['change']:+.1f} pts). Ask "
                  f"\"why did my profit margin change?\" for that breakdown.", "",
              "*The volume, price and cost effects are an arithmetic split of the change "
              "in total profit in rupees, not of the margin percentage.* " + CAUSE_NOTE]
    return "\n".join(lines)


def handle_profit_decliners(route: Route, ctx) -> str:
    d = ctx.product_profit
    losers = d[d["profit_change"] < 0].sort_values("profit_change").head(TOP_N)
    lines = ["## Products with the biggest profit declines", "", *_window_lines(ctx), ""]
    if losers.empty:
        lines.append("No product had lower profit than in the previous period.")
        return "\n".join(lines)
    lines += _table(["Product", "Profit change", "Units change", "Volume", "Price", "Cost"], [
        [r["product_name"], _signed_money(r["profit_change"]),
         f"{r['current_quantity'] - r['previous_quantity']:+,.0f}",
         _signed_money(r["volume_effect"]), _signed_money(r["price_effect"]),
         _signed_money(r["cost_effect"])]
        for _, r in losers.iterrows()])
    lines += ["", "*Volume, price and cost columns are an arithmetic split of each product's "
                  "profit change in rupees. Cost is negative when unit cost rose.*"]
    return "\n".join(lines)


def margin_bridge(drivers: pd.DataFrame):
    """Split the change in overall margin (percentage points) into:

    * rate effect: products earning a different margin on their own, weighted
      by current revenue share;
    * mix effect: revenue shifting between higher- and lower-margin products.

    Exact when every product with revenue has a margin in the period; any
    remainder is reported as unreconciled. Returns None if either period has
    no revenue.
    """
    d = drivers.copy()
    prev_rev, cur_rev = d["previous_revenue"].sum(), d["current_revenue"].sum()
    if prev_rev <= 0 or cur_rev <= 0:
        return None
    m0 = d["previous_profit"] / d["previous_revenue"].where(d["previous_revenue"] > 0)
    m1 = d["current_profit"] / d["current_revenue"].where(d["current_revenue"] > 0)
    # New or discontinued products have no margin in one period; reuse the
    # other period's so they contribute only through mix.
    d["m0"], d["m1"] = m0.fillna(m1).fillna(0), m1.fillna(m0).fillna(0)
    d["w0"], d["w1"] = d["previous_revenue"] / prev_rev, d["current_revenue"] / cur_rev
    overall0 = d["previous_profit"].sum() / prev_rev
    d["rate_pp"] = d["w1"] * (d["m1"] - d["m0"]) * 100
    d["mix_pp"] = (d["w1"] - d["w0"]) * (d["m0"] - overall0) * 100
    return {"frame": d, "rate_pp": d["rate_pp"].sum(), "mix_pp": d["mix_pp"].sum()}


def handle_margin(route: Route, ctx) -> str:
    margin = ctx.insights["comparisons"]["profit_margin"]
    prev_m, cur_m, change = margin["previous"], margin["current"], margin["change"]
    lines = ["## Profit margin", "", *_window_lines(ctx), ""]
    verb = _moved(change, "rose", "fell", "did not change")
    lines.append(f"Your profit margin **{verb}** from **{prev_m:.1f}%** to **{cur_m:.1f}%** "
                 f"({change:+.1f} percentage points)." if verb != "did not change"
                 else f"Your profit margin did not change ({cur_m:.1f}%).")

    bridge = margin_bridge(ctx.product_profit)
    if bridge is None:
        lines += ["", "A breakdown is not possible because one of the periods has no revenue."]
        return "\n".join(lines)

    unreconciled = change - bridge["rate_pp"] - bridge["mix_pp"]
    lines += ["", "### Where the margin change comes from", ""]
    lines += _table(["Margin effect", "Percentage points"], [
        ["Products earning a different margin (within-product change)", f"{bridge['rate_pp']:+.2f}"],
        ["Revenue shifting between higher- and lower-margin products (mix)", f"{bridge['mix_pp']:+.2f}"],
        ["Unreconciled difference", f"{unreconciled:+.2f}"],
        ["**Total margin change**", f"**{change:+.2f}**"],
    ])

    d = bridge["frame"]
    ascending = change < 0   # show the biggest contributors in the direction of the change
    label = "pulling the margin down" if ascending else "lifting the margin"
    rate = d[(d["previous_revenue"] > 0) & (d["current_revenue"] > 0)]
    rate = rate[rate["rate_pp"] < 0] if ascending else rate[rate["rate_pp"] > 0]
    rate = rate.sort_values("rate_pp", ascending=ascending).head(TOP_N)
    if not rate.empty:
        lines += ["", f"### Products {label} through their own margin", ""]
        lines += _table(["Product", "Margin (previous → latest)", "Avg price", "Avg unit cost",
                         "Contribution (pts)"], [
            [r["product_name"], f"{r['m0'] * 100:.1f}% → {r['m1'] * 100:.1f}%",
             f"{_unit(r['previous_average_price'])} → {_unit(r['current_average_price'])}",
             f"{_unit(r['previous_average_cost'])} → {_unit(r['current_average_cost'])}",
             f"{r['rate_pp']:+.2f}"] for _, r in rate.iterrows()])

    mix = d[d["mix_pp"] < 0] if ascending else d[d["mix_pp"] > 0]
    mix = mix.sort_values("mix_pp", ascending=ascending).head(3)
    if not mix.empty:
        lines += ["", f"### Products {label} through revenue mix", ""]
        lines += _table(["Product", "Revenue share (previous → latest)", "Contribution (pts)"], [
            [r["product_name"], f"{r['w0'] * 100:.1f}% → {r['w1'] * 100:.1f}%", f"{r['mix_pp']:+.2f}"]
            for _, r in mix.iterrows()])

    lines += ["", "*Arithmetic split of the change in the margin percentage. It does not "
                  "explain why prices or costs moved. For the effect on total profit in "
                  "rupees, ask why your profit changed.* " + CAUSE_NOTE]
    return "\n".join(lines)


def _cost_increase_table(frame: pd.DataFrame) -> list[str]:
    return _table(["Product", "Previous unit cost", "Latest unit cost", "Change", "% change",
                   "Profit impact"], [
        [r["product_name"], _unit(r["previous_cost"]), _unit(r["current_cost"]),
         _signed_unit(r["unit_cost_change"]), _pct(_pct_change(r["current_cost"], r["previous_cost"])),
         _signed_money(r["cost_effect"])]
        for _, r in frame.iterrows()])


def handle_cost_increases(route: Route, ctx) -> str:
    cost_effect = ctx.product_profit["cost_effect"].sum()
    lines = ["## Products with higher unit costs", "", *_window_lines(ctx), ""]
    if ctx.cost_increases.empty:
        lines.append("No product had a higher weighted-average unit cost in the latest period.")
    else:
        lines += _cost_increase_table(ctx.cost_increases)
        lines += ["", f"Across all products, unit-cost changes moved profit by "
                      f"{_signed_money(cost_effect)} at the latest period's volumes."]
    lines += ["", f"*Top {TOP_N} by unit-cost increase, for products sold in both periods. "
                  f"Unit cost is the quantity-weighted average of the costs recorded on sales. "
                  f"\"Profit impact\" is negative when higher cost reduced profit.*"]
    return "\n".join(lines)


# --------------------------------------------------
# INVENTORY HANDLERS
# --------------------------------------------------

def _scope(route: Route) -> str:
    return f" in {', '.join(route.categories)}" if route.categories else ""


def handle_restock(route: Route, ctx) -> str:
    products = ctx.products
    low = ctx.insights["low_stock"]
    if route.categories:
        products = products[products["category"].isin(route.categories)]
        low = low[low["category"].isin(route.categories)]

    sold = ctx.current.groupby("product_id")["quantity"].sum()
    reorder = recommend_reorders(products, ctx.current)
    suggested = reorder.set_index("product_id")["reorder_quantity"] if not reorder.empty else pd.Series(dtype=float)

    lines = [f"## Products to restock{_scope(route)}", "", *_window_lines(ctx), ""]
    if low.empty:
        lines.append("No products are at or below their reorder levels.")
    else:
        lines.append(f"**{len(low)}** products are at or below their reorder level "
                     f"(most urgent first).")
        shown = low.head(10)
        lines += [""] + _table(
            ["Product", "Category", "Status", "In stock", "Reorder level",
             f"Sold (latest {PERIOD_DAYS} days)", "Suggested order*"],
            [[r["name"], r["category"], r["stock_status"], f"{r['stock_qty']:,.0f}",
              f"{r['reorder_level']:,.0f}", f"{sold.get(r['product_id'], 0):,.0f}",
              f"{suggested.get(r['product_id'], 0):,.0f}"] for _, r in shown.iterrows()],
            left=3)
        if len(low) > len(shown):
            lines.append(f"\n*Showing {len(shown)} of {len(low)}.*")

    watch = reorder[~reorder["product_id"].isin(low["product_id"])].head(TOP_N) if not reorder.empty else reorder
    if not watch.empty:
        lines += ["", "### Above reorder level, but below about 14 days of recent sales", ""]
        lines += _table(["Product", "In stock", "Reorder level", "Avg units per selling day",
                         "Suggested order*"], [
            [r["name"], f"{r['stock_qty']:,.0f}", f"{r['reorder_level']:,.0f}",
             f"{r['average_daily_sales']:.1f}", f"{r['reorder_quantity']:,.0f}"]
            for _, r in watch.iterrows()])

    lines += ["", f"*\\*Suggested order = average units sold per day with sales over the latest "
                  f"{PERIOD_DAYS} days × 14 days, minus current stock (estimate from "
                  f"analysis/inventory.py). Stock levels are a current snapshot.*"]
    return "\n".join(lines)


def handle_not_selling(route: Route, ctx) -> str:
    dead = ctx.insights["dead_stock"]
    in_scope = None
    if route.categories:
        in_scope = set(ctx.products.loc[ctx.products["category"].isin(route.categories), "name"])
        dead = dead[dead["category"].isin(route.categories)]
    days = min(DEAD_STOCK_DAYS, ctx.data_days)

    lines = [f"## Products that are not selling{_scope(route)}", "", *_window_lines(ctx), ""]

    with_stock = dead[dead["stock_qty"] > 0]
    no_stock = dead[dead["stock_qty"] <= 0]
    lines.append(f"### No recorded sales in the last {days} days")
    lines.append("")
    if with_stock.empty:
        lines.append("No products with stock on hand are in this group.")
    else:
        rows = []
        for _, r in with_stock.sort_values("stock_qty", ascending=False).iterrows():
            value = r["stock_qty"] * r["cost_price"] if "cost_price" in dead.columns else None
            rows.append([r["name"], r["category"], f"{r['stock_qty']:,.0f}", _money(value)])
        lines += _table(["Product", "Category", "In stock", "Stock value at cost"], rows, left=2)
    if not no_stock.empty:
        lines += ["", f"Also no sales, and no stock on hand: {', '.join(no_stock['name'])}. "
                      f"These may simply be out of stock."]

    # Products that sold in the previous period but not in the latest one.
    qty = calculate_contributions(ctx.current, ctx.previous, "product_name", "quantity", top_n=10**9)
    stopped = qty[(qty["current"] == 0) & (qty["previous"] > 0)]
    if in_scope is not None:
        stopped = stopped[stopped["product_name"].isin(in_scope)]
    if not stopped.empty:
        lines += ["", f"### Sold in the previous {PERIOD_DAYS} days but not in the latest {PERIOD_DAYS}", ""]
        rows = []
        for _, r in stopped.sort_values("previous", ascending=False).iterrows():
            rev = _lookup(ctx.product_revenue, "product_name", r["product_name"])
            hist = ctx.history[ctx.history["product_name"] == r["product_name"]]
            snap = _stock_snapshot(ctx, r["product_name"])
            rows.append([r["product_name"], f"{r['previous']:,.0f}",
                         _money(rev["previous_revenue"]) if rev is not None else "n/a",
                         _date(hist["date"].max()) if not hist.empty else "n/a",
                         f"{snap['stock']:,.0f}" if snap else "n/a"])
        lines += _table(["Product", "Units previously", "Previous revenue", "Last sale", "In stock now"], rows)

    lines += ["", "*Stock levels are a current snapshot. Without stock history, the data cannot "
                  "show whether a product stopped selling because it ran out.*"]
    return "\n".join(lines)


# --------------------------------------------------
# ANOMALIES AND OVERVIEW
# --------------------------------------------------

def handle_anomalies(route: Route, ctx) -> str:
    anomalies = ctx.insights["anomalies"]
    lines = ["## Unusual revenue days", ""]
    if anomalies is None or anomalies.empty or "is_anomaly" not in anomalies.columns:
        return "\n".join(lines + ["There is not enough daily sales history to look for unusual days."])

    flagged = anomalies[anomalies["is_anomaly"]]
    lines.append(f"Looked at daily revenue over the last {len(anomalies)} days with sales "
                 f"(average {_money(anomalies['revenue'].mean())} per day). A day is flagged "
                 f"when its revenue is at least 2.5 standard deviations from that average.")
    lines.append("")
    if flagged.empty:
        lines.append("No days were unusual by that rule.")
        return "\n".join(lines)

    flagged = flagged.reindex(flagged["z_score"].abs().sort_values(ascending=False).index).head(10)
    rows = []
    for _, r in flagged.sort_values("date").iterrows():
        drivers = "–"
        if r["z_score"] > 0:
            try:
                top = investigate_revenue_anomaly(ctx.history, r["date"], top_n=3)
                top = top[top["positive_contribution"] > 0]
                drivers = ", ".join(f"{t['product_name']} ({_signed_money(t['revenue_above_average'])})"
                                    for _, t in top.iterrows()) or "–"
            except ValueError:
                drivers = "–"
        rows.append([_date(r["date"]), _money(r["revenue"]), f"{r['z_score']:+.1f}",
                     r["anomaly_type"], drivers])
    lines += _table(["Date", "Revenue", "Z-score", "Type", "Products furthest above their usual daily revenue"],
                    rows, left={0, 3, 4})
    lines += ["", "*A flagged day is a statistical outlier. It does not by itself say what "
                  "happened that day.*"]
    return "\n".join(lines)


def handle_overview(route: Route, ctx) -> str:
    comp = ctx.insights["comparisons"]
    lines = ["## Business overview", "", *_window_lines(ctx), ""]
    margin = comp["profit_margin"]
    lines += _table(["Metric", "Previous", "Latest", "Change", "% change"], [
        ["Revenue", _money(comp["revenue"]["previous"]), _money(comp["revenue"]["current"]),
         _signed_money(comp["revenue"]["change"]), _pct(comp["revenue"]["percentage_change"])],
        ["Profit", _money(comp["profit"]["previous"]), _money(comp["profit"]["current"]),
         _signed_money(comp["profit"]["change"]), _pct(comp["profit"]["percentage_change"])],
        ["Profit margin", f"{margin['previous']:.1f}%", f"{margin['current']:.1f}%",
         f"{margin['change']:+.1f} pts", ""],
        ["Units sold", f"{comp['quantity']['previous']:,.0f}", f"{comp['quantity']['current']:,.0f}",
         f"{comp['quantity']['change']:+,.0f}", _pct(comp["quantity"]["percentage_change"])],
        ["Sale records", f"{comp['orders']['previous']:,.0f}", f"{comp['orders']['current']:,.0f}",
         f"{comp['orders']['change']:+,.0f}", _pct(comp["orders"]["percentage_change"])],
    ])
    lines += ["", "### Key findings", ""]
    lines += [f"- {text}" for text in ctx.insights["insights"]]
    lines += ["", "*Ask about a product or category by name, or about profit, margin, costs, "
                  "stock or unusual days, to see the evidence behind any of these.*"]
    return "\n".join(lines)


# --------------------------------------------------
# CLARIFICATION AND FALLBACK
# --------------------------------------------------

def handle_clarify(route: Route, ctx) -> str:
    options = "\n".join(f"- {name}" for name in route.suggestions)
    return ("I couldn't match that to exactly one product or category in your data. "
            "Did you mean one of these?\n\n" + options +
            "\n\nPlease ask again using the full name.")


def handle_unsupported(route: Route, ctx) -> str:
    return (
        "I can answer questions about:\n\n"
        "- A named product (\"Why did *<product>* sales decrease?\", \"Did the price of "
        "*<product>* change?\")\n"
        "- A named category (\"Which products caused the *<category>* decline?\")\n"
        "- Shop-wide sales, revenue, profit and profit margin\n"
        "- Product cost increases and selling-price changes\n"
        "- Products to restock and products that are not selling\n"
        "- Unusual revenue days\n"
        "- A business overview\n\n"
        "Try one of these, using a product or category name exactly as it appears "
        "in your data."
    )


HANDLERS = {
    "product": handle_product,
    "category": handle_category,
    "category_ranking": handle_category_ranking,
    "anomalies": handle_anomalies,
    "margin": handle_margin,
    "profit": handle_profit,
    "profit_decliners": handle_profit_decliners,
    "cost_increases": handle_cost_increases,
    "price_volume": handle_price_volume,
    "not_selling": handle_not_selling,
    "restock": handle_restock,
    "revenue_contributors": handle_revenue_contributors,
    "revenue": handle_revenue,
    "overview": handle_overview,
    "clarify": handle_clarify,
    "unsupported": handle_unsupported,
}

HANDLER_LABELS = {
    "product": "product investigation",
    "category": "category investigation",
    "category_ranking": "category ranking",
    "anomalies": "unusual revenue days",
    "margin": "profit margin",
    "profit": "profit drivers",
    "profit_decliners": "product profit declines",
    "cost_increases": "unit-cost increases",
    "price_volume": "volume versus price",
    "not_selling": "products not selling",
    "restock": "restocking",
    "revenue_contributors": "product revenue contributors",
    "revenue": "revenue performance",
    "overview": "business overview",
}


FINDING_TYPES_BY_HANDLER = {
    "revenue": {"summary", "stockout", "price_change"},
    "revenue_contributors": {"summary", "stockout"},
    "price_volume": {"price_change"},
    "overview": {"summary", "stockout", "margin", "price_change"},
    "margin": {"margin"},
    "profit": {"margin", "price_change"},
    "profit_decliners": {"margin"},
    "cost_increases": {"margin"},
    "not_selling": {"dead_stock", "stockout"},
    "restock": {"low_stock", "stockout"},
}


def _findings_section(route: Route, ctx) -> str:
    """Extra evidence from analysis/findings.py that the handlers above cannot see."""
    findings = getattr(ctx, "findings", [])
    if route.handler == "product":
        names = list(route.products)
    elif route.handler == "category":
        names = list(ctx.products.loc[ctx.products["category"].isin(route.categories), "name"])
    else:
        names = None

    if names is not None:
        picked = [f for f in findings
                  if f["type"] != "summary" and any(f["title"].startswith(n) for n in names)]
    else:
        wanted = FINDING_TYPES_BY_HANDLER.get(route.handler, set())
        picked = [f for f in findings if f["type"] in wanted]

    bullets = []
    for f in picked:
        if f["type"] == "summary":
            # The numbers are already in the answer; keep only the seasonal note.
            marker = "The previous period included"
            if marker not in f["evidence"]:
                continue
            bullets.append("- " + f["evidence"][f["evidence"].index(marker):]
                           + f" *{f['recommendation']}*")
        else:
            bullets.append(f"- **{f['title']}.** {f['evidence']} *{f['recommendation']}*")
    if not bullets:
        return ""
    return "\n".join(["### What else the data shows", "", *bullets[:4]])


def answer_question(question: str, ctx) -> str:
    """Route the question, run the handler, and never raise into the UI."""
    try:
        route = route_question(question, ctx.product_names, ctx.category_names)
        reply = HANDLERS[route.handler](route, ctx)
    except Exception as error:  # noqa: BLE001 - show a friendly message instead of a traceback
        logger.exception("AI assistant failed on question: %s", question)
        return (f"Sorry, I couldn't complete that analysis ({type(error).__name__}: {error}). "
                f"Try rephrasing the question or ask something else.")
    try:
        extra = _findings_section(route, ctx)
    except Exception:  # noqa: BLE001 - the main answer is still useful without it
        logger.exception("Findings section failed for: %s", question)
        extra = ""
    if extra:
        reply += "\n\n" + extra
    label = HANDLER_LABELS.get(route.handler)
    return reply + (f"\n\n*Analysis used: {label}.*" if label else "")


# --------------------------------------------------
# PAGE
# --------------------------------------------------

def main() -> None:
    page_header(
        "AI Business Assistant",
        "Ask why something changed in your shop.",
    )

    try:
        ctx = SimpleNamespace(**load_context())
    except Exception as error:  # noqa: BLE001
        st.error(f"Could not load business insights: {error}")
        st.stop()

    # ---------- chat history ----------
    if "messages" not in st.session_state:
        st.session_state.messages = [{
            "role": "assistant",
            "content": ("Hi! Ask me why a number in your shop changed. You can name a "
                        "product or category, or pick a question below."),
        }]

    # ---------- suggested questions ----------
    st.write("Try asking:")
    columns = st.columns(len(SUGGESTIONS))
    for column, suggestion in zip(columns, SUGGESTIONS):
        if column.button(suggestion):
            st.session_state.pending = suggestion

    # ---------- display chat ----------
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # ---------- process a new question ----------
    prompt = st.chat_input("Ask about your sales, profit or stock...")
    prompt = prompt or st.session_state.pop("pending", None)

    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        st.session_state.messages.append({
            "role": "assistant",
            "content": answer_question(prompt, ctx),
        })
        st.rerun()

    st.caption(
        f"The assistant always compares the latest {PERIOD_DAYS} days with the "
        f"{PERIOD_DAYS} days before them. The period chosen in the sidebar applies "
        "to the other pages."
    )
    caption = f"Analysis based on data available through {_date(ctx.end)}."
    if DATA_IS_SAMPLE:
        caption += (" The data is synthetic sample data, so results illustrate the "
                    "method and do not describe real customer behaviour.")
    st.caption(caption)


main()