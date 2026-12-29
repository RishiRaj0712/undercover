# Status

The pilot is being built to `docs/PLAN.md`. Phases 1 to 5 of 6 are done.

## What's built

- `backend/`: loads `data/` into SQLite and serves the claims, policies, claim history, handlers and the agent's instructions. It records steps, decisions, payments and sign-offs, and blocks a payment over $1,000 until a handler signs off
- `agent/`: decides claims from the policy wording, pays approvals of $1,000 or less, and records each step in the backend
- `dashboard/`: the queue, each claim with its decision and the agent's steps, sign-off for payouts over $1,000, and the agent's instructions. Pages update every 2 seconds
- `e2e/`: a browser test of the queue

## How to run it

- `npm run dev`: start the backend (localhost:8000, API docs at `/docs`) and the dashboard (localhost:5173)
- `uv run -m agent`: work every waiting claim, in queue order
- `uv run -m agent CLM-1001`: work one claim
- `uv run -m backend.seed`: reset the database, with every claim waiting
- `npm run check`: run every check

The agent needs the backend running and `OPENROUTER_API_KEY` in `.env`. It uses `openai/gpt-6-luna`, which needs OpenRouter credit, unless `MODEL_NAME` names another model, such as `openrouter/free`.

The database is `backend/undercover.db`, created on the first start. `DATABASE_PATH` points to another file.
