# Sahayak

**Healthcare, as simple as a conversation.**

Sahayak is a **two-sided, voice-first, agentic healthcare and pharmacy prototype** built to help elderly Indians (60+) order monthly medicines from trusted independent local chemists in a **single conversation**, without navigating complex multi-screen e-pharmacy apps.

> **Prototype & Demo Notice:** This repository is an **early functional prototype** built to demonstrate the core architecture and user flow. Accounts, pharmacies, catalog prices, prescriptions, and deliveries use **synthetic demo data**, and rough edges are expected. A dedicated **React Native** mobile application is currently in progress so elders can place refills from the nearest pharmacy in one voice call without screen navigation.

---

## Why Sahayak

| Side | The Problem | How Sahayak Helps |
|---|---|---|
| **Elderly Patients & Caregivers** | ~3 in 10 seniors live with ≥1 chronic condition (LASI / UNFPA 2023). E-pharmacies rely on English-first menus, multi-step checkouts, OTP/payment anxiety, and warehouse delays. | Hands-free voice ordering in **English, Hindi, Marathi** (and 11 Indic languages with live Sarvam AI), a live home medicine box, nearby price comparison, and **Cash/UPI on delivery**. |
| **Independent Pharmacies** | **88.7%** of Indian retail pharmacies are independent (Nexdigm), operating on thin **2–3%** margins with manual phone/WhatsApp refill handling and weak expiry visibility. | Converts voice refills into a **structured order queue** with prescription review, **FEFO** (First-Expired, First-Out) batch tracking, and low-stock supplier procurement drafts. |

*Sahayak acts as a **facilitator, not a seller** — licensed pharmacists verify prescriptions and dispense every order.*

---

## Quick Start (Docker — Zero API Keys Required)

The application boots cleanly **without any `.env` file or secret keys** using local SQLite, Browser Web Speech API, and the built-in ordering state machine.

```bash
git clone <your-repo-url>
cd Sahayak
docker compose up --build
```

