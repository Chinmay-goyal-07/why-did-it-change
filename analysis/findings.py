"""Turns analysis results into plain-language findings (what changed, why, what to do).

Every number in a finding is computed here from the data. A language model
can later rewrite these sentences, but it should never invent the numbers.

Each finding is a dictionary (see core/schema.md):
    type, severity, title, metric, change_amount, change_percent,
    share_of_total_change, evidence, recommendation, impact
"""

import pandas as pd

from analysis.anomalies import (
    detect_daily_anomalies,
    detect_margin_squeezes,
    detect_stockout_gaps,
)
from analysis.contributions import calculate_contributions
from analysis.drivers import calculate_revenue_drivers
from analysis.festivals import festivals_in_period, festivals_just_before
from core.formatting import inr

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _finding(type_, severity, title, evidence, recommendation, metric="revenue",
             change_amount=None, change_percent=None, share=None, impact=0.0):
    def clean(x):
        return None if x is None or pd.isna(x) else float(x)

    return {
        "type": type_,
        "severity": severity,
        "title": title,
        "metric": metric,
        "change_amount": clean(change_amount),
        "change_percent": clean(change_percent),
        "share_of_total_change": clean(share),
        "evidence": evidence,
        "recommendation": recommendation,
        "impact": float(abs(impact)),
    }


def _severity(impact: float, base: float) -> str:
    share = abs(impact) / base if base else 0
    if share >= 0.05:
        return "high"
    if share >= 0.015:
        return "medium"
    return "low"


def _date(ts) -> str:
    return pd.Timestamp(ts).strftime("%d %b")


def _names(items, limit=3) -> str:
    items = list(items)
    shown, extra = items[:limit], len(items) - limit
    if extra > 0:
        return ", ".join(shown) + f" and {extra} more"
    if len(shown) > 1:
        return ", ".join(shown[:-1]) + " and " + shown[-1]
    return shown[0] if shown else ""


def _last_prices(frame: pd.DataFrame) -> pd.Series:
    """Most recent selling price of each product in a period."""
    return frame.sort_values("date").groupby("product_name")["unit_price"].last()


