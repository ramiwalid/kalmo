# DEPLOYMENT.md — Production Readiness & Deployment Guide

This guide outlines everything required to prepare the **Adaptive Nutrition & Metabolic Feedback Engine** for daily mobile use in production.

**Target Production Stack:**
* **Frontend (Next.js PWA):** Vercel (with custom domain bought/managed via Vercel)
* **Backend (FastAPI):** Railway or Fly.io (always-on, no cold starts)
* **Database (PostgreSQL + `pgvector` + `pg_trgm`):** Neon or Supabase

---

## 1. Frontend & Mobile PWA Polish (`/frontend`)

Before deploying to Vercel, ensure the app feels like a native iOS/Android app when added to a phone's home screen.

* **Web App Manifest (`src/app/manifest.ts` or `public/manifest.json`):**
  * Set `"display": "standalone"`, `"orientation": "portrait"`.
  * Configure `"theme_color"` and `"background_color"` to match the dark-mode background (`#09090B`).
  * Include 192x192 and 512x512 PNG icons.
* **iOS Safari Meta Tags (`src/app/layout.tsx`):**
  * Add `apple-touch-icon` (180x180 PNG) in `public/` and reference it in metadata.
  * Set `appleWebApp: { capable: true, statusBarStyle: "black-translucent", title: "..." }`.
  * Set viewport to `viewportFit: "cover"` so content respects the notch/Dynamic Island and home indicator via `env(safe-area-inset-*)`.
* **Prevent iOS Auto-Zoom:**
  * Audit **all** `<input>`, `<textarea>`, and `<select>` elements (especially food search, meal logging, and AI chat inputs) to ensure computed font-size is at least `16px` (`text-base` in Tailwind) on mobile. Mobile Safari automatically zooms in on anything smaller.
* **API URL Configuration:**
  * Replace any hardcoded `http://localhost:8000` calls with `process.env.NEXT_PUBLIC_API_URL`.
  * Verify `npm run build` and `npm run typecheck` pass with zero errors.

---

## 2. Backend & Security Hardening (`/backend`)

* **Authentication & LLM Protection (Critical):**
  * Ensure all protected endpoints—especially AI chat/logging and meal solver routes—require valid authentication (JWT, Clerk, or Supabase Auth).
  * Add basic rate limiting (e.g., `slowapi`) on LLM endpoints so accidental loops or bots cannot drain API credits.
* **CORS Configuration:**
  * Read allowed origins from an environment variable `CORS_ORIGINS` (comma-separated).
  * Include `http://localhost:3000`, the Vercel preview URL, and the final custom Vercel domain (`https://yourdomain.com`, `https://www.yourdomain.com`).
* **Healthcheck Endpoint:**
  * Expose `GET /health` returning `200 OK` (and optionally verifying DB connectivity) for Railway/Fly.io zero-downtime deploys.
* **Production Server & Containerization:**
  * Provide a clean `Dockerfile` (or `Procfile` / `railway.toml`) running `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
  * Ensure `requirements.txt` or `pyproject.toml` pins all dependencies cleanly.

---

## 3. Database & Migrations (Neon / Supabase)

Once you start logging your real daily weight and meals, schema changes must never wipe production data.

* **Alembic Migrations:**
  * Initialize and configure Alembic in `/backend` if not already set up.
  * Ensure the initial migration explicitly enables extensions:
    ```sql
    CREATE EXTENSION IF NOT EXISTS pg_trgm;
    CREATE EXTENSION IF NOT EXISTS vector;
    ```
  * Ensure `DATABASE_URL` supports SSL (`?sslmode=require`) for Neon/Supabase connections.
* **USDA Data Seeding:**
  * Make `scripts/ingest_usda.py` idempotent (safe to re-run without duplicating rows) and configurable via `DATABASE_URL` so it can seed the production database once from your local machine or a one-off job.

---

## 4. Environment Variables Checklist

Create/update `.env.example` in both `/frontend` and `/backend` with the following keys (never commit actual secrets):

### Frontend (Configure in Vercel Dashboard)
* `NEXT_PUBLIC_API_URL` — Production FastAPI URL (e.g., `https://api.yourdomain.com` or your Railway URL)
* Auth public keys (if using Clerk / Supabase Auth)

### Backend (Configure in Railway / Fly.io Dashboard)
* `DATABASE_URL` — Neon/Supabase PostgreSQL connection string (with SSL)
* `CORS_ORIGINS` — `https://yourdomain.com,https://www.yourdomain.com`
* `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` — LLM provider key (set a hard monthly spend limit in the provider's billing dashboard)
* `JWT_SECRET` / Auth secret keys
* `ENVIRONMENT=production`

---

## 5. Prompt to Give Claude Code

Paste this into Claude Code to execute the prep work:

> Read `DEPLOYMENT.md`. Audit the entire codebase (`frontend/` and `backend/`) against Sections 1–4 and make all necessary code changes to get us production-ready for Vercel + Railway + Neon. Specifically:
> 1. Set up the PWA manifest, iOS meta tags, safe-area padding, and verify all mobile inputs are >= 16px.
> 2. Lock down CORS, add a `/health` endpoint, add rate limiting to the AI endpoints, and ensure auth protects all user/LLM routes.
> 3. Configure Alembic migrations (including `pg_trgm` and `vector` extensions) and a production `Dockerfile` for the backend.
> 4. Create `.env.example` files for both frontend and backend, then run `pytest` and `npm run build` to verify everything passes.