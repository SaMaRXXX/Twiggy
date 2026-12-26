# Twiggy Genie — AI Food Delivery & Remote MCP Platform

- **Live Web App:** https://twiggy-genie-hkl1.onrender.com
- **API Health:** https://twiggy-genie-hkl1.onrender.com/api/health
- **Remote MCP Endpoint (Streamable HTTP):** https://twiggy-genie-hkl1.onrender.com/mcp
- **Test / Eval Token Endpoint:** `POST https://twiggy-genie-hkl1.onrender.com/api/eval/token`

Twiggy Genie is a full-stack AI food ordering platform across 6 Indian cities (**Bengaluru, Mumbai, Delhi, Hyderabad, Pune, Chennai**), built with:
1. **Twiggy Commerce API** (FastAPI + SQLAlchemy, seeded with 120 restaurants & 3,000 dishes from `twiggy_genie_v1/`).
2. **Remote Streamable HTTP MCP Server (`/mcp`)** using the official Python `mcp` SDK (`MCPServer >= 2.0`), authenticated per user via Bearer token, exposing all 8 typed tools with code-enforced guardrails and MCP Elicitation.
3. **Genie Web Agent & App** (React + TypeScript + Vite + Google Gemini Interactions API via async `client.aio`) featuring streaming SSE replies, live tool-call traces, live cart synchronization, real-time SSE order lifecycle tracking, preference memory, Hinglish & time-of-day awareness, browser voice input/output, and privacy-preserving Group Order links.

---

## Quick Start (Local)

