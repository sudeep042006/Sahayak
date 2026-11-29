# Sahayak — Technical Requirements Document (TRD)

## 1. Architecture Overview
Sahayak uses a **modular monolith** architecture built with **FastAPI**, **SQLAlchemy 2.0**, and **Pydantic v2** inside `/server/app`, mounted with static assets at `/server/static` on port `3000`.

```
/server
  /app
    /config         -> settings.py, database.py
    /modules
      /users        -> Elder, FamilyMember, Pharmacy, UsualMedicine
      /catalog      -> Medicine catalog + JSON-driven schedule policy engine
      /orders       -> Deterministic state machine, items, substitutions, AuditLog
      /voice        -> Dual-mode Sarvam AI / Simulation NLU & read-back adapter
    /seed           -> seeder.py (idempotent initial data loader)
    main.py         -> FastAPI bootstrap, lifespan seeding, router & static mounts
  /data
    drug_schedules.json -> Authoritative drug catalog & schedule policy rules
    sahayak.db          -> Auto-created SQLite fallback DB
  /static               -> Frontend / static files mounted on port 3000
```

Each domain module strictly separates concerns across four files:
- `model.py`: SQLAlchemy ORM entities
- `schema.py`: Pydantic v2 request/response contracts
- `controller.py`: Business logic, guardrails, external API integration
- `router.py`: FastAPI `APIRouter` HTTP endpoints

---

## 2. Zero-Key & Dual-Database Boot
- `config/settings.py` loads environment variables safely with `pydantic-settings` without failing when `.env` is absent.
- `config/database.py`:
  - Checks `DATABASE_URL`. When set (including Supabase `postgresql://` or `postgres://` URIs), normalizes the SQLAlchemy driver to `postgresql+psycopg://` and connects to PostgreSQL.
  - When `DATABASE_URL` is empty, automatically falls back to local SQLite (`sqlite:///./data/sahayak.db` inside `/server/data/sahayak.db`) with `check_same_thread=False`.
- FastAPI lifespan runs `Base.metadata.create_all` and idempotent seeding on startup so the server boots immediately with zero configuration.

---

## 3. Dual-Mode Voice Adapter (`modules/voice`)
- Endpoint: `POST /api/voice/turn` accepts either JSON (`{ transcript, language, elder_id }`) or `multipart/form-data` (`audio` file upload + `language`, `elder_id`, optional `transcript`).
- **Live Mode (`SARVAM_API_KEY` set):**
  - STT (`POST https://api.sarvam.ai/speech-to-text`): Calls Sarvam `saaras:v4` with `mode="codemix"` and catalog medicine `keyterms`.
  - TTS (`POST https://api.sarvam.ai/text-to-speech`): Calls Sarvam `bulbul:v4-flash` with `pace=0.85` and language-appropriate persona (`mr-IN`, `hi-IN`, `en-IN`) for slow, clear elder read-back.
- **Fallback Simulation Mode (`SARVAM_API_KEY` absent or empty):**
  - Never fails or crashes; returns `voice_mode: "FALLBACK_SIMULATION"` and `status: "Sarvam API key not set — Browser Voice & Simulation Mode"`.
  - Parses Marathi, Hindi, and English transcripts (including code-mixed inputs like `"majhi regular aushadhi pathva"`, `"send my usual"`, `"Telma 40 ani Shelcal 500 pathva"`, `"Alprazolam 0.5mg pathva"`, `"status kay aahe"`).
  - Creates/updates a `DRAFT` order (never `PLACED`) or returns status, and generates a slow bilingual read-back string.

---

## 4. Safety Engines & Deterministic State Machine
### 4.1 Drug Schedule Policy Engine (`modules/catalog/controller.py`)
- Loads schedule policies and medicines from `/server/data/drug_schedules.json`.
- Zero hardcoded schedule `if/else` branches: behavior (`blocked`, `requires_prescription`, `pharmacist_verification_required`) is read directly from the loaded schedule policy definition.
- `Schedule X` items (`Alprazolam 0.5mg`, `Diazepam 5mg`) are immediately rejected/blocked from being added to any order.
- `Schedule H` and `Schedule H1` items flag the order and item with `requires_prescription=True`.

### 4.2 Order State Machine (`modules/orders/controller.py`)
Allowed transitions:
- `DRAFT -> PLACED` (ONLY via explicit UI action `POST /api/orders/{id}/confirm`; blocked from voice turns)
- `PLACED -> UNDER_REVIEW`
- `UNDER_REVIEW -> CHANGES_PROPOSED` | `ACCEPTED` | `REJECTED`
- `CHANGES_PROPOSED -> APPROVED` (ONLY via `POST /api/orders/{id}/approve-change` by elder/family) | `REJECTED`
- `APPROVED -> ACCEPTED` | `REJECTED`
- `ACCEPTED -> OUT_FOR_DELIVERY`
- `OUT_FOR_DELIVERY -> DELIVERED`

### 4.3 Payment & Audit Trail
- `payment_method` enum restricted to `CASH_ON_DELIVERY` and `UPI_ON_DELIVERY`.
- Every state change, draft creation/update, substitution proposal, and approval writes an immutable `AuditLog` row (`actor_type`, `actor_id`, `action`, `from_state`, `to_state`, `details`, `created_at`).

