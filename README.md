# Trendline

A calorie and macro tracker that learns your real energy expenditure from what you eat and weigh.
It is one web app for phones and desktops: on a phone, install it from the browser's
"Add to Home Screen".

- **Today**: macros left, rolling 7-day balance, and three ways to balance out a big day
- **Log**: describe a meal in your own words (typed or spoken), search 42,000 USDA foods, reuse saved
  meals, or enter calories directly. Works offline and syncs later.
- **Trends**: trend weight, adaptive expenditure, weekly target check-in, eating patterns
- **Solver**: exact portions of what's in your kitchen to hit your remaining macros

## Run it

You need Python 3.11+, Node 20.9+ (24 recommended) and Postgres with pgvector
(`brew install postgresql@18 pgvector`).

```sh
# once
createdb fitness && createdb fitness_test
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
python -m app.scripts.ingest_usda     # downloads ~460 MB, takes about 7 minutes
python -m app.scripts.seed_demo       # optional: demo@example.com / demo-password
cd ../frontend && npm install
```

```sh
# each time, in two terminals
cd backend && source .venv/bin/activate && uvicorn app.main:app --reload
cd frontend && npm run dev            # http://localhost:3000, or add: -- --port 3100
```

Offline use needs the production build: `npm run build && npm start`.

**With Docker:** `docker compose up --build`, then
`docker compose exec backend python -m app.scripts.ingest_usda`.

## Try it on your phone

On the same Wi-Fi, open `http://<your computer's IP>:3000` with `npm start` running. For `npm run dev`,
start it with `DEV_ORIGINS=<your computer's IP>`. Browsers allow installing, offline use and the
microphone only over HTTPS, so for those use a tunnel or deploy it.

## Claude (optional)

Meal descriptions are read by a built-in parser, so nothing leaves your machine by default. Claude
handles looser wording and follow-up questions. To turn it on, either

- run `ant auth login` and set `ASSISTANT_MODE=claude` in `.env`, or
- set `ANTHROPIC_API_KEY` (or `ANTHROPIC_TOKEN`) in `.env`.

Meal text and the day's totals are then sent to the Anthropic API, billed to your account.

## Before putting it on the internet

- Serve it over HTTPS and set `COOKIE_SECURE=true`
- Add rate limiting on `/api/auth/*`; there is none
- There is no email verification, password reset or account deletion yet
- Set a real `POSTGRES_PASSWORD` and back up the database

Food data: USDA FoodData Central (public domain). This app gives estimates, not medical advice.