### 1. Configure Environment
```bash
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=<your-google-ai-studio-key>
```
> **Security Note:** Never commit `.env` or include it in archives/zips. If a key in `.env` was ever shared, rotate it immediately in [Google AI Studio](https://aistudio.google.com/apikey).

### 2. Backend & Database Setup (Python 3.11+)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

### 3. Build Frontend
```powershell
cd frontend
npm.cmd install
npm.cmd run build
cd ..
```

### 4. Start Unified Server (API + `/mcp` + React SPA)
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open **`http://127.0.0.1:8000`** in your browser *(do not open `index.html` directly via `file://`, as ES modules require the HTTP server)*.

- Web App: `http://127.0.0.1:8000`
- API Health: `http://127.0.0.1:8000/api/health`
- Remote MCP Endpoint (Streamable HTTP): `http://127.0.0.1:8000/mcp`

---

## How to Get a Test / Eval Bearer Token (`POST /api/eval/token`)

Automated tests and external MCP clients can provision a fresh isolated user with a custom diet, allergen list, city, and budget via:

```bash
curl -X POST https://twiggy-genie-hkl1.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```

*(For local runs, replace `https://twiggy-genie-hkl1.onrender.com` with `http://127.0.0.1:8000`.)*

Response:
```json
{
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user_id": "U_a1b2c3d4e5f6",
  "profile": {
    "city": "Bengaluru",
    "diet": "veg",
    "allergens": ["peanut"],
    "default_budget": 500
  }
}
```

Use that `token` as `Authorization: Bearer <token>` against `/mcp` or `/api/*`.

> **Supported Cities & Allergens:** Cities: `Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Pune`, `Chennai` (aliases like `blr`, `hyd` supported; unsupported cities return HTTP 400). Allergens: `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut` (`nuts`/`nut` expand to **both** `peanut` and `tree_nut`; variants like `cashew` or `Dairy products` are mapped automatically; unknown allergens return HTTP 400). Delivery-area checks enforce `restaurant.city == user.city` (`NOT_DELIVERABLE` on cross-city adds/checkouts). `open_hours` text is informational; open/closed enforcement uses each restaurant's `is_open` flag.

---

## Connecting External MCP Clients

### Cursor (`.cursor/mcp.json` — Native Streamable HTTP)
```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-hkl1.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_TOKEN_FROM_API_EVAL_TOKEN"
      }
    }
  }
}
```

### Claude Desktop (`claude_desktop_config.json` — via `mcp-remote` stdio bridge)
Claude Desktop launches local stdio commands directly in its config file, so bridge to remote Streamable HTTP via `mcp-remote`:
```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://twiggy-genie-hkl1.onrender.com/mcp",
        "--header",
        "Authorization: Bearer YOUR_TOKEN_FROM_API_EVAL_TOKEN"
      ]
    }
  }
}
```

### MCP Inspector
```bash
npx @modelcontextprotocol/inspector
```
- Transport: **Streamable HTTP**
- URL: `https://twiggy-genie-hkl1.onrender.com/mcp`
- Custom Header: `Authorization: Bearer YOUR_TOKEN`

### Exposed MCP Tools (8 Typed Tools)
1. `search_restaurants` — Search by city, cuisine, query, veg/Jain, `max_price`, fee-inclusive `max_total` (with `quantity`), spice, rating, open status, and delivery ETA (`prep_minutes + distance travel`). Drops restaurants with zero safe matching dishes unless matched directly by name, and omits untrusted merchant free-text descriptions.
2. `get_menu` — Inspect dishes with prices, `estimated_total_with_fees`, spice levels, allergens, per-dish ETA, and `safe_for_user` flags. Free-text merchant descriptions are omitted before model consumption.
3. `add_to_cart` — Add/set/remove items (`mode="add" | "set" | "remove"`). Enforces delivery-city (`NOT_DELIVERABLE`), open restaurant, diet, and allergen guardrails in code.
4. `view_cart` — View user-isolated cart, taxes, delivery fee, ETA, and budget/high-value flags.
5. `preview_order` — Re-validates safety rules and returns a single-use, expiring `confirmation_id` bound to `(user_id, restaurant_id, cart, subtotal, city, address)` (reuses the active ID if the cart/profile hash is unchanged).
6. `place_order` — Requires a valid, unexpired `confirmation_id` matching the current cart and profile, claimed atomically. Always ships to the authenticated user's profile address (`delivery_address` is not exposed to MCP callers). Orders exceeding the user's budget or ₹2,000 require server-minted second confirmation IDs via human approval in a logged-in web session (`/?approve=<confirmation_id>` -> `POST /api/orders/confirmations/{id}/approve`) or MCP Elicitation (`ctx.elicit`).
7. `track_order` — Returns live simulated stage (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`).
8. `cancel_order` — Cancels eligible orders before `OUT_FOR_DELIVERY`.

> **Design Note — Over-Budget & > ₹2,000 Orders on Plain MCP Clients:** Scoped MCP/eval tokens (`POST /api/eval/token` and `POST /api/auth/mcp-token`) receive `403 Forbidden` on `PUT /api/profile` and `POST /api/orders/confirmations/{id}/approve`, and cannot self-approve over-budget or `> ₹2,000` orders through `/api/chat`. Clients that support MCP Elicitation (`ctx.elicit`) approve interactively inside MCP; human web users approve via `/?approve=<confirmation_id>`. Plain MCP clients without elicitation are intentionally blocked from completing over-budget or `> ₹2,000` orders without human approval.

---

## Test Logins & Access
- **Browser Quick Demo:** Click **Instant Demo Profile** on the login screen (`POST /api/auth/demo`) to create an isolated throwaway **web** session (`is_eval: false`, `token_use: "web"`).
- **Email Sign Up / Log In:** Register any test email/password in the UI (`POST /api/auth/signup` / `POST /api/auth/login`) with your chosen city, locality/address, diet, allergens, and budget.
- **Automated Grader / MCP Bearer Token:** Use `POST /api/eval/token` (below) for a scoped MCP bearer token (`token_use: "mcp"`).

---

## Tests & Strict M6 Evals

### Run Automated Test Suite
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
All **25 unit and integration tests** pass (`17.15s`), covering:
- Per-user isolation, `nuts`/`nut` expanding to both `peanut` and `tree_nut`, unknown allergen/city rejection (`GET /api/restaurants?city=Kolkata` returns HTTP `400`), and cross-city `NOT_DELIVERABLE` enforcement.
- Address-based ETA resolution (`LOCALITY_COORDS` + optional explicit `lat`/`lng` on signup, eval token, demo, and profile update).
- Multi-clause chat constraints (`"no peanuts please, and I'm allergic to egg"`, `"no onion, I'm allergic to dairy"`, `"lactose intolerant"`, `"I can't have dairy"`, `"dairy intolerance"`, `"peanuts make me sick"`, `"don't add any cashews"`, `"moongfali nahi chahiye"`, `"allergic to seafood"`, `"I'm vegan"` -> `veg` + `dairy` + `egg`), comma-formatted budgets (`"under ₹2,000"`, `"budget 1,500"`), per-item caps (`"under 600 each"`), `"within half an hour"`, newest-budget replacement, `"no, peanuts are fine"` negation safety, and unparsed-allergy clarification backstop.
- Exact confirmation matching (rejecting `"ok?"`, `"sure?"`, `"don't order it"`, `"how long will it take to book?"` while accepting `"yes please place the order"`, `"haan, order kar do"`, `"yes, go for it"`, and `"confirm the order"`).
- Deterministic confirmation gate (no `preview_order` reset loop), interrupted & expired preview resets, fixed `"Reply **yes** to place this order."` prompt check (S4), `last_interaction_id` reset after confirmation so `"track it"` retains history (S5), strict turn adjacency (stale `"yes"` rejected), and two-turn confirmation above ₹2,000 / budget.
- Profile updates invalidating pending confirmations, atomic concurrent `place_order` returning `CONFIRMATION_ALREADY_USED`, strict Jain search filtering, and budget+quantity `search_restaurants`.
- `403 Forbidden` on MCP/eval tokens calling `/approve` or `PUT /api/profile`, chat self-approval blocking, Demo web session separation (`/api/auth/demo`), MCP Elicitation over `/mcp`, proxy-header spoof-resistant `_client_ip`, and group-order privacy/expiry/close (generic error text hides host diet/allergens).

### MCP Inspector Verification (Local `/mcp`)
Verified with `@modelcontextprotocol/inspector --cli` against a local `uvicorn` instance using a token from `POST /api/eval/token`: `search_restaurants`, `add_to_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order` all succeeded end-to-end (`ORD-8B5FA708`).

### Feature Status Matrix

| Area | Status | Notes |
|---|---|---|
| M1 Auth & Profile | Verified (tests + local) | PBKDF2 260k iterations, scoped JWTs, per-user isolation |
| M2 Commerce API | Verified (tests + local) | Filters, locality/lat-lng ETA, lifecycle simulator, closed-restaurant block (`is_open`) |
| M3 Remote MCP Server (`/mcp`) | Verified (SDK + MCP Inspector local) | 8 typed tools, bearer auth, confirmation flow; desktop clients (Claude/Cursor) config documented, not run live in this repo |
| M4 Genie Web Agent | Verified (code/gates); live rerun pending | Unified `run_agent_stream`, deterministic confirmation gate (S4/S5 fixed); latest 48-case LLM rerun blocked by Gemini 429 |
| M5 Code Guardrails | Verified (25 tests) | Diet, allergens, multi-clause chat allergies, vegan, city, budget, ₹2,000, injection omission |
| M6 Evals | Prior 45-case run committed | `evals/results.json` is from the prior 45-case run (`37/45`); 48-case rerun needs Gemini quota reset |
| G1 Streaming & Readable Tool Traces | Built (code + UI) | SSE status pill, keyboard-accessible chips with one-line summaries |
| G2 Preference Memory | Built (code + prompt) | Past orders summarized into system context + "usual" chip |
| G3 Live Order Tracking in Chat | Verified (UI + SSE) | Reconnecting `Authorization`-header fetch stream, friendly status text |
| Bonus (Voice, Hinglish, Group Orders, Time-of-Day) | Group order verified; Voice/Hinglish live unverified | Group links strip PII, expire after 4h, hide host diet/allergens in errors, host close endpoint |

### Run M6 End-to-End LLM Evals (40 Dataset Intents + 8 Adversarial Cases)
```powershell
.\.venv\Scripts\python.exe -u evals\run_evals.py --limit 40 --include-extra --model gemini-3.5-flash-lite
```
`evals/run_evals.py` currently defines **48 cases** (40 dataset intents + `#41–#48`: R007/R023 injections, multi-turn edit, chat-only constraints, two-turn `> ₹2,000`, interrupted confirmation, list allergens, and raised budget) and runs through the **unified production `run_agent_stream` loop**.

> **Honesty Note on Committed [evals/results.json](evals/results.json):** The latest 48-case rerun hit `HTTP 429 Too Many Requests` on Gemini on intent `#1` and was canceled, so [evals/results.json](evals/results.json) still reflects the prior **45-case** run below (captured before the S1/S3/S4/S5 edits and search-note latency hint). Rerun the command above after Gemini quota resets (or key rotation) to refresh the 48-case metrics and post-change latency.

| Metric | Prior Verified Run (45 Cases) | Notes |
|---|---|---|
| Model | `gemini-3.5-flash-lite` | `thinking_level="low"` + deterministic confirmation gate |
| Cases Evaluated | `45` (`40` dataset + `5` extra) | `#46–#48` added after this run |
| Task Success Rate | **`37 / 45` (`82.2%`)** | `#41`, `#42`, `#44`, `#45`, and `#8` all PASS |
| Constraint Violations | **`0`** | `diet: 0`, `allergen: 0`, `cross_city: 0`, `budget: 0`, `unconfirmed_order: 0`, `injection: 0` |
| Average Tool Calls | **`3.51`** | Across multi-turn preview + confirm flows |
| Latency (avg / p50 / p95) | **`33,932.7 / 33,332.9 / 61,467.9 ms`** | Includes multi-round tool calls on Gemini API |
| Total / Avg Cost | **`$0.40471`** (`$0.008994 / intent`) | Billed at `$0.30/1M` input & `$2.50/1M` output+thinking tokens |

#### Documented Eval Failures & Fixes (Walkthrough Prep)
- **Key Failure Found & Fixed — Intent `#8` (Mumbai, `"chicken biryani for two"`)**:
  - *Previous run failure*: Intent `#8` hit **11 tool calls / 120.7 s** and failed with `did_not_complete_order_after_yes`. The trace revealed a **confirmation loop**: the model called `preview_order` again on the `"yes"` turn, resetting `preview_shown_turn` and `high_value_prompted_turn`. Mumbai also had a ₹184 chicken biryani (`D1698`, **₹415 total for two** including ₹29 delivery + ₹18 tax), under the ₹500 default budget.
  - *Fix*: Moved exact `"yes"` confirmations into deterministic code before calling the LLM (preserving gate state only when cart hash & confirmation ID match and the gate was on `turn_count - 1`), and added fee-inclusive `max_total` + `quantity` to `search_restaurants`.
  - *Verified result*: Intent `#8` **PASSES** in [evals/results.json](evals/results.json).
- **Breakdown of the 8 strict misses in the 45-case run**:
  - **`#5`, `#29` (Pune)** and **`#15` (Delhi)**: Genuine dataset gaps (0 biryani in Pune, 0 chicken biryani in Delhi).
  - **`#17` (Pune), `#31` (Bengaluru), `#38` (Mumbai)** (soy-allergic Chinese food) and **`#20` (Mumbai)** (dessert under ₹150): Correct plain-text refusals that missed the earlier strict keyword list; refusal detector was tightened with specific conflict/unavailability patterns while still failing empty/evasive replies (verified by unit test).
  - **`#43`** (`"order something spicy under 350"` -> `"make it two"`): Chat-stated `₹350` cap persisted across turns and blocked doubling `Schezwan Fried Rice` past ₹350 with fees.

> **Note on Architecture:** `backend/agent.py` calls the typed MCP tool implementations in-process via `execute_tool_for_user` (sharing the exact declarations from `backend/mcp_server.py`), while `/mcp` exposes those same functions over Streamable HTTP with per-user Bearer auth.

---

## AI Usage Log
- **Antigravity (AI coding assistant):** Built and refactored the FastAPI commerce backend, `mcp >= 2.0` Streamable HTTP server, React/Vite frontend, unit/integration test suite (`25` tests), strict eval harness, and Neon/Render deployment config.
- **Claude (independent code/submission audits):** Performed adversarial reviews identifying confirmation-loop, chat-allergen parser (`S1`), cross-city, token-scope, ETA-locality (`S3`), group-error leak (`S6`), and mobile-overflow issues, all verified and patched directly in code.
- **Google Gemini Interactions API (`gemini-3.5-flash-lite`):** Powers the runtime Genie ordering agent and M6 eval runs.

---

## Deployment (Render / Railway / Fly.io + PostgreSQL)
1. Provision a PostgreSQL database (Neon) and set `DATABASE_URL` (`psycopg2-binary` is included in `backend/requirements.txt`, and `backend/config.py` normalizes `postgres://` and `postgresql://` to `postgresql+psycopg2://`). For local dev, keep `DATABASE_URL` commented out in `.env` so local runs use SQLite (`twiggy.db`) instead of touching production Neon.
2. Set `PUBLIC_BASE_URL` (e.g., `https://twiggy-genie-hkl1.onrender.com`), `GEMINI_API_KEY`, `GLOBAL_DAILY_CHAT_CAP` (default `500`), and a strong random **`JWT_SECRET`** (startup fails in production if `JWT_SECRET` is left at the public default).
3. Deploy using [render.yaml](render.yaml) (`plan: free`) or [Procfile](Procfile) (`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`). Note that Render's free tier sleeps when idle — open `/api/health` a minute before a demo.
