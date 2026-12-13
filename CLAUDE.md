# Trendline

Product spec and non-negotiables: @claude_code_project_blueprint.md

## Commands

Backend (from `backend/`, virtualenv in `.venv`):

- `pytest` after any backend change. Needs a local Postgres; uses the `fitness_test` database.
- `ruff check app tests && ruff format app tests && mypy app` (add `alembic` to the ruff paths after a migration)
- `python -m tests.evals.run_evals` after touching `nl_parser`, `resolver`, `units`, `staples` or
  `food_search`. Needs the ingested USDA data. Add cases; don't tune against the holdout set.
- `alembic revision --autogenerate -m "..."` after changing `models/tables.py`

Frontend (from `frontend/`, Node 24 via `.nvmrc`):

- `npm run typecheck && npm run lint && npm run build` after any frontend change
- `npm run gen:api` after changing `backend/app/models/schemas.py` (backend must be running)
- `npm run test:e2e` against running production servers, after `python -m app.scripts.seed_demo`

## Where the spec was read in a particular way

- Trend weight is a Kalman local linear trend, not an EWMA: an EWMA lags during steady loss and
  biases the TDEE estimate.
- The recovery "week" is the 7 days starting on the overshoot day.
- The solver is a mixed-integer program because a food is either skipped or at least its minimum.
- Claude only extracts and explains. Every number comes from `services/`; `agent.py` rejects
  replies containing figures no tool returned, and it can only draft entries, never log them.

## Traps

- Log changes are queued offline (`frontend/src/lib/offline.ts`). Entry ids come from the client
  so a retry can't log twice. Keep new log mutations idempotent.
- Bump `buster` in `offline.ts` when a cached response changes shape, and `CACHE` in
  `public/sw.js` when the caching rules change.
- USDA's newest Foundation archive is missing files, so `ingest_usda.py` pins an older release.
