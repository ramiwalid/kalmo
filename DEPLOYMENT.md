# Deploying Kalmo

Vercel runs the site and the API as one project (`vercel.json`), and Neon holds the database.

```
phone ── https://yourdomain.com ── Vercel ─┬─ /api/* ── backend/  (FastAPI) ── Neon
                                           └─ the rest ─ frontend/ (Next.js)
```

Vercel Services, which runs both halves in one project, is in beta.

## 1. Database (Neon)

1. Create a project: Postgres 17 or 18, region **AWS US East 1 (N. Virginia)**. Vercel runs the API
   there by default, and every request makes several database calls. If you pick another region, set
   the matching one in Vercel under Settings > Functions.
2. Press **Connect** and copy the connection string twice: with **Connection pooling** on (its host
   contains `-pooler`) and off.
3. Fill the database from your own computer, once. The last command takes 10 minutes or more:

```sh
cd backend && source .venv/bin/activate
export DATABASE_URL='postgresql://...'    # the one WITHOUT -pooler
alembic upgrade head
python -m app.scripts.ingest_usda
unset DATABASE_URL
```

The ingest prints which database it's loading into first. If it's interrupted, run it again: nothing
is duplicated, and your logs and food ids are kept.

## 2. Site and API (Vercel)

1. Add new project > import this repo. Keep the root directory at the top of the repo, and choose the
   **Services** framework preset.
2. Add these environment variables before the first deploy, for **Production** only. Otherwise preview
   deployments would use your real data.

| Name | Value |
|---|---|
| `DATABASE_URL` | the Neon string **with** `-pooler` |
| `DATABASE_URL_UNPOOLED` | the Neon string **without** it (used for migrations) |
| `SIGNUP_CODE` | a secret you make up, e.g. from `openssl rand -hex 8` |
| `ANTHROPIC_API_KEY` | your Claude key |
| `VERCEL_SUPPORT_LARGE_FUNCTIONS` | `1` (the API is big: it carries the search model and the solver) |

3. Deploy, then open `https://<your project>.vercel.app/api/health`. It should say `{"status":"ok"}`.
4. Buy or add your domain under **Domains**. Choose either `yourdomain.com` or `www` as the main one and
   let the other redirect to it: sign-ins and offline data belong to one address.

Don't set `NEXT_PUBLIC_API_URL` or `CORS_ORIGINS`. The site and the API share a domain.

## 3. First use

1. Open your domain, choose **Create an account**, and enter your `SIGNUP_CODE`.
2. On your phone: Share > **Add to Home Screen** (Safari), or menu > **Install app** (Chrome).
3. Delete `SIGNUP_CODE` in Vercel and redeploy, to close sign-up. Set it again to invite someone.
4. Set a monthly spend limit in the Claude Console.

Your local account and demo data stay on your computer; the live app starts empty.

## Later

- **Updates:** push to `main` and Vercel redeploys both halves together. Production builds migrate the
  database first. If a migration fails, so does the build, and the live version stays up.
- **Schema changes:** `alembic revision --autogenerate -m "..."`, read the file it writes, and try it
  locally before pushing. The old version keeps running during the deploy, so add columns first and
  remove old ones in a later push.
- **After a quiet spell** the first request is slower, while Vercel starts the API and Neon wakes up.
- **Claude limits:** 12 messages a minute and 100 a day per account, then the built-in parser takes
  over. Change them with `ASSISTANT_PER_MINUTE` and `ASSISTANT_PER_DAY`.
- **Before inviting others:** there is no password reset, email verification or account deletion yet.
- **If you outgrow this:** `backend/Dockerfile` runs the API on any container host. Then set
  `NEXT_PUBLIC_API_URL` to its address for the site, so `/api` is still served from your own domain.