def generate_findings(
    period,
    cur: pd.DataFrame,
    prev: pd.DataFrame,
    history: pd.DataFrame,
    products: pd.DataFrame,
    purchases: pd.DataFrame,
    dead_stock: pd.DataFrame,
    top_n: int = 3,
) -> list[dict]:
    """
    period:      object with cur_start, cur_end, prev_start, prev_end (core.periods.Period)
    cur, prev:   sales for the two periods (from core.data.get_sales)
    history:     all sales up to the end of the current period
    products:    products table
    purchases:   all purchases up to the end of the current period
    dead_stock:  result of core.data.get_dead_stock()
    """
    findings: list[dict] = []
    base = float(prev["revenue"].sum())
    total_change = float(cur["revenue"].sum()) - base
    total_pct = total_change / base * 100 if base else None

    drivers = calculate_revenue_drivers(cur, prev).set_index("product_name")
    contrib = calculate_contributions(cur, prev, top_n=10**9).set_index("product_name")
    stockouts = detect_stockout_gaps(history, purchases, products, period.cur_end)
    if not stockouts.empty:
        stockouts = stockouts[stockouts["end"] >= period.prev_start]
    last_before, last_now = _last_prices(prev), _last_prices(cur)
    stockout_names = set(stockouts["product_name"]) if not stockouts.empty else set()

    prev_fests = festivals_in_period(period.prev_start, period.prev_end)
    cur_fests = festivals_in_period(period.cur_start, period.cur_end)
    seasonal = [f for f in prev_fests if f not in cur_fests] if total_change < 0 else []

    # 1. Overall summary ---------------------------------------------------
    direction = "fell" if total_change < 0 else "rose"
    vol, price = float(drivers["volume_effect"].sum()), float(drivers["price_effect"].sum())
    lead = contrib.sort_values("change", ascending=(total_change < 0)).head(3)
    lead_text = ", ".join(
        f"{name} ({inr(row['change'])}, {row['share_of_total_change']:.0f}% of the change)"
        for name, row in lead.iterrows()
    )
    vol_text = f"{'Fewer' if vol < 0 else 'More'} units sold {'cut' if vol < 0 else 'added'} {inr(abs(vol))}"
    price_text = (
        "selling prices did not change" if abs(price) < 1
        else f"price changes {'cut' if price < 0 else 'added'} {inr(abs(price))}"
    )
    evidence = (
        f"Revenue {direction} from {inr(base)} to {inr(base + total_change)}. "
        f"{vol_text}; {price_text}. Biggest contributors: {lead_text}."
    )
    if seasonal:
        evidence += (
            f" The previous period included {_names(seasonal)}, so part of this is the "
            "normal slowdown after a festival."
        )
    recommendation = (
        f"Start with {lead.index[0]}, the biggest single contributor."
        if len(lead) else "No product stands out."
    )
    if seasonal:
        recommendation += " Compare against the same period last year before reacting."
    findings.append(_finding(
        "summary", _severity(total_change, base),
        f"Revenue {direction} {abs(total_pct or 0):.1f}% ({inr(total_change)})",
        evidence, recommendation, change_amount=total_change,
        change_percent=total_pct, impact=total_change,
    ))

    # 2. Products that drove the change ------------------------------------
    falling = total_change < 0
    movers = contrib[contrib["change"] < 0] if falling else contrib[contrib["change"] > 0]
    movers = movers[(movers["change"].abs() >= 0.015 * base) & ~movers.index.isin(stockout_names)]
    movers = movers.sort_values("change", ascending=falling).head(top_n)
    low_names = set(products.loc[products["stock_qty"] <= products["reorder_level"], "name"])

    for name, row in movers.iterrows():
        d = drivers.loc[name]
        q0, q1 = int(d["previous_quantity"]), int(d["current_quantity"])
        p0 = float(last_before.get(name, d["previous_price"]))
        p1 = float(last_now.get(name, d["current_price"]))
        price_moved = abs(p1 - p0) > 0.005 * max(p0, 1)
        parts = [f"Units sold went from {q0} to {q1}"]
        parts.append(
            f"and the selling price moved from {inr(p0)} to {inr(p1)}" if price_moved
            else f"while the selling price stayed at {inr(p1)}"
        )
        text = " ".join(parts) + "."
        if q1 == 0:
            text += " It made no sales at all this period."
        if seasonal and falling and q0 > 0 and q1 <= 0.7 * q0:
            text += f" The previous period included {_names(seasonal)}, so this is likely seasonal."

        if q1 == 0:
            rec = ("If it is a seasonal item, stop reordering it. Otherwise discount or "
                   "bundle it to clear the remaining stock.")
        elif seasonal and falling and q1 <= 0.7 * q0:
            rec = "Expect this after festivals. Order less of it once the festival has passed."
        elif not falling:
            rec = ("It is already low on stock, so reorder now to keep selling."
                   if name in low_names else "Keep enough stock to keep up with demand.")
        else:
            rec = ("Check whether a competitor, a price change or a stock problem "
                   "explains the drop.")
        verb = "fell" if falling else "rose"
        findings.append(_finding(
            "product_change", _severity(row["change"], base),
            f"{name} revenue {verb} {abs(row['percentage_change'] if pd.notna(row['percentage_change']) else 100):.0f}%"
            f" ({inr(row['change'])})",
            text, rec, change_amount=row["change"], change_percent=row["percentage_change"],
            share=row["share_of_total_change"], impact=row["change"],
        ))

    # 3. Stock-outs --------------------------------------------------------
    for _, s in stockouts.iterrows():
        text = (
            f"No sales from {_date(s['start'])} to {_date(s['end'])} ({int(s['days'])} days), "
            f"although it normally sells about {s['baseline_daily_units']:.1f} units a day."
        )
        text += (f" A restock arrived on {_date(s['restock_date'])}."
                 if pd.notna(s["restock_date"]) else " It is still out of stock.")
        text += f" Estimated lost sales: about {inr(s['lost_revenue'])}."
        if s["end"] < period.cur_start:
            text += " This lowered the previous period's sales, so the current period looks stronger."
        findings.append(_finding(
            "stockout", _severity(s["lost_revenue"], base),
            f"{s['product_name']} ran out of stock for {int(s['days'])} days",
            text,
            "Raise its reorder level so stock covers the supplier's delivery time, "
            "and reorder earlier.",
            change_amount=-s["lost_revenue"], impact=s["lost_revenue"],
        ))

    # 4. Margin squeezes ---------------------------------------------------
    for _, m in detect_margin_squeezes(cur, prev).head(top_n).iterrows():
        name = m["product_name"]
        if m["cause"] in ("cost_increase", "both"):
            now_price = float(last_now.get(name, m["current_price"]))
            old_price = float(last_before.get(name, m["previous_price"]))
            text = (f"Average cost per unit rose from {inr(m['previous_cost'])} to {inr(m['current_cost'])}"
                    + (f" while the selling price stayed at {inr(now_price)}."
                       if m["cause"] == "cost_increase"
                       else f", and the selling price fell from {inr(old_price)} to {inr(now_price)}."))
            text += f" The extra cost took about {inr(-m['cost_effect'])} off profit this period."
            target = m["current_cost"] / (1 - m["previous_margin"] / 100)
            rec = (f"Raise the price to about {inr(target)} to restore the old "
                   f"{m['previous_margin']:.0f}% margin, or negotiate the cost with the supplier.")
            impact = -m["cost_effect"]
        else:
            text = (f"The selling price fell from {inr(last_before.get(name, m['previous_price']))} to "
                    f"{inr(last_now.get(name, m['current_price']))} while cost stayed near {inr(m['current_cost'])}."
                    f" The lower price took about {inr(-m['price_effect'])} off profit.")
            rec = "Check that the extra units sold are worth the lower margin."
            impact = -m["price_effect"]
        findings.append(_finding(
            "margin", _severity(impact, base * 0.2),  # margin impacts are smaller; judge against profit
            f"{name} margin fell from {m['previous_margin']:.1f}% to {m['current_margin']:.1f}%",
            text, rec, metric="profit", change_amount=-impact, impact=impact,
        ))

    # 5. Price changes -----------------------------------------------------
    both_periods = last_before.index.intersection(last_now.index)
    changed = [
        n for n in both_periods
        if abs(last_now[n] - last_before[n]) > 0.01 * last_before[n] and n in drivers.index
    ]
    for name in changed:
        d = drivers.loc[name]
        p0, p1 = float(last_before[name]), float(last_now[name])
        q0, q1 = int(d["previous_quantity"]), int(d["current_quantity"])
        raised = p1 > p0
        net = float(d["revenue_change"])
        if abs(net) < 0.005 * base:
            rec = "Too early to tell: the net effect on revenue is small so far. Keep watching."
        elif not raised:
            rec = ("The discount paid for itself: extra units more than covered the lower price."
                   if net > 0 else
                   "The discount did not pay for itself: the extra units did not cover the lower price.")
        else:
            rec = ("Customers accepted the higher price, and revenue went up."
                   if net > 0 else
                   "The higher price lost more in units than it earned. Consider rolling it back.")
        findings.append(_finding(
            "price_change", _severity(abs(d["price_effect"]), base),
            f"{name} price {'raised' if raised else 'cut'} from {inr(p0)} to {inr(p1)}",
            f"Price effect {inr(d['price_effect'])}, volume effect {inr(d['volume_effect'])}. "
            f"Units sold went from {q0} to {q1}. Net revenue change: {inr(net)}.",
            rec, change_amount=net, impact=abs(d["price_effect"]),
        ))

    # 6. Dead stock --------------------------------------------------------
    if not dead_stock.empty:
        value = float(dead_stock["stock_value"].sum())
        top = dead_stock.head(3)
        listing = "; ".join(f"{r['name']} ({int(r['days_unsold'])} days)" for _, r in top.iterrows())
        findings.append(_finding(
            "dead_stock", _severity(value, base * 3),
            f"{len(dead_stock)} items have not sold for 60+ days ({inr(value)} tied up)",
            f"Longest unsold: {listing}.",
            "Discount, bundle or return these to the supplier, and do not reorder them.",
            metric="stock", change_amount=-value, impact=value,
        ))

    # 7. Low stock on fast sellers ----------------------------------------
    sold = cur.groupby("product_name")["quantity"].sum()
    low = products[products["stock_qty"] <= products["reorder_level"]]
    fast = low[low["name"].map(sold).fillna(0) >= 10]
    if not fast.empty:
        listing = "; ".join(
            f"{r['name']} ({int(r['stock_qty'])} left, reorder at {int(r['reorder_level'])})"
            for _, r in fast.head(4).iterrows()
        )
        findings.append(_finding(
            "low_stock", "medium",
            f"{len(fast)} fast-selling items are at or below their reorder level",
            listing + ".", "Reorder these now so they do not run out.",
            metric="stock", impact=0.0,
        ))

    # 8. Unusual days ------------------------------------------------------
    odd = detect_daily_anomalies(history, period.cur_end, report_days=period.cur_days)
    for _, a in odd.reindex(odd["z_score"].abs().sort_values(ascending=False).index).head(2).iterrows():
        findings.append(_finding(
            "anomaly", "medium" if abs(a["z_score"]) >= 3.5 else "low",
            f"Unusual sales on {_date(a['date'])}: {inr(a['revenue'])} vs about {inr(a['expected'])} expected",
            f"That is {abs(a['z_score']):.1f} standard deviations "
            f"{'above' if a['direction'] == 'high' else 'below'} the recent pattern.",
            "Check for a festival, local event, power cut or stock-out that day.",
            change_amount=a["revenue"] - a["expected"], impact=a["revenue"] - a["expected"],
        ))

    findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], -f["impact"]))
    return findings
