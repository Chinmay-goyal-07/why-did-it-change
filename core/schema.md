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
| `get_sales(start, end)` | sales between two dates, with product name and category joined |
| `get_purchases(start, end)` | purchases between two dates |
| `get_low_stock()` | products at or below reorder level |
| `get_dead_stock(days=60)` | products with no sales in the last N days |

## Analysis output format (`analysis/insights.py`)

The "why" engine returns a list of findings. Each finding is a dictionary:

```json
{
  "title": "Product A sales fell 40%",
  "metric": "revenue",
  "change_amount": -120000,
  "change_percent": -40.0,
  "share_of_total_change": 0.46,
  "evidence": "Units sold dropped from 500 to 300; price unchanged.",
  "recommendation": "Check supplier stock and any competitor pricing."
}
```

Person B can build the report page against this format before the engine exists.
