# Contributing

## Branches

- `main`: always runs; never commit directly
- `feature/ui-<name>`: interface work (Person B)
- `feature/analysis-<name>`: data and analysis work (Person A)

## Workflow

1. Pull the latest `main`.
2. Create a branch for your task.
3. Commit small and often with clear messages (`Add KPI cards with period deltas`).
4. Open a pull request and ask your teammate to review it.
5. Merge after the app still runs with `streamlit run app.py`.

## Rules

- Never commit `.env`, passwords, API keys or large raw data files.
- Changes to `core/schema.md` or `core/data.py` need both people's agreement.
- Pages call `core/data.py` only, never SQL or file paths directly.
- Keep functions small and name them for what they return.

## Commit message style

`Add ...`, `Fix ...`, `Update ...`, `Refactor ...`
