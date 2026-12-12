# Homeance Backend Architecture

## 1. Clean Layered Architecture

```mermaid
flowchart TD
    FE["Frontend (Next.js or Vue.js PWA)"]
    APP["Entry: main.py, app/main.py, dependencies.py"]
    API["Layer 1 — API Routes (app/api/): households.py, chores.py, plans.py, rewards.py"]
    SCH["Layer 2 — Validation (app/schemas/): common.py, household.py, chore.py, plan.py, reward.py"]
    SVC["Layer 3 — Business Logic (app/services/): chore_catalog.py, chore_service.py, fairshare_solver.py, planner_service.py, planner_helpers.py, household_service.py, rewards_service.py"]
    DB["Layer 4 — Database (app/db/): database.py, readers.py, repository.py, events.py"]
    SQL[("homeance.db (SQLite — 8 tables)")]

    FE <-->|"HTTPS / JSON"| APP
    APP --> API
    API <-->|"Pydantic checks"| SCH
    API --> SVC
    SVC <-->|"Read / Save"| DB
    DB <-->|"SQL"| SQL
```

### What each folder does

- `main.py`, `app/main.py`, `app/dependencies.py` — Starts FastAPI, sets CORS for the frontend, and connects the routers and database.
- `app/api/` (`households.py`, `chores.py`, `plans.py`, `rewards.py`) — Receives HTTP requests and sends JSON back. No maths or SQL here.
- `app/schemas/` (`common.py`, `household.py`, `chore.py`, `plan.py`, `reward.py`) — Checks incoming and outgoing JSON data using Pydantic.
- `app/services/` (`chore_catalog.py`, `chore_service.py`, `fairshare_solver.py`, `planner_service.py`, `planner_helpers.py`, `household_service.py`, `rewards_service.py`) — Holds all core logic: Belgian Eurostat chores, chore CRUD/swaps/EMA completions, Week-1 50/50 split, Kajibuntan WEF1 rebalance, and the Joy Jar spinning wheel.
- `app/db/` (`database.py`, `readers.py`, `repository.py`, `events.py`) — Creates `homeance.db` using Python `sqlite3` and saves or reads the 8 tables.
- `app/static/` (`poc.html`, `poc.css`, `poc.js`, `homeance-logo.svg`) — Simple 5-step black-and-white POC page at `/poc`.

---

## 2. Database Entities and Relationships (8 Tables)

```mermaid
erDiagram
    HOUSEHOLDS ||--|{ PARTNERS : "has"
    HOUSEHOLDS ||--o{ ROOMS : "has"
    HOUSEHOLDS ||--o{ CHORES : "tracks"
    HOUSEHOLDS ||--o{ WEEKLY_PLANS : "saves"
    HOUSEHOLDS ||--o{ REWARD_OFFERS : "has"
    HOUSEHOLDS ||--o{ DOMAIN_EVENTS : "logs"
    ROOMS ||--o{ CHORES : "contains"
    PARTNERS ||--o{ CHORES : "assigned to"
    CHORES ||--o{ CHORE_COMPLETIONS : "records"
    PARTNERS ||--o{ CHORE_COMPLETIONS : "completes"
    PARTNERS |o--o{ REWARD_OFFERS : "suggests"
```

- `HOUSEHOLDS` — The couple's shared home, current week.
- `PARTNERS` — Partner A and Partner B, their available minutes, and active weekdays.
- `ROOMS` — Active rooms selected for the home (e.g. Kitchen, Bathroom, Bedroom).
- `CHORES` — Chore tasks, duration, frequency, current owner, and Enjoy it / Like it / Neutral / Rather skip it / Dislike it ratings.
- `CHORE_COMPLETIONS` — Log of done or skipped chores and real minutes spent (used for EMA).
- `WEEKLY_PLANS` — Saved Week 1 and Week 2+ split results (minutes, effort, and WEF1 check).
- `REWARD_OFFERS` — Shared Joy Jar rewards for the 6-slice spinning wheel.
- `DOMAIN_EVENTS` — Simple activity history (setup, plans, completions, swaps, wheel spins).
