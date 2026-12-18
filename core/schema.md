# Data Schema (the contract between Person A and Person B)

**Rule:** Person B builds pages against these names. Any change must be agreed by both people and updated here first.

All dates are `YYYY-MM-DD`. All money is in INR (₹).

## products

| Column | Type | Notes |
|---|---|---|
| product_id | integer, PK | |
| name | text | |
| category | text | e.g. Grocery, Clothing |
| supplier | text | optional |
| cost_price | numeric | current purchase price |
| selling_price | numeric | current selling price |
| stock_qty | integer | current stock on hand |
| reorder_level | integer | alert when stock falls to this |

## sales

| Column | Type | Notes |
|---|---|---|
| sale_id | integer, PK | |
| date | date | |
| product_id | integer, FK to products | |
| quantity | integer | |
| unit_price | numeric | price actually charged |
| unit_cost | numeric | cost at time of sale (for profit) |
| customer_id | integer, nullable | |
| region | text, nullable | area / store, if applicable |

Derived: `revenue = quantity * unit_price`, `profit = quantity * (unit_price - unit_cost)`.

## purchases

| Column | Type | Notes |
|---|---|---|
| purchase_id | integer, PK | |
| date | date | |
| product_id | integer, FK to products | |
| quantity | integer | |
| unit_cost | numeric | |
| supplier | text | |

## customers (optional, later)

| Column | Type | Notes |
|---|---|---|
| customer_id | integer, PK | |
| name | text | |
| first_purchase_date | date | |

## Data access functions (`core/data.py`)

Pages call these and never run SQL directly. Each returns a pandas DataFrame.

| Function | Returns |
|---|---|
| `get_products()` | all rows of `products` |
| `get_sales(start, end)` | sales between two dates, with `product_name`, `category`, `revenue` and `profit` added |
| `get_purchases(start, end)` | purchases between two dates |
| `get_low_stock()` | products at or below reorder level |
| `get_dead_stock(days=60)` | products with no sales in the last N days |

## Analysis output format (`analysis/findings.py`)

`generate_findings(...)` returns a list of findings, sorted by priority. Each finding is a dictionary:

```json
{
  "type": "margin",
  "severity": "medium",
  "title": "Sunflower Oil 1L margin fell from 16.6% to 9.7%",
  "metric": "profit",
  "change_amount": -1523.7,
  "change_percent": null,
  "share_of_total_change": null,
  "evidence": "Average cost per unit rose from ₹121 to ₹131 while the selling price stayed at ₹145.",
  "recommendation": "Raise the price to about ₹157 to restore the old 17% margin.",
  "impact": 1523.7
}
```

| Field | Meaning |
|---|---|
| type | summary, product_change, stockout, margin, price_change, dead_stock, low_stock, anomaly |
| severity | high, medium or low (impact compared with the previous period's revenue) |
| metric | revenue, profit or stock |
| change_amount | change in rupees (negative = loss); may be null |
| change_percent | percentage change; may be null |
| share_of_total_change | **percent** (46.0 means 46%) of the overall change; null when not relevant |
| impact | absolute rupee size, used only for sorting |

## Analysis modules

| Module | Purpose |
|---|---|
| `metrics.py` | revenue, profit, margin and period comparison |
| `contributions.py` | which products or categories drove the change |
| `drivers.py` | revenue change split into volume and price effects (product level) |
| `profit_drivers.py` | profit change split into volume, price and cost effects |
| `anomalies.py` | unusual sales days, stock-out gaps, margin squeezes |
| `inventory.py` | low stock, current stock-outs, dead stock, reorder suggestions |
| `investigation.py` | drill into one category across two periods |
| `insights.py` | summary text and metrics bundle (`generate_business_insights`) |
| `findings.py` | structured findings with evidence and recommendations (`generate_findings`) |
| `festivals.py` | approximate festival calendar for seasonal explanations |
