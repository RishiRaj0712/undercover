# Status

The pilot is being built to `docs/PLAN.md`. Phases 1 and 2 of 6 are done.

## What's built

- `backend/`: loads `data/` into SQLite and serves the claims, policies, claim history, handlers and the agent's instructions. It records steps, decisions, payments and sign-offs, and blocks a payment over $1,000 until a handler signs off
- `agent/`, `dashboard/` and `e2e/`: still the hello-world skeleton

## How to run it

- `npm run dev`: start the backend (localhost:8000, API docs at `/docs`) and the dashboard (localhost:5173)
- `uv run -m backend.seed`: reset the database, with every claim waiting
- `npm run check`: run every check

The database is `backend/undercover.db`, created on the first start. `DATABASE_PATH` points to another file.
