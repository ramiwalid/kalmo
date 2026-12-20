# Kalmo

Product spec and non-negotiables: @claude_code_project_blueprint.md
Production setup (Vercel and Neon): DEPLOYMENT.md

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

- In production `vercel.json` sends `/api/*` to FastAPI and the rest to Next.js; elsewhere
  `next.config.ts` forwards `/api`. The browser must only call its own domain: a cookie from another
  one breaks sign-in on iPhones.
- The API runs as many short-lived copies with a read-only disk. Keep shared state in Postgres (as
  `core/ratelimit.py` does) and write files only to the temp folder.
- Production installs `backend/uv.lock`. Run `uv lock` after changing dependencies, and
  `VERCEL_SUPPORT_LARGE_FUNCTIONS=1 vercel build` to check that the bundle still builds.
- `scripts/vercel_build.py` runs on every deploy and migrates the production database.
- New routes need `CurrentUser`; `test_hardening.py` fails for any that answer without a session.

- Log changes are queued offline (`frontend/src/lib/offline.ts`). Entry ids come from the client
  so a retry can't log twice. Keep new log mutations idempotent.
- The iPhone keyboard covers the page without resizing it, so `dvh` and `bottom: 0` put inputs and
  lists behind it. Sheets size to the visible area through `lib/viewport.ts` (`--vvh`, `--kb`);
  use `<Sheet full>` for anything with a search field over a list.
- Bump `buster` in `offline.ts` when a cached response changes shape, and `CACHE` in
  `public/sw.js` when the caching rules change.
- USDA's newest Foundation archive is missing files, so `ingest_usda.py` pins an older release.
- Most food rows are `long_tail` (store brands): outside the HNSW and GIN indexes, reached through
  a GiST index by nearest words. Queries must say `NOT f.long_tail` / `f.long_tail` exactly as the
  partial indexes do, or Postgres scans 500k rows.
- `Macros.carb_g` is total carbs; with `net_carbs` on, display and the solver subtract `fiber_g`.
  Targets have no fibre, so `remaining.carb_g - remaining.fiber_g` is the net carbs left.
- The barcode reader's WASM is copied into `public/zxing/` by `npm run build`/`dev` (not committed).
  Unknown barcodes go to Open Food Facts once, then live in `foods` as `source = 'off'`.
