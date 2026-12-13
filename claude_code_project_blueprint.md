# CLAUDE.md — Adaptive Nutrition & Metabolic Feedback Engine

## 1. Project Overview
We are building an **Adaptive Nutrition & Metabolic Feedback Engine** designed for users managing body recomposition, post-bulk cuts, or lean bulks. Unlike passive calorie trackers, this app closes the feedback loop using time-series signal processing, deterministic optimization, and a tool-calling AI assistant.

**Target Platforms:** Web & Mobile via a **mobile-first Progressive Web App (PWA)**. It must feel like a native iOS/Android app when installed to a home screen while scaling cleanly to desktop viewports.

---

## 2. Core Engineering Principles (Non-Negotiable)
1. **Zero LLM Math:** The LLM **never** calculates calories, macros, TDEE, or meal portions. It only handles natural language intent, entity extraction, and conversational synthesis. All arithmetic, database lookups, and optimizations **must** execute in deterministic Python services.
2. **Offline-Resilient & Fast:** Logging a meal should take < 5 seconds. Food search must target < 50ms latency using self-hosted PostgreSQL hybrid search.
3. **Type Safety Everywhere:** Strict TypeScript on the frontend; Pydantic v2 models and SQLAlchemy/SQLModel typing on the backend.
4. **No Shame UX:** Going over budget is treated as a math problem, not a moral failure. Avoid aggressive red warning states; use neutral amber/blue cues paired with actionable rebalancing options.

---

## 3. System Architecture & Tech Stack

### Frontend (`/frontend`)
- **Framework:** Next.js (App Router) + TypeScript
- **Styling:** Tailwind CSS + `shadcn/ui` (customized for a sleek, modern athletic aesthetic)
- **PWA:** `@ducanh2912/next-pwa` (or native Next.js App Router `manifest.ts` + service worker) with Apple touch icons, `viewport-fit=cover`, and safe-area-inset padding.
- **Charts:** Recharts or Visx (for Raw vs. Trend Weight, Adaptive TDEE, and Weekly Calorie Budget curves).
- **State/Data Fetching:** TanStack Query (React Query) for optimistic UI updates when logging food.

### Backend (`/backend`)
- **Framework:** FastAPI (Python 3.11+)
- **Database:** PostgreSQL 16+ with extensions:
  - `pg_trgm` (fuzzy lexical search)
  - `pgvector` (semantic embeddings for food descriptions)
- **Math & Optimization:** `numpy`, `scipy.optimize` (Linear Programming for Macro Tetris), `pandas` (optional, prefer lightweight `numpy` for speed).
- **AI / Agent Layer:** Tool-calling loop using Anthropic Claude or OpenAI SDK with structured outputs.

### Repository Structure
```text
/
├── CLAUDE.md
├── docker-compose.yml        # Postgres (pgvector/pg_trgm), Backend, Frontend
├── frontend/                 # Next.js PWA
│   ├── src/app/
│   ├── src/components/
│   └── src/lib/
└── backend/                  # FastAPI + Math Services
    ├── app/
    │   ├── api/              # Route handlers
    │   ├── core/             # Config, DB, Auth
    │   ├── models/           # DB & Pydantic schemas
    │   ├── services/
    │   │   ├── food_search.py    # Hybrid pg_trgm + pgvector search
    │   │   ├── metabolic.py      # EWMA/Kalman trend weight & Adaptive TDEE
    │   │   ├── macro_solver.py   # scipy.optimize Linear Programming solver
    │   │   ├── rebalancer.py     # Rolling 7-day calorie budget engine
    │   │   └── agent.py          # Tool-calling orchestrator
    │   └── scripts/
    │       └── ingest_usda.py    # USDA FoodData Central ETL pipeline
    └── tests/
        ├── unit/             # Math, solver, and TDEE unit tests
        └── evals/            # NL-to-USDA resolution & agent accuracy evals
```

---

## 4. Must-Have Core Features (MVP Scope)

### Feature 1: Self-Hosted Hybrid Food Search (USDA FoodData Central)
- Ingest USDA FoodData Central (Foundation Foods + SR Legacy + Branded subset) into Postgres.
- Implement a hybrid search query combining:
  - `pg_trgm` similarity for exact/typo-tolerant lexical matching.
  - `pgvector` cosine similarity for semantic matching (e.g., "lean ground beef" -> "Beef, ground, 93% lean meat / 7% fat").
  - User-frequency reranking (boost foods the user logs often).
- Support custom staple foods and saved meals.

### Feature 2: Noise-Filtered "True Weight" & Adaptive TDEE
- **Trend Weight:** Implement an Exponentially Weighted Moving Average (EWMA) or 1D Kalman Filter to smooth daily scale noise (water/glycogen/sodium shifts) and handle missed weigh-in days gracefully.
- **Adaptive TDEE:** Calculate rolling expenditure over a 14–28 day window using actual logged intake and trend weight delta ($\Delta \text{Weight} \times 7700\text{ kcal/kg}$ or $3500\text{ kcal/lb}$).
- **Weekly Check-In:** Automatically recommend small weekly calorie adjustments ($\pm 50$ to $150\text{ kcal}$) to maintain a target rate of loss/gain (e.g., $0.5\%$–$1.0\%$ bodyweight/week).

