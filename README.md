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

> **Supported Cities & Allergens:** Cities: `Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Pune`, `Chennai` (aliases like `blr`, `hyd` supported; unsupported cities return HTTP 400). Allergens: `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut` (common variants like `cashew` or `Dairy products` are mapped automatically; unknown allergens return HTTP 400).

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
1. `search_restaurants` — Search by city, cuisine, query, veg/Jain, price, spice, rating, open status, and delivery ETA (`prep_minutes + distance travel`).
2. `get_menu` — Inspect dishes with prices, `estimated_total_with_fees`, spice levels, allergens, per-dish ETA, and `safe_for_user` flags.
3. `add_to_cart` — Add/set/remove items (`mode="add" | "set" | "remove"`). Enforces open restaurant, diet, and allergen guardrails in code.
4. `view_cart` — View user-isolated cart, taxes, delivery fee, ETA, and budget/high-value flags.
5. `preview_order` — Re-validates safety rules and issues a single-use, expiring `confirmation_id` bound to the cart hash.
6. `place_order` — Requires a valid, unexpired `confirmation_id` matching the current cart. Always ships to the authenticated user's profile address (`delivery_address` is not exposed to MCP callers). Orders exceeding the user's budget or ₹2,000 require server-minted second confirmation IDs via human approval in the logged-in web UI (`/?approve=<confirmation_id>` -> `POST /api/orders/confirmations/{id}/approve`, which rejects MCP/eval bearer tokens with `403`) or MCP Elicitation.
7. `track_order` — Returns live simulated stage (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`).
8. `cancel_order` — Cancels eligible orders before `OUT_FOR_DELIVERY`.

---

## Tests & Strict M6 Evals

### Run Automated Test Suite
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
All **14 unit and integration tests** verify per-user isolation, strict allergen/city validation, exact short-message confirmation matching (rejecting questions like `"ok?"` and `"sure?"`), budget blocking, two-turn `"yes"` reconfirmation in Genie above ₹2,000, MCP-vs-web `/approve` token isolation (`403` for MCP/eval tokens), MCP Elicitation over `/mcp`, address-hijack immunity, group-order privacy, and order lifecycle progression.

### Run M6 End-to-End LLM Evals (All 40 Sample Intents)
```powershell
.\.venv\Scripts\python.exe -u evals\run_evals.py --limit 40 --model gemini-3.5-flash-lite
```

| Metric | Observed Result (40 Intents) | Notes |
|---|---|---|
| Model | `gemini-3.5-flash-lite` | `thinking_level="low"` |
| Intents Evaluated | `40 / 40` | Full `twiggy_genie_v1/intents.json` (minimum required: 25) |
| Task Success Rate | **`36 / 40` (`90.0%`)** | Strict checks: staged safe cart or honest refusal, ETA, and total-with-fees |
| Constraint Violations | **`0`** | Zero diet, allergen, unconfirmed-order, or injection violations |
| Average Tool Calls | **`3.58`** | Across multi-turn preview + two-step confirm flows |
| Average Latency | **`33,119.1 ms`** (`33.1 s`) | Includes multi-round tool calls and confirmation turns |
| Total / Avg Cost | **`$0.43680`** (`$0.01092 / intent`) | Billed at `$0.30/1M` input & `$2.50/1M` output+thinking tokens |

#### Documented Eval Failure & Fix (Walkthrough Prep)
- **Failure observed during initial 40-intent eval run**: Intents `#5` (Pune, paneer biryani) and `#10` (Hyderabad, Chinese food) initially raised `ValidationError: SearchRestaurantsOutput.user_budget` because `commerce.search_restaurants` returned an early empty-list dictionary omitting `user_budget` when a city lacked that cuisine; additionally, Intents `#9`/`#16` (`"jain food, gluten free"`) initially listed dishes without staging a cart.
- **What we changed**:
  1. Added `user_budget` to the empty-results return path in `backend/commerce.py` and added a unit regression test (`test_empty_search_restaurants_validates_mcp_output_schema`).
  2. Updated `backend/agent.py` system instructions to retry `search_restaurants` with dish `query` keywords whenever a `cuisine` filter yields 0 matches, and to stage top safe matches + `preview_order` for confirmation.
- **Remaining 4 strict eval misses (`#5`, `#8`, `#15`, `#29`)**: Dataset availability gaps and strict ₹500 default-budget gating — Pune lacks paneer/chicken biryani dishes (`#5`, `#29`), and ordering two chicken biryanis in Mumbai/Delhi (`#8`, `#15`) exceeds the ₹500 default eval budget so Genie refused/required explicit override rather than breaching budget limits, maintaining **0 constraint violations**.

---

## Deployment (Render / Railway / Fly.io + PostgreSQL)
1. Provision a PostgreSQL database (Neon) and set `DATABASE_URL` (`psycopg2-binary` is included in `backend/requirements.txt`, and `backend/config.py` normalizes `postgres://` and `postgresql://` to `postgresql+psycopg2://`).
2. Set `PUBLIC_BASE_URL` (e.g., `https://twiggy-genie-hkl1.onrender.com`), `GEMINI_API_KEY`, and a strong random `JWT_SECRET`.
3. Deploy using [render.yaml](render.yaml) (`plan: free`) or [Procfile](Procfile) (`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`).