Open **[http://localhost:3000](http://localhost:3000)** in your browser (Chrome/Edge recommended for Web Speech).

### Judge / Evaluator Walkthrough
1. **Read the Judge Guide popup** that appears on first load (or close it anytime).
2. **Do not register a new account** — click **Sign in** (Customer Workspace).
3. Select **Sushila Kulkarni** (seeded elder patient profile) and click **Continue**.
4. Tap the **Voice / Mic** button (or type in the chat bar) and try:
   - *"I need Telma 40"*
   - *"How many tablets are left in my home medicine box?"*
   - *"I have taken medicine today"*
   - *"Compare pharmacy prices for my regular medicines"*
5. When a draft order is prepared, review it in the **Review your order** panel and tap **Confirm order** (voice prepares the draft; an explicit UI tap locks the order).
6. *(Optional)* Log out and sign into the **Pharmacy Workspace** to review the incoming order, inspect prescriptions, propose generic substitutes, and manage FEFO inventory.

---

## Architecture & Safety Guardrails

```
┌─────────────────────────┐      ┌──────────────────────────────┐      ┌──────────────────────────┐
│  1. Voice / Text Input  │ ───▶ │  2. Agentic Backend (FastAPI)│ ───▶ │  3. Bound UI Confirmation │
│  Sarvam STT / Web Speech│      │  OpenRouter ReAct / FSM Tools│      │  Review Order + Idempotency│
└─────────────────────────┘      └──────────────────────────────┘      └──────────────────────────┘
                                                                                    │
┌─────────────────────────┐      ┌──────────────────────────────┐                   ▼
│  5. Local Fulfilment    │ ◀─── │  4. Licensed Pharmacist Desk │ ◀─────────────────┘
│  Cash/UPI + Live Track  │      │  Rx Review + FEFO + Sched. X │
└─────────────────────────┘      └──────────────────────────────┘
```

### Core Safety Rules
- **Strict Role Isolation:** Separate Customer and Pharmacy authenticated workspaces (`HTTP-only` demo session cookie + route-level ownership checks in `guard`).
- **Bound Confirmation:** Read-only lookups (catalog search, price comparison, medicine box check) run automatically; state-changing actions (placing an order, approving a substitute) require explicit UI confirmation with idempotency keys.
- **Schedule X Hard-Block:** Restricted/Schedule X drugs are blocked from voice ordering; Schedule H/H1 items require pharmacist prescription review.
- **Zero Clinical Overreach:** Sahayak never diagnoses, prescribes, or alters dosages.

---

## Live AI vs. Zero-Key Simulation Mode

| Layer | With `.env` Keys (Live Mode) | Without `.env` Keys (Zero-Key Fallback) |
|---|---|---|
| **Speech-to-Text / TTS** | **Sarvam AI** (`saaras:v4` STT + `bulbul:v4-flash` TTS across 11 Indian languages) | **Browser Web Speech API** (`SpeechRecognition` & `SpeechSynthesis`) + text input |
| **Reasoning / Tools** | **OpenRouter** LLM multi-step ReAct loop | **Built-in Deterministic State Machine** (usual meds → quote → confirm → queue) |
| **Database** | **PostgreSQL (Supabase)** via `DATABASE_URL` | **Local SQLite** (`server/data/sahayak.db`) auto-created & seeded on startup |

Check active runtime modes anytime at **`GET /api/health`**.

---

## Tech Stack

- **Frontend:** React 19, Vite 6, Tailwind CSS 4, Lucide Icons, WebSockets + BroadcastChannel realtime sync
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Pydantic, Uvicorn
- **Database:** PostgreSQL (Supabase Pooler) with automatic SQLite fallback
- **Voice & AI:** Sarvam AI (`saaras:v4`, `bulbul:v4-flash`), OpenRouter, Browser Web Speech API fallback
- **Containerization:** Multi-stage `Dockerfile` (`node:20-alpine` → `python:3.12-slim`) + `docker-compose.yml`

---

## Project Structure

```text
Sahayak/
├── Dockerfile                # Multi-stage build: Vite frontend + FastAPI server
├── docker-compose.yml        # One-command startup on port 3000 (zero keys required)
├── .env.example              # Placeholder environment variables
├── frontend/                 # React + Vite + Tailwind web client
│   ├── src/
│   │   ├── customer/         # ChatGPT-style elder voice & chat workspace
│   │   ├── pharmacy/         # Pharmacist workstation, Rx review, FEFO inventory
│   │   ├── components/       # Shared UI, VoiceOrb, Markdown, JudgeGuideModal
│   │   ├── capture.js        # Audio turn capture (MediaRecorder + VAD)
│   │   └── session.js        # Demo session & safe UUID helper
│   └── tests/                # Frontend unit tests (node --test)
└── server/                   # FastAPI modular monolith
    ├── app/
    │   ├── config/           # Settings & dual-DB (PostgreSQL / SQLite) engine
    │   ├── modules/          # voice, orders, catalog, ops, users, workspace, realtime
    │   ├── seed/             # Idempotent synthetic demo data seeder
    │   └── main.py           # App entrypoint serving API + built static SPA
    ├── tests/                # Backend pytest suite
    └── requirements.txt
```

---

## Local Development & Tests (Without Docker)

1. **Build the frontend:**
   ```bash
   cd frontend
   npm ci
   npm run build
   node --test tests/frontend.test.mjs
   ```
   *(For hot-reload dev on port `5173`, run `npm run dev`.)*

2. **Start the backend:**
   ```bash
   cd ../server
   python -m venv .venv
   # Activate .venv, then:
   pip install -r requirements.txt
   uvicorn app.main:app --host 0.0.0.0 --port 3000 --reload
   ```
   API docs are available at **`http://localhost:3000/docs`**.

3. **Run backend tests:**
   ```bash
   cd server
   pytest -v
   ```

4. *(Optional)* Copy `.env.example` to `server/.env` and add `SARVAM_API_KEY`, `OPENROUTER_API_KEY`, and a Supabase IPv4 Session Pooler `DATABASE_URL` to enable live cloud AI and PostgreSQL.

---

## Known Prototype Limitations & Roadmap

- **Current Web Prototype Limits:** Browser microphone capture over plain `http://` LAN IPs is restricted by mobile browsers (requires `https://`, `localhost`, or Chrome's insecure-origin flag); demo login is passwordless for evaluator convenience; turn-based audio rather than full-duplex telephony.
- **Next Milestone (In Progress):** Native **React Native** mobile application for elders with one-tap / single-call voice ordering, native microphone & background reminder support, and production authentication.
