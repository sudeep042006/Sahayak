# Sahayak

A voice-first healthcare and pharmacy prototype with separate customer and pharmacist workspaces. Accounts, product availability and prices are demonstration data.

## Run locally

Use Node 22 or later and Python 3.11 or later.

```sh
cd frontend
npm ci
npm run build
cd ../server
python -m venv .venv
# Activate .venv using your shell, then:
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --port 3000
```

Open http://localhost:3000. Interactive API documentation is at /docs. The Vite development server also supports hot reload via `npm run dev` in frontend/.

Put SARVAM_API_KEY and OPENROUTER_API_KEY in server/.env for live speech and reasoning. The provider keys stay on the backend. The app can also use browser recognition and the built-in ordering state machine. Browser capture needs localhost or HTTPS and microphone permission. Sarvam audio uses short utterances with automatic silence detection, then plays the response before listening again.

## Try the two roles

Choose **Start with Sahayak** and select a synthetic patient. Ask “How many medicines do I have?” or “What is the price of Telma 40?” Conversations, transcripts and archive state are stored by the backend. In My care, upload a synthetic prescription and explicitly share it with a pharmacy.

Sign out before choosing **For pharmacies**. Sign in to the pharmacy that received the prescription. Its desk shows that store's orders, stock and payment records. In Prescriptions, read a shared document, optionally request transcription, and record a pharmacist review. The pharmacy assistant can show pending orders, recorded collections, low stock and proposed replenishments. Confirm a supplier and quantity before creating a purchase request.

## Architecture and limits

React, Vite and Tailwind serve both workspaces. FastAPI organizes API modules, schemas and controllers around SQLAlchemy. The demo opens an eight-hour, HTTP-only cookie session and checks resource ownership on application routes. Account selection intentionally simulates login without a password. Use synthetic data only. New tables are created when the server starts.

The initial voice flow, customer order approval, pharmacy review, stock dispatch, delivery-position sharing, procurement receiving and collection recording have API integration coverage. Provider-backed transcription needs a supported image model. A pharmacist must review any extracted text. The demo has turn-based audio, browser-dependent voice support, and page-open reminders. Background push, full-duplex streaming, automatic spoken barge-in, batch-level reservations, production identity, regulatory review and production database migrations are outside this iteration.
