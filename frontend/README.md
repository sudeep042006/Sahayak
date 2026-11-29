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

The customer opens the demo welcome page, selects a profile and language, and grants microphone access once. Use a browser with Web Speech recognition and synthesis. Keep the page open and active. Recognition pauses during spoken replies and resumes automatically. English, Hindi, Marathi, and Tamil can be selected or requested by name during a conversation. Browser voice availability varies by device.

Try saying “How many tablets do I have?”, “I need Telma 40”, “Move forward”, “Send it”, “Use my saved address”, then “Yes” after the assistant reads the order and total. You can say “Repeat”, “New conversation”, or “End call”. Voice sessions and turn context live in FastAPI. The sidebar stores recent session titles and IDs on the current device.

For GPS tracking, dispatch an order from the pharmacy desk and make a captain link. Open the link on the captain’s device, start sharing, and keep that page active. The customer can ask “Where is the captain?” to open a map with the latest shared position. Tracking needs HTTPS or localhost. Coordinates older than three minutes are hidden, links expire after four hours, and the endpoint stops accepting and serving positions when an order is no longer out for delivery. The map sends displayed coordinates to OpenStreetMap.

The welcome screen uses demo accounts. Restrict this prototype to a trusted environment. The existing demo pharmacy and profile endpoints need real authentication and authorization before they can handle production data.

Run `npm run build` to produce `dist/`, then restart FastAPI. If `frontend/dist/` is present, FastAPI serves it at `/` alongside the API. Vite preview also uses the local development proxy.

## Demo workspaces

Login selects a profile and sign-up creates a customer or pharmacy record. Use fictional information. Care reminders run while the care page is open. Pharmacy collection records do not charge a card or initiate transfers.

Fresh databases seed 500 catalog entries across three Nagpur demo pharmacies. The additional 485 product names come from the US FDA openFDA NDC directory. These products use a demo pharmacist-review policy. Stock, distances and INR prices are synthetic. Existing accounts and orders are preserved on upgrades. Source: https://open.fda.gov/apis/drug/ndc/

Seven additional voice locales use server-side Sarvam translation: Bengali, Gujarati, Kannada, Malayalam, Punjabi, Telugu and Odia. Configure SARVAM_API_KEY to use these languages. Browser speech recognition and synthesis support depends on the device.