### Feature 3: Conversational Logging with Smart Clarification
- Users can log via natural text or voice-to-text (e.g., *"200g chicken breast, 250g jasmine rice, 1 tbsp olive oil"*).
- The agent parses items, queries `search_usda_food`, and calculates exact macros via Python.
- **Smart Clarification Rule:** Only ask a follow-up question if an ambiguity creates a **> 75 kcal variance** (e.g., raw vs. cooked weight for meat/rice, or "a bowl" of oats). Silently resolve low-variance details using sensible defaults and let the user tap to edit.

### Feature 4: Dynamic "Damage Control" Rolling 7-Day Re-Budgeting
- Track calories on both a **daily** and **rolling 7-day** basis.
- If a user overshoots their daily target, offer 3 deterministic recovery paths:
  1. **Even Spread:** Trim the surplus evenly across the remaining days of the week.
  2. **Rest-Day Pull:** Pull carbs/calories primarily from upcoming rest days while keeping training-day targets intact.
  3. **Absorb & Shift:** Keep daily targets unchanged and recalculate the projected goal date.

### Feature 5: "Macro Tetris" Meal Solver (Linear Programming)
- Given remaining daily macros (Protein, Carbs, Fat) and a user's selected "pantry staples" (e.g., chicken breast, whey, rice, Greek yogurt, peanut butter), use `scipy.optimize.linprog` / `minimize` to solve for exact gram weights that hit targets within $\pm 2\text{g}$ while respecting realistic portion bounds (min/max grams per food).

### Feature 6: Adherence & Slip-Up Diagnostics
- Periodically analyze logged data to surface actionable patterns (e.g., *"You exceeded your target on 3 of your last 4 low-carb days after 7 PM"*).

---

## 5. UI / UX Design System (Mobile-First & Modern)

### Visual Aesthetic
- **Theme:** Dark-mode first (think MacroFactor, Whoop, Linear, or Apple Fitness+). Crisp slate/zinc backgrounds (`#09090B` / `#18181B`), subtle `1px` borders (`#27272A`), and high-contrast typography.
- **Typography:** Clean geometric sans-serif (`Inter` or `Geist`) with **`tabular-nums`** (`font-variant-numeric: tabular-nums`) on **all** numbers, macros, weights, and timers so digits never jitter.
- **Color Semantics:**
  - Protein: Emerald / Teal
  - Carbs: Sky / Blue
  - Fat: Amber / Gold
  - Calories / Primary Accent: Crisp White or Electric Indigo
  - Over-budget states: Soft Amber (never harsh alarming red).

### Mobile & Web Responsive Layout
- **Mobile (< 768px):**
  - Fixed **Bottom Navigation Bar** with 4 primary tabs (`Today`, `Log / AI`, `Trends`, `Solver`) + safe-area-inset-bottom padding.
  - **Floating Quick-Add / AI Mic Button** reachable by the thumb.
  - Swipe-to-delete or tap-to-edit on food log rows.
  - Bottom drawers/sheets (Vaul / Radix Dialog) instead of centered modals for mobile interactions.
- **Desktop (>= 768px):**
  - Clean collapsible **Left Sidebar** + multi-column dashboard grid (Today's Macros + AI Assistant panel side-by-side).
- **Dashboard Clarity:**
  - Top of `Today` view: Clean macro rings or horizontal progress bars showing Remaining vs. Consumed, plus a subtle pill showing the **Rolling 7-Day Budget** status.
  - `Trends` view: Interactive chart overlaying faint dots (raw daily scale weight) with a smooth, bold line (filtered trend weight) and a secondary chart for Adaptive TDEE.

---

## 6. Claude Code Workflow, Skills & Guardrails

### How to Work in This Repo
1. **Plan Before Coding:** Before implementing a new feature or modifying DB schemas, output a brief bulleted plan listing the files to create/edit and the math/API contracts.
2. **Build Incrementally in Phases:**
   - **Phase 1:** Docker setup, Postgres schema (`pgvector`/`pg_trgm`), USDA ingestion script, hybrid search endpoint, and basic Next.js PWA shell.
   - **Phase 2:** Food logging CRUD + EWMA/Kalman trend weight & Adaptive TDEE engine + Trends dashboard.
   - **Phase 3:** `scipy` Macro Tetris solver + Rolling 7-day rebalancer.
   - **Phase 4:** Tool-calling AI Assistant + Automated Eval Suite.
3. **Test Everything Deterministic:**
   - Every math service (`metabolic.py`, `macro_solver.py`, `rebalancer.py`) **must** have `pytest` unit tests covering edge cases (e.g., missing weigh-in days, impossible macro constraints, huge calorie surpluses).
4. **Verify Before Finishing:**
   - Run `pytest` in `/backend` after backend changes.
   - Run `npm run typecheck` and `npm run build` in `/frontend` after frontend changes.

### Reusable Prompts for Claude Code
When kicking off a session in Claude Code, use these focused directives:
- **Kickoff:** *"Read CLAUDE.md. Let's start Phase 1: scaffold the Docker Compose stack with Postgres (pgvector + pg_trgm), FastAPI backend, and Next.js PWA frontend. Propose the initial DB schema first."*
- **Math Verification:** *"Write `metabolic.py` for EWMA trend weight and Adaptive TDEE, then write pytest unit tests simulating a 21-day cut with 3 missed weigh-ins and a 2lb water-weight spike."*
- **UI Polish:** *"Audit the `Today` and `Log` views for mobile ergonomics: ensure all touch targets are >= 44px, numbers use `tabular-nums`, and modals render as bottom sheets on mobile."*
- **Eval Harness:** *"Create an eval script in `backend/tests/evals/` with 15 messy real-world meal logs to benchmark our NL-to-USDA entity resolution accuracy and calorie MAE."*