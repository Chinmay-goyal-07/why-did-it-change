# Project Plan (4 weeks)

## Roles

- **Person A:** Data & AI Lead (dataset, database, analysis, AI insights)
- **Person B (Chinmay):** Application & Interface Lead (Streamlit app, charts, chat UI)

## Week 1: Foundations

| Day | Person A | Person B |
|---|---|---|
| 1 | Create repo, agree schema, start dataset | Set up environment, clone repo, run hello-world app |
| 2 | Clean data, generate sample shop data | Build multipage layout with placeholders |
| 3 | Build database and seed it | Build `core/data.py` and database connection |
| 4 | Write core SQL queries | KPI cards, revenue chart, date filters |
| 5 | Test queries on real data | Integrate pages, error handling, push to GitHub |

## Week 2: Change detection
- A: period comparison, contribution analysis, anomaly detection
- B: period comparison picker, change summary cards, anomaly display

## Week 3: AI layer
- A: findings to LLM explanations, fixed analysis tools
- B: AI Assistant chat page, report page

## Week 4: Polish and ship
- Both: testing, bug fixes, README screenshots, deployment, demo script

## Definition of done (MVP)

- [ ] Upload or load a shop dataset
- [ ] Compare two periods and see KPI changes
- [ ] See a ranked list of what drove the change
- [ ] See flagged anomalies and low or dead stock
- [ ] Ask at least five types of "why" questions and get evidence-backed answers
- [ ] Deployed link and README with screenshots

## Risks

| Risk | Mitigation |
|---|---|
| No real data | Synthetic dataset with planted causes to verify the engine |
| Integration delays | Agree schema Day 1; B builds against CSV first |
| AI invents reasons | LLM only explains computed findings |
| Scope creep | One shop type, one upload format, five question types |
