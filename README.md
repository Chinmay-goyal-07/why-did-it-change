# WhyDidItChange? 📊

**AI-powered business intelligence for local shops.**
Most tools show *what* your numbers are. WhyDidItChange tells you *what changed, where it changed, and what the data says caused it.*

> Example: "Why did my revenue fall 30% this month?"
> → Product A sales fell 40%, mostly in one category, while average order value dropped 12%. Here is the evidence. Here is what to check next.

---

## Features

| Feature | What it does |
|---|---|
| Data upload | Upload CSV/Excel or connect a SQL database |
| Period comparison | Compare any two time periods (e.g. this month vs last month) |
| Change investigation | Ranks which products, categories or regions explain the change |
| Anomaly detection | Flags unusual sales, stock or margin movements |
| AI assistant | Ask "why" questions in plain language; answers cite the data |
| Reports | Visual reports with written explanations |

## How the "why" engine works

1. **SQL / pandas** compute metrics and compare two periods.
2. **Contribution analysis** splits a change into volume and price effects and ranks the biggest contributors.
3. **Statistics** (z-scores, rolling averages) flag anomalies.
4. **A language model** only *explains* the computed results. It never reads raw data or invents numbers.

## Tech stack

- Python, Streamlit (interface)
- pandas, NumPy (data processing)
- Plotly (charts)
- SQLAlchemy + PostgreSQL or SQLite (database)
- An LLM API for explanations and chat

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
app.py          Entry point and Overview page
pages/          Streamlit pages (Sales, Inventory, AI Assistant)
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
| Person A: Data & AI Lead | _name_ | `analysis/`, `database/`, `data/`, `notebooks/` |
| Person B: Application & Interface Lead | Chinmay | `app.py`, `pages/`, `ui/` |
| Shared | both | `core/` (agree changes before merging) |

## Roadmap

- [ ] Week 1: dataset, schema, database, basic app with four pages
- [ ] Week 2: change detection and anomaly detection
- [ ] Week 3: AI explanations and chat interface
- [ ] Week 4: dashboard polish, testing, deployment

See [docs/project_plan.md](docs/project_plan.md).

## Status

🚧 In development. Sample data is synthetic and for demonstration only.

## License

MIT. See [LICENSE](LICENSE).
