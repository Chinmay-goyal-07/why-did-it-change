# WhyDidItChange? 📊

**AI-powered business intelligence for local shops.**
Most tools show *what* your numbers are. WhyDidItChange tells you *what changed, where it changed, and what the data says caused it.*

> Example: "Why did my revenue fall 30% this month?"
> → Product A sales fell 40%, mostly in one category, while average order value dropped 12%. Here is the evidence. Here is what to check next.

---

## Features

| Feature | What it does |
|---|---|
| Period comparison | Compare the latest 7 or 30 days, or this month against last month |
| Change investigation | Ranks which products and categories drove a change, and splits it into volume, price and cost effects |
| Findings | Plain-language findings with evidence and a recommendation, ordered by priority |
| Anomaly and stock detection | Flags stock-outs, margin squeezes, dead stock, low stock and unusual sales days |
| Assistant | Ask "why" questions in plain language. Answers are computed from your data and show their evidence |
| Data upload | *Planned:* upload your own CSV or Excel files |
## How the "why" engine works

1. **SQL / pandas** compute metrics and compare two periods.
2. **Contribution analysis** splits a change into volume and price effects and ranks the biggest contributors.
3. **Driver analysis** splits revenue and profit changes into volume, price and cost effects, so the parts add up exactly to the total.
4. **Detectors** flag stock-outs, margin squeezes, dead stock and unusual sales days, and a festival calendar helps separate seasonal dips from real problems.
5. **The assistant is rule-based, not an LLM.** It matches your question to one of these analyses and writes the answer from fixed templates. Every number is calculated from your data, never invented, and each answer shows its evidence.
## Tech stack

- Python, Streamlit (interface)
- pandas, NumPy (data processing)
- Plotly (charts)
- CSV files are used as data
- pytest for tests


## Getting started

```bash
# 1. Clone
git clone <repo-url>
cd why-did-it-change

# 2. Create a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env             # then fill in your values

# 5. Run
streamlit run app.py
```

## Project structure

```
app.py          Entry point and page router
pages/          Streamlit pages (Overview, Sales, Inventory, AI Assistant)
ui/             Reusable interface components and charts
core/           Data access layer and schema (shared by both teammates)
analysis/       The "why" engine: metrics, contribution, anomalies, insights
database/       SQL schema, queries and seed scripts
data/           Raw, processed and sample data
notebooks/      Exploration and cleaning
tests/          Automated tests
docs/           Architecture, plan and screenshots
```

See [docs/architecture.md](docs/architecture.md) for details and [core/schema.md](core/schema.md) for the data contract.

## Team

| Role | Person | Owns |
|---|---|---|
| Person A: Data & AI Lead | Jiten | `analysis/`, `database/`, `data/`, `notebooks/` |
| Person B: Application & Interface Lead | Chinmay | `app.py`, `pages/`, `ui/` |
| Shared | both | `core/`  |

## Roadmap

- [x] Week 1: dataset, schema, database, basic app with four pages
- [x] Week 2: change detection and anomaly detection
- [x] Week 3: AI explanations and chat interface
- [ ] Week 4: dashboard polish, testing, deployment

See [docs/project_plan.md](docs/project_plan.md).

## Status

🚧 In development. Sample data is synthetic and for demonstration only.

## License

MIT. See [LICENSE](LICENSE).
