# Sahayak frontend

React, Vite, Tailwind CSS and Lucide. The landing page links to the customer voice assistant and the pharmacy desk.

## Local development

Start FastAPI from the repository's `server/` directory after installing `requirements.txt`.

```sh
python -m uvicorn app.main:app --port 3000
```

From `frontend/`:

```sh
npm install
npm run dev
```

Open the Vite URL printed in the terminal. Vite proxies the API and existing customer image to FastAPI on port 3000. Set `FASTAPI_URL` in `frontend/.env.local` if the server is elsewhere.

The microphone uses browser speech recognition and fills the composer for review before sending. Typed input is available in every browser. Responses use server audio when supplied or browser speech synthesis when available. Orders require an on-screen confirmation.

Run `npm run build` to produce `dist/`. Serve that directory with a same-origin reverse proxy to FastAPI for `/api` and `/static/images`. Vite preview uses the local development proxy. The included server uses seeded profiles, so the frontend profile selectors are intended for local development and demonstrations.
