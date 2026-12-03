# Architecture

## Overview

```
 CSV / Excel / SQL
        |
        v
  database/ (schema + seed)
        |
        v
  core/data.py  <-- the contract: functions that return DataFrames
        |
        +--> analysis/  (metrics, contribution, anomalies, insights)
        |          |
        |          v
        |     LLM (explains computed findings only)
        |
        v
  Streamlit app (app.py, pages/, ui/)
```

## Principles

1. **One data layer.** Pages only call `core/data.py`. Swapping CSV for SQL later changes one file.
2. **Compute first, explain second.** All numbers come from SQL/pandas. The language model only turns verified results into plain language.
3. **Every answer shows evidence.** Findings carry the numbers behind them.
4. **Fixed analysis tools.** The AI assistant chooses from a small set of functions (compare periods, top contributors, price changes, stock-outs, anomalies) rather than free-form querying.
5. **Simple before clever.** Z-scores and thresholds before machine learning.

## Contribution analysis (core idea)

For the revenue change between period 1 and period 2, per product:

- Volume effect = (qty2 - qty1) x price1
- Price effect = (price2 - price1) x qty2

Sum across products to get the total change. Rank products, categories or regions by their share of that change.

## Anomaly detection

- Daily or weekly series per product or category
- Flag points beyond 2 to 3 standard deviations from a rolling mean
- Flag margin drops when unit cost rises and selling price stays flat
- Flag stock-outs and dead stock (no sales for N days)

## Deployment

- Local: `streamlit run app.py`
- Hosted: Streamlit Community Cloud with a hosted database (e.g. Neon or Supabase) or SQLite for the demo
- Secrets go in environment variables or `st.secrets`, never in git
