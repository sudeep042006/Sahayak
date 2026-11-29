"""Dual-mode Agentic Voice Brain (OpenRouter Tool Calling + Sarvam AI saaras:v4 & bulbul:v4-flash)."""

import asyncio
import json
import os
import re
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.modules.catalog import controller as catalog_controller
from app.modules.catalog.model import MedicineCatalog
from app.modules.catalog.schema import PharmacyComparisonOut
from app.modules.orders import controller as orders_controller
from app.modules.orders.model import Order, OrderStatus
from app.modules.orders.schema import OrderOut
from app.modules.users import controller as users_controller
from app.modules.voice.model import VoiceCallSession, VoiceTurnLog
from app.modules.voice.schema import BlockedMedicineNotice, VoiceTurnOut
from app.modules.voice.tracking import current_position
from app.modules.realtime import hub
from app.modules.workspace.model import PendingBoxChange, SearchContext
from app.modules.workspace.schema import MedicineChange
from app.modules.workspace.controller import change_medicine, log_medicine_intake

SARVAM_LANGUAGES: dict[str, dict[str, str]] = {
    "en-IN": {"name": "English", "speaker": "simran_en_conversation"},
    "hi-IN": {"name": "Hindi", "speaker": "kavya_hi_conversational"},
    "mr-IN": {"name": "Marathi", "speaker": "ishita_mr_conversational"},
    "bn-IN": {"name": "Bengali", "speaker": "roopa_bn_conversational"},
    "ta-IN": {"name": "Tamil", "speaker": "vijay_ta_narration"},
    "te-IN": {"name": "Telugu", "speaker": "kavitha_te_conversation"},
    "kn-IN": {"name": "Kannada", "speaker": "chaitra_kn_conversation"},
    "ml-IN": {"name": "Malayalam", "speaker": "simran_en_conversation"},
    "gu-IN": {"name": "Gujarati", "speaker": "pooja_gu_conversational"},
    "pa-IN": {"name": "Punjabi", "speaker": "anand_pa_conversation"},
    "od-IN": {"name": "Odia", "speaker": "simran_en_conversation"},
}
TRANSLATED_LOCALES = {"bn-IN", "gu-IN", "kn-IN", "ml-IN", "pa-IN", "te-IN", "od-IN"}
NON_ENGLISH_LOCALES = set(SARVAM_LANGUAGES.keys()) - {"en-IN"}
_ORIG_ASYNC_CLIENT = httpx.AsyncClient
_LOOP_HTTP_CLIENTS: dict[int, httpx.AsyncClient] = {}


@asynccontextmanager
async def _http_client(timeout: float = 20.0):
    """Reuse per-loop keep-alive HTTP connections in production while honoring test mocks."""
    if httpx.AsyncClient is not _ORIG_ASYNC_CLIENT:
        async with httpx.AsyncClient(timeout=timeout) as mocked_client:
            yield mocked_client
        return
    loop_key = id(asyncio.get_running_loop())
    client = _LOOP_HTTP_CLIENTS.get(loop_key)
    if client is None or client.is_closed:
        client = _ORIG_ASYNC_CLIENT(
            timeout=timeout,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
        _LOOP_HTTP_CLIENTS[loop_key] = client
    yield client


async def translate_turn(text: str, source: str, target: str, key: str) -> str:
    """Translate text between any supported Indian languages via Sarvam sarvam-translate:v1."""
    if not key or source == target or not text.strip():
        return text
    try:
        async with _http_client(15.0) as client:
            response = await client.post(
                f"{settings.SARVAM_BASE_URL.rstrip('/')}/translate",
                headers={"api-subscription-key": key},
                json={
                    "input": text[:2000],
                    "source_language_code": source,
                    "target_language_code": target,
                    "model": "sarvam-translate:v1",
                },
            )
        if response.is_success:
            return str(response.json().get("translated_text") or text)
    except Exception:
        pass
    return text


async def _sarvam_text_lid(text: str, key: str) -> str | None:
    """Detect language code for text via Sarvam /text-lid when key is configured."""
    if not key or not text.strip():
        return None
    try:
        async with _http_client(6.0) as client:
            resp = await client.post(
                f"{settings.SARVAM_BASE_URL.rstrip('/')}/text-lid",
                headers={"api-subscription-key": key},
                json={"input": text[:1000]},
            )
            if resp.is_success:
                detected = resp.json().get("language_code")
                if detected:
                    return normalize_language(str(detected))
    except Exception:
        pass
    return None


def _heuristic_script_language(text: str) -> str | None:
    """Fast local Unicode-block & Indic keyword fallback when cloud LID is unavailable."""
    if re.search(r"[\u0980-\u09FF]", text):
        return "bn-IN"
    if re.search(r"[\u0A00-\u0A7F]", text):
        return "pa-IN"
    if re.search(r"[\u0A80-\u0AFF]", text):
        return "gu-IN"
    if re.search(r"[\u0B00-\u0B7F]", text):
        return "od-IN"
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta-IN"
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te-IN"
    if re.search(r"[\u0C80-\u0CFF]", text):
        return "kn-IN"
    if re.search(r"[\u0D00-\u0D7F]", text):
        return "ml-IN"
    if re.search(r"[\u0900-\u097F]", text):
        marathi_markers = ("आहे", "मला", "तुम्ही", "औषध", "गोळ्या", "पाठवा", "मागील", "नाही", "शिल्लक", "घेतल")
        if any(tok in text for tok in marathi_markers):
            return "mr-IN"
        return "hi-IN"
    return None


def _explicit_language_request(text: str) -> str | None:
    """Detect when a user asks to speak or switch to one of the 11 supported languages."""
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    patterns = [
        ("en-IN", r"\b(speak|talk|switch|reply|answer|continue)\s+(in|to)\s+english\b|\benglish\s+(please|mein)\b|अंग्रेजी\s+में|इंग्रजीत\s+बोला"),
        ("hi-IN", r"\b(speak|talk|switch|reply|continue)\s+(in|to)\s+hindi\b|\bhindi\s+(mein|me|please)\b|हिंदी\s+में|हिन्दी\s+में"),
        ("mr-IN", r"\b(speak|talk|switch|reply|continue)\s+(in|to)\s+marathi\b|\bmarathi\s+(madhe|me|please)\b|मराठीत\s+बोला|मराठी\s+में"),
        ("bn-IN", r"\b(speak|talk|switch|reply|continue)\s+(in|to)\s+bengali\b|\bbengali\s+please\b|বাংলায়\s+বলুন"),
        ("ta-IN", r"\b(speak|talk|switch|reply|continue)\s+(in|to)\s+tamil\b|\btamil\s+please\b|தமிழில்\s+பேசு"),
        ("te-IN", r"\b(speak|talk|switch|reply|continue)\s+(in|to)\s+telugu\b|\btelugu\s+please\b|తెలుగులో"),
        ("kn-IN", r"\b(speak|talk|switch|reply|continue)\s+(in|to)\s+kannada\b|\bkannada\s+please\b|ಕನ್ನಡದಲ್ಲಿ"),
        ("ml-IN", r"\b(speak|talk|switch|reply|continue)\s+(in|to)\s+malayalam\b|\bmalayalam\s+please\b|മലയാളത്തിൽ"),
        ("gu-IN", r"\b(speak|talk|switch|reply|continue)\s+(in|to)\s+gujarati\b|\bgujarati\s+please\b|ગુજરાતીમાં"),
        ("pa-IN", r"\b(speak|talk|switch|reply|continue)\s+(in|to)\s+punjabi\b|\bpunjabi\s+please\b|ਪੰਜਾਬੀ\s+ਵਿੱਚ"),
        ("od-IN", r"\b(speak|talk|switch|reply|continue)\s+(in|to)\s+(odia|oriya)\b|\b(odia|oriya)\s+please\b|ଓଡ଼ିଆରେ"),
    ]
    for locale, pat in patterns:
        if re.search(pat, norm):
            return locale
    return None


def _looks_mostly_english(text: str) -> bool:
    """Return True when text is predominantly Latin/English characters."""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return True
    ascii_letters = sum(1 for ch in letters if ord(ch) < 128)
    return (ascii_letters / len(letters)) > 0.75


def _has_transliterated_indic(text: str) -> str | None:
    """Detect common romanized Hindi / Marathi tokens even when typed in Latin script."""
    norm = f" {text.lower()} "
    if re.search(r"\b(pathva|aushadhi|aushadh|mala|aahe|majhi|nehamichi|ghetli|kiti|kity)\b", norm):
        return "mr-IN"
    if re.search(r"\b(mujhe|chahiye|dawai|goli|goliya|bachi|kitni|maine|aaj\s+(?:maine|dawai)|bhejo|kitna|kahan|kaise)\b", norm):
        return "hi-IN"
    return None


_COMMON_ENGLISH_WORDS = {
    "i", "me", "my", "we", "you", "your", "hello", "hi", "hey", "please",
    "add", "need", "want", "took", "taken", "have", "medicine", "medicines",
    "tablet", "tablets", "pill", "pills", "today", "order", "cart", "box",
    "how", "many", "left", "what", "when", "where", "yes", "no", "ok", "okay",
    "track", "status", "check", "move", "forward", "lock", "ship", "address",
    "confirm", "paracetamol", "daily", "dose", "doses", "can", "help", "me",
    "keep", "for", "the", "a", "an", "to", "is", "are", "was", "this", "that",
}


async def _detect_text_language(text: str, api_key: str) -> str | None:
    """Identify the spoken/typed language across all 11 Sarvam languages."""
    explicit = _explicit_language_request(text)
    if explicit:
        return explicit

    script_lang = _heuristic_script_language(text)
    if script_lang is not None:
        if script_lang == "hi-IN" and api_key:
            cloud_lang = await _sarvam_text_lid(text, api_key)
            if cloud_lang in SARVAM_LANGUAGES:
                return cloud_lang
        return script_lang

    translit = _has_transliterated_indic(text)
    if translit:
        return translit

    alpha_words = [w.lower() for w in re.findall(r"[A-Za-z]+", text)]
    english_hits = sum(1 for w in alpha_words if w in _COMMON_ENGLISH_WORDS)
    if len(alpha_words) >= 2 and english_hits >= 2:
        return "en-IN"
    if api_key and len(alpha_words) >= 3:
        cloud_lang = await _sarvam_text_lid(text, api_key)
        if cloud_lang in SARVAM_LANGUAGES:
            return cloud_lang
    if len(alpha_words) >= 4:
        return "en-IN"
    return None


def _resolve_call_language(
    *,
    requested_language: str | None,
    session: VoiceCallSession | None,
    stt_detected_lang: str | None,
    text_detected_lang: str | None,
    transcript: str,
) -> str:
    """Start in English (or session language) and dynamically shift across all 11 languages."""
    raw = (requested_language or "").strip()
    is_auto_or_english = raw.lower() in {"", "auto", "unknown", "en-in"}
    current = (
        normalize_language(session.active_language)
        if session and session.active_language
        else normalize_language(requested_language)
    )
    if not is_auto_or_english and (session is None or normalize_language(raw) != current):
        current = normalize_language(raw)

    explicit = _explicit_language_request(transcript)
    if explicit:
        return explicit

    candidate = text_detected_lang or stt_detected_lang
    if candidate and candidate in SARVAM_LANGUAGES:
        if candidate != "en-IN":
            return candidate
        # Shift back from a non-English session to English only on a clear multi-word English sentence
        alpha_words = re.findall(r"[A-Za-z]+", transcript)
        if current != "en-IN" and len(alpha_words) >= 4 and not _has_transliterated_indic(transcript):
            return "en-IN"

    return current


def workspace_turn(db, session, elder, text, language):
    from sqlalchemy import delete
    normalized = text.strip().lower().strip(".!?।")
    def reply(message, intent, **fields):
        return {"intent": intent, "tool_used": intent.lower(), "call_state": session.call_state,
                "ui_action": None, "hang_up": False, "order": None, "default_reply": message, **fields}
    pending = db.get(PendingBoxChange, session.session_id)
    if pending and _confirms_purchase(normalized):
        body = MedicineChange(code=pending.code, action=pending.action, quantity=pending.quantity, approved=True)
        claimed = db.execute(delete(PendingBoxChange).where(PendingBoxChange.session_id == session.session_id))
        if not claimed.rowcount:
            raise HTTPException(409, "Already processed.")
        change_medicine(db, elder.id, body)
        rows = users_controller.get_elder_usual_medicines(db, elder.id)
        updated_med = next((r for r in rows if r.medicine_code == body.code), None)
        stock_note = (
            f" {updated_med.medicine_name}: {updated_med.remaining_tablets} left."
            if updated_med
            else ""
        )
        return reply(f"Your medicine box has been updated.{stock_note}", "BOX_UPDATED", ui_action="HIGHLIGHT_PILLBOX")
    if pending:
        db.delete(pending)
        db.flush()
        if _is_negative(normalized):
            return reply("Cancelled. Your medicine box is unchanged.", "CANCELLED")
    if re.search(r"\b(my bills?|my receipts?|billing history)\b", normalized):
        from app.modules.workspace.model import Receipt
        receipts = list(db.scalars(select(Receipt).join(Order).where(Order.elder_id == elder.id)))
        return reply(f"You have {len(receipts)} recorded payments totalling {sum(r.amount for r in receipts):g} rupees.", "BILLING")
    if re.search(r"\b(my routine|my reminders|daily schedule)\b", normalized):
        from app.modules.workspace.model import Routine
        rows = list(db.scalars(select(Routine).where(Routine.elder_id == elder.id).order_by(Routine.at)))
        names = {m.medicine_code: m.medicine_name for m in elder.usual_medicines}
        return reply(", ".join(f"{names.get(r.code, r.code)} at {r.at}" for r in rows) or "You have no scheduled reminders.", "ROUTINE")
    if normalized.startswith(("remind me", "set a reminder")):
        from app.modules.workspace.model import Routine
        matches = catalog_controller.match_medicines_in_text(db, text)
        time = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\s*(am|pm)?\b", normalized)
        if len(matches) != 1 or not time:
            return reply("Say the medicine name and time, for example, remind me about Telma 40 at 8:00 PM.", "CLARIFY")
        med = matches[0]
        if not any(m.medicine_code == med.code for m in elder.usual_medicines):
            return reply("First add this medicine to your box.", "CLARIFY")
        hour = int(time[1])
        if time[3]:
            if not 1 <= hour <= 12:
                return reply("Please repeat the time.", "CLARIFY")
            hour = hour % 12 + (12 if time[3] == "pm" else 0)
        at = f"{hour:02d}:{time[2]}"
        existing = db.scalar(select(Routine).where(Routine.elder_id == elder.id, Routine.code == med.code, Routine.at == at))
        if not existing:
            db.add(Routine(elder_id=elder.id, code=med.code, at=at, quantity=1))
        return reply(f"Daily reminder set for {med.name} at {at}. Keep the care page open for reminders.", "REMINDER_SET")
    action = None
    if re.search(
        r"^(i (have )?(taken|took)|mark .+ taken)|(have taken|took)\s+(my\s+)?(medicines?|tablets?|pills?|dose|dawai|aushadhi)|maine\s+(aaj\s+)?(dawai|goli)|आज.*(दवाई|गोळी|औषध).*(ली|खा|घेतल)",
        normalized,
    ):
        action = "Taken"
    elif normalized.startswith("remove ") and "box" in normalized:
        action = "Remove"
    elif normalized.startswith("add ") and "box" in normalized:
        action = "Add"
    context = db.get(SearchContext,session.session_id)
    if context and re.fullmatch(r"(which (one )?is (the )?(cheapest|nearest)|show (the )?(cheapest|nearest)( one)?|order (one|two|three|[0-9]+) (strips?|packs?) from there)",normalized):
        med = catalog_controller.get_medicine_or_404(db,context.medicine_code)
        quantities={"one":1,"two":2,"three":3}
        if normalized.startswith("order"):
            number=normalized.split()[1]
            quantity=quantities[number] if number in quantities else int(number)
            if not 1<=quantity<=20:
                return reply("Choose a quantity between 1 and 20 packs.", "CLARIFY")
            from app.modules.orders.schema import OrderCreateDraftIn, OrderItemIn
            draft=orders_controller.create_draft_order(db,OrderCreateDraftIn(elder_id=elder.id,
                items=[OrderItemIn(medicine_identifier=med.code,quantity=quantity)]),source_channel="VOICE")
            session.order_id=draft.id
            session.selected_pharmacy_id=context.pharmacy_id
            session.call_state=STATE_4_LOCATION
            session.resolved_address=elder.address
            session.awaiting_address_confirm=True
            quotes=_compare_order_across_pharmacies(db,draft)
            return reply(_purchase_prompt(language,elder.address,draft,quotes,context.pharmacy_id),"CONFIRM_ADDRESS",
                         ui_action="SHOW_ADDRESS_CONFIRM",order=draft,comparison=quotes,location_address=elder.address)
        quotes=catalog_controller.compare_pharmacy_prices(db,[(med.code,1)])
        choice=min(quotes.quotes,key=lambda q:q.distance_km) if "nearest" in normalized else quotes.quotes[0]
        context.pharmacy_id=choice.pharmacy_id
        return reply(f"{choice.pharmacy_name}, {choice.distance_km} kilometres away. {choice.total_inr:g} rupees per pack.",
                     "PRICE_SEARCH",comparison=quotes,ui_action="SHOW_COMPARISON")
    price_query = re.search(r"\b(price|available|availability|cheapest|nearby)\b|कीमत|किंमत|விலை", normalized)
    if not action and not price_query:
        return None
    meds = catalog_controller.match_medicines_in_text(db, text)
    if action == "Taken":
        units = re.search(r"(\d+)\s*(tablets?|pills?|units?)\b", normalized)
        quantity = int(units[1]) if units else 1
        # Explicit single-medicine adjustment without daily-intake phrasing keeps PendingBoxChange approval flow
        is_general_daily = (
            len(meds) != 1
            or "today" in normalized
            or "aaj" in normalized
            or "daily" in normalized
            or "morning" in normalized
            or "evening" in normalized
        )
        if not is_general_daily and len(meds) == 1:
            med = meds[0]
            if not 1 <= quantity <= 999:
                return reply("Please say a quantity from one to 999.", "CLARIFY")
            db.add(PendingBoxChange(session_id=session.session_id, code=med.code, action=action, quantity=quantity))
            return reply(f"{action}: {med.name}, {quantity} units. Say yes to approve or no to cancel.", "REQUEST_APPROVAL")

        intake = log_medicine_intake(
            db,
            elder.id,
            medicine_codes=[m.code for m in meds] if meds else None,
            quantity=quantity,
            note=text,
        )
        if not intake["updated"]:
            if intake["depleted"]:
                dep_names = ", ".join(d["medicine_name"] for d in intake["depleted"])
                return reply(
                    f"Recorded your note. However {dep_names} already has 0 tablets remaining in your medicine box. Would you like to order a refill?",
                    "BOX_DEPLETED",
                    ui_action="HIGHLIGHT_PILLBOX",
                )
            return reply("Your medicine box currently has no active medicines recorded.", "PILLBOX_EMPTY", ui_action="HIGHLIGHT_PILLBOX")

        summary = ", ".join(
            f"{item['medicine_name']} ({item['remaining_tablets']} left)"
            for item in intake["updated"]
        )
        return reply(
            f"Recorded today's intake and reduced your available medicine count. Updated box: {summary}.",
            "BOX_UPDATED",
            ui_action="HIGHLIGHT_PILLBOX",
        )

    if len(meds) != 1:
        return reply("Please say one exact medicine name from the catalog.", "CLARIFY")
    med = meds[0]
    if price_query and not action:
        quotes = catalog_controller.compare_pharmacy_prices(db, [(med.code, 1)])
        if context:
            context.medicine_code,context.pharmacy_id=med.code,quotes.lowest_pharmacy_id
        else:
            db.add(SearchContext(session_id=session.session_id,medicine_code=med.code,pharmacy_id=quotes.lowest_pharmacy_id))
        return reply(f"{med.name} is available at {len(quotes.quotes)} nearby pharmacies. Lowest price {quotes.min_price_inr:g} rupees at {quotes.lowest_pharmacy_name}.", "PRICE_SEARCH", comparison=quotes, ui_action="SHOW_COMPARISON")
    units = re.search(r"(\d+)\s*(tablets?|pills?|units?)\b", normalized)
    quantity = int(units[1]) if units else 1
    if not 1 <= quantity <= 999:
        return reply("Please say a quantity from one to 999.", "CLARIFY")
    db.add(PendingBoxChange(session_id=session.session_id, code=med.code, action=action, quantity=quantity))
    return reply(f"{action}: {med.name}" + (f", {quantity} units" if action != "Remove" else "") +
                 ". Say yes to approve or no to cancel.", "REQUEST_APPROVAL")

SIMULATION_STATUS = "Sarvam API key not set — Browser Voice & Simulation Mode"
LIVE_STATUS = "Sarvam AI Live Mode (saaras:v4 + bulbul:v4-flash)"

STATE_IDLE = "IDLE"
STATE_1_ASK_SYMPTOM = "ASK_SYMPTOM_OR_PROCEED"
STATE_2_SEARCHING = "SEARCH_NEARBY_PHARMACIES"
STATE_3_CART_LOCK = "CART_AND_LOCK_PROMPT"
STATE_4_LOCATION = "FETCH_AND_CONFIRM_LOCATION"
STATE_5_LOCKED_HANGUP = "LOCK_ORDER_AND_HANGUP"

SPEAKER_BY_LANG = {
    "mr-IN": "ishita_mr_conversational",
    "hi-IN": "kavya_hi_conversational",
    "en-IN": "simran_en_customer",
}

AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "add_medicines_to_draft",
            "description": (
                "Add one or more specific Indian medicines requested by the patient to the draft cart "
                "(e.g. Telma 40, Dolo 650, Shelcal 500, Pan-D, Glycomet-GP 2, Augmentin 625 Duo, Alprazolam 0.5mg). "
                "Enforces drug schedule safety (blocks Schedule X, flags Schedule H)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "medicine_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Exact medicine names mentioned by user.",
                    },
                    "symptom_note": {
                        "type": "string",
                        "description": "Optional symptom mentioned by user to note for pharmacist (never give medical advice).",
                    },
                },
                "required": ["medicine_names"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "order_usual_medicines",
            "description": "Load the elder's verified regular chronic medicines (Telma 40, Glycomet-GP 2, Shelcal 500) into the draft cart.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_nearby_pharmacies",
            "description": (
                "Step 2 -> Step 3: Search all nearby Nagpur pharmacies for the current draft cart, compare real prices, "
                "find the min-max price range, and select the cheapest store. Call this when user says 'move forward' "
                "or after noting their symptom description."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "symptom_note": {
                        "type": "string",
                        "description": "Optional symptom description from the user to attach for the pharmacist.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "request_gps_location",
            "description": (
                "Step 4: Trigger browser GPS permission when the user wants to lock the order and ship to their location, "
                "if delivery location has not been fetched yet."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_fallback_address",
            "description": (
                "Step 4b: When waiting for GPS location and user says yes/fetch my address without browser GPS callback, "
                "resolve their Nagpur address and ask 'Got it, is this your location sir?'."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lock_order_and_hangup",
            "description": (
                "Step 5: Permanently lock the order in the database, assign Captain Rajesh, push to Pharmacy screen, "
                "and hang up the call. ONLY call after the location address has been fetched and confirmed by the user ('Yes')."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_home_pillbox",
            "description": "Check remaining tablet counts in the elder's Home Medicine Box (Ghar Ki Dawaiyaan).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_order_status",
            "description": "Check the latest order's status, store, total, and delivery captain.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_purchase_history",
            "description": "Check when the elder last purchased medicines and from which pharmacy.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_catalog",
            "description": (
                "Search the medicine catalog by brand or generic ingredient (e.g. paracetamol, telmisartan, vitamin) "
                "and open the interactive search panel on screen. Always call this first when a user asks about a medicine or ingredient without explicitly ordering a specific brand."
            ),
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Medicine brand, generic salt, or symptom keyword."}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_pharmacy_prices",
            "description": "Compare real prices, distance, and stock across nearby Nagpur pharmacies for specific medicine names or codes, and display quotes on screen.",
            "parameters": {
                "type": "object",
                "properties": {
                    "medicine_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Medicine names or codes to price-compare (e.g. ['MED-004', 'MED-005'] or ['Crocin Advance']).",
                    }
                },
                "required": ["medicine_names"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_customer_workspace",
            "description": (
                "Explore the user's live workspace: saved profile/address, Home Medicine Box remaining tablets, "
                "active reminders, health logs, current draft cart items/totals, and recent orders."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "manage_draft_cart",
            "description": (
                "Modify or inspect the user's DRAFT cart safely: add medicines, remove a mistakenly added item, "
                "clear the draft, change payment method (CASH_ON_DELIVERY or UPI_ON_DELIVERY), load usual medicines, or view current items."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["view", "add", "remove", "clear", "set_payment", "order_usual"],
                    },
                    "medicine_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Medicines to add when action='add'.",
                    },
                    "remove_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Medicine names or codes to remove when action='remove'.",
                    },
                    "payment_method": {
                        "type": "string",
                        "enum": ["CASH_ON_DELIVERY", "UPI_ON_DELIVERY"],
                    },
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "manage_reminders",
            "description": "List, create, or delete daily medicine reminders in the customer's workspace and open the Reminders panel.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["list", "add", "delete"]},
                    "medicine_name": {"type": "string"},
                    "time_hhmm": {"type": "string", "description": "24-hour HH:MM format, e.g. 08:00 or 20:30."},
                    "quantity": {"type": "integer", "description": "Units per reminder (default 1)."},
                    "routine_id": {"type": "integer", "description": "Reminder ID when action='delete'."},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_ui_panel",
            "description": "Open a specific screen panel on the right side of the user's app to show live workspace data.",
            "parameters": {
                "type": "object",
                "properties": {
                    "panel_type": {
                        "type": "string",
                        "enum": [
                            "MedicineSearchPanel",
                            "MedicineBoxPanel",
                            "OrderPreviewPanel",
                            "OrderTrackingPanel",
                            "ReminderPanel",
                            "PrescriptionViewer",
                            "FamilySharingPanel",
                        ],
                    },
                    "query": {"type": "string", "description": "Optional search query when opening MedicineSearchPanel."},
                },
                "required": ["panel_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_medicine_intake",
            "description": (
                "Log that the customer took their medicine(s) today and reduce available tablet stock "
                "in their Home Medicine Box. Use whenever user says they took today's medicines or a specific pill."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "medicine_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specific medicine names taken; omit or pass empty array if they meant all daily medicines.",
                    },
                    "quantity": {
                        "type": "integer",
                        "description": "Number of tablets/doses taken per medicine (default 1).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_pending_substitutions",
            "description": "Check if a pharmacist has proposed any generic substitution awaiting approval.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def normalize_language(language: str | None) -> str:
    """Normalize language string into any supported Sarvam 11-language code (defaults to en-IN)."""
    raw = (language or "").strip().lower()
    if not raw or raw in {"auto", "unknown"}:
        return "en-IN"
    if raw.startswith("or-") or "odia" in raw or "oriya" in raw or raw.startswith("od"):
        return "od-IN"
    for locale, meta in SARVAM_LANGUAGES.items():
        if raw == locale.lower() or meta["name"].lower() in raw:
            return locale
    prefix = raw.split("-")[0]
    for locale in SARVAM_LANGUAGES:
        if locale.lower().startswith(prefix + "-"):
            return locale
    return "en-IN"


def _effective_sarvam_key() -> str:
    """Resolve Sarvam API key cleanly from settings or environment."""
    return (settings.SARVAM_API_KEY or os.getenv("SARVAM_API_KEY", "")).strip()


def _effective_openrouter_key() -> str:
    """Resolve OpenRouter API key cleanly from settings or environment."""
    key = (settings.OPENROUTER_API_KEY or os.getenv("OPENROUTER_API_KEY", "")).strip()
    if key == "your_openrouter_key_optional":
        return ""
    return key


def _is_affirmative(text: str) -> bool:
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    return bool(
        re.search(
            r"\b(yes|yeah|yep|haan|ha|ho|hoy|correct|right|ok|okay|sure|confirm|fetch|turn on)\b|हो|होय|हाँ|जी|सही|ஆம்|ஆமாம்",
            norm,
        )
    )


def _confirms_purchase(text: str) -> bool:
    cleaned = re.sub(r"[.,?!।]+", "", text.lower()).strip()
    return bool(re.fullmatch(
        r"(?:yes|yes please|yes place (?:my |the )?order|place my order|confirm order|"
        r"haan|ha|ho|hoy|हाँ|हां|हो|होय|जी हाँ|ऑर्डर पक्का करो|ऑर्डर करा|ஆம்|ஆமாம்|ஆர்டர் செய்யுங்கள்)",
        cleaned,
    ))


def _is_negative(text: str) -> bool:
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    return bool(re.search(r"\b(no|nope|nahi|na|wrong|change)\b|नाही|नहीं|இல்லை", norm))


def _wants_move_forward(text: str) -> bool:
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    return bool(
        re.search(
            r"\b(move forward|forward|proceed|skip|next|compare|search|price|aage badho|chalo|pudhe|pudhe chala|yes)\b|पुढे|आगे|தொடருங்கள்",
            norm,
        )
    )


def _wants_lock_offer(text: str) -> bool:
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    return bool(
        re.search(
            r"\b(lock|ship|deliver|send it|send to my location|no,?\s*lock|yes|proceed|finalize|book)\b|लॉक|पाठवा|அனுப்புங்கள்",
            norm,
        )
    )


def _detect_intent(transcript: str) -> str:
    """Classify Marathi, Hindi, and English voice utterances deterministically."""
    text = re.sub(r"\s+", " ", transcript.lower()).strip()

    if any(
        re.search(pat, text)
        for pat in [
            r"\bkitni goli\b", r"\bgoliya\b", r"\bbachi hai\b",
            r"\bpillbox\b", r"\bremaining\b", r"\bleft\b",
            r"किती गोळ्या", r"कितनी गोलियां", r"कितनी दवा", r"किती औषध",
            r"\bhow many\b.*\b(medicines|pills|tablets|do i have)\b", r"எத்தனை.*(மருந்து|மாத்திரை)",
        ]
    ):
        return "PILLBOX_CHECK"

    if any(
        re.search(pat, text)
        for pat in [
            r"\bpichli baar\b", r"\bkab kharidi\b", r"\blast time\b",
            r"\blast order\b", r"\bhistory\b", r"पिछली बार", r"मागील वेळी",
        ]
    ):
        return "PURCHASE_HISTORY"

    if re.search(r"\b(captain|delivery driver|courier|map|track my (order|delivery))\b|कॅप्टन|कैप्टन|नकाशा|नक्शा|டெலிவரி|வரைபடம்", text):
        return "TRACK_DELIVERY"

    if any(
        re.search(pat, text)
        for pat in [
            r"\bstatus\b", r"\bkay aahe\b", r"\bkuthe aahe\b",
            r"\bkya hai\b", r"\bkahan\b", r"\btrack\b",
            r"स्थिती", r"स्टेटस", r"कुठे आहे", r"कहाँ तक",
        ]
    ):
        return "CHECK_STATUS"

    if any(
        re.search(pat, text)
        for pat in [
            r"\bconfirm\b", r"\bplace\s+(my\s+)?order\b", r"\border\s+confirm\b",
            r"कन्फर्म", r"ऑर्डर पक्का",
        ]
    ):
        return "CONFIRM_REQUIRES_SCREEN"

    if any(
        re.search(pat, text)
        for pat in [
            r"\busual\b", r"\bregular\b", r"\bregular aushadhi\b",
            r"\bregular dawai\b", r"\bnehamichi\b", r"\bnehmi\b",
            r"\broz ki\b", r"\bmonthly\b",
            r"माझी नेहमीची", r"नियमित औषधे", r"रोज की दवाई", r"मेरी दवाई",
        ]
    ):
        return "ORDER_USUAL"

    return "ORDER_MEDICINES"


async def _sarvam_stt(
    *,
    api_key: str,
    audio_bytes: bytes,
    filename: str,
    content_type: str,
    language: str,
    keyterms: list[str],
    auto_detect: bool = False,
) -> tuple[str, str]:
    """Call Sarvam AI saaras:v4 STT in codemix mode with automatic language detection."""
    url = f"{settings.SARVAM_BASE_URL.rstrip('/')}/speech-to-text"
    headers = {"api-subscription-key": api_key}
    clean_mime = (content_type or "audio/webm").split(";")[0].strip().lower()
    if clean_mime == "video/webm":
        clean_mime = "audio/webm"
    files = {"file": (filename or "voice.webm", audio_bytes, clean_mime)}
    data = {
        "model": settings.SARVAM_STT_MODEL,
        "mode": settings.SARVAM_STT_MODE,
        "language_code": "unknown" if auto_detect else language,
        "keyterms": json.dumps(keyterms[:50], ensure_ascii=False),
    }

    async with _http_client(20.0) as client:
        resp = await client.post(url, headers=headers, files=files, data=data)
        if getattr(resp, "status_code", 200) >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Sarvam STT rejected audio ({resp.status_code}): {resp.text}",
            )
        resp.raise_for_status()
        payload = resp.json()
        raw_detected = payload.get("language_code")
        resolved_lang = normalize_language(raw_detected) if raw_detected else language
        return str(payload.get("transcript", "")).strip(), resolved_lang


async def _sarvam_tts(*, api_key: str, text: str, language: str) -> str | None:
    """Call Sarvam AI TTS (bulbul:v4-flash primary, bulbul:v3 fallback across all 11 languages)."""
    url = f"{settings.SARVAM_BASE_URL.rstrip('/')}/text-to-speech"
    headers = {
        "api-subscription-key": api_key,
        "Content-Type": "application/json",
    }
    lang_info = SARVAM_LANGUAGES.get(language, SARVAM_LANGUAGES["en-IN"])
    candidates = [
        (settings.SARVAM_TTS_MODEL, lang_info.get("speaker") or "simran_en_conversation"),
        ("bulbul:v3", "simran"),
    ]
    async with _http_client(20.0) as client:
        last_exc: Exception | None = None
        for model_name, speaker_name in candidates:
            payload = {
                "text": text[:2500],
                "language_code": language,
                "model": model_name,
                "speaker": speaker_name,
                "pace": settings.SARVAM_TTS_PACE,
                "output_audio_codec": "mp3",
                "enable_preprocessing": True,
            }
            try:
                resp = await client.post(url, headers=headers, json=payload)
                if getattr(resp, "status_code", 200) < 400:
                    resp.raise_for_status()
                    body = resp.json()
                    audios = body.get("audios") or []
                    if audios:
                        return str(audios[0])
            except Exception as exc:
                last_exc = exc
        if last_exc:
            raise last_exc
    return None


async def reverse_geocode_location(
    *,
    latitude: float | None,
    longitude: float | None,
    fallback_address: str,
) -> str:
    """Reverse-geocode coordinates via OpenStreetMap Nominatim with clean fallback."""
    if latitude is None or longitude is None:
        return fallback_address
    url = "https://nominatim.openstreetmap.org/reverse"
    params = {"format": "jsonv2", "lat": f"{latitude:.6f}", "lon": f"{longitude:.6f}"}
    headers = {"User-Agent": "SahayakElderlyCarePrototype/1.0"}
    try:
        async with httpx.AsyncClient(timeout=4.5) as client:
            resp = await client.get(url, params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            display = str(data.get("display_name") or "").strip()
            if display:
                parts = [p.strip() for p in display.split(",") if p.strip()]
                return ", ".join(parts[:4])
    except Exception:
        pass
    return fallback_address


def _get_or_create_call_session(
    db: Session, *, session_id: str, elder_id: int
) -> VoiceCallSession:
    """Fetch existing 5-state call session or initialize a fresh one."""
    session = db.scalar(
        select(VoiceCallSession).where(VoiceCallSession.session_id == session_id)
    )
    if session is None:
        session = VoiceCallSession(
            session_id=session_id,
            elder_id=elder_id,
            call_state=STATE_IDLE,
            conversation_json="[]",
        )
        db.add(session)
        db.flush()
    elif session.elder_id != elder_id:
        raise HTTPException(404, "Voice session not found.")
    return session


def _load_history(session: VoiceCallSession) -> list[dict[str, str]]:
    try:
        data = json.loads(session.conversation_json or "[]")
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _append_history(session: VoiceCallSession, role: str, content: str) -> None:
    history = _load_history(session)
    history.append({"role": role, "content": content[:500]})
    session.conversation_json = json.dumps(history[-12:], ensure_ascii=False)


def _compare_order_across_pharmacies(db: Session, order: Order) -> PharmacyComparisonOut:
    """Compare an existing draft order's items across all seeded pharmacies."""
    pairs = [(item.medicine_code, item.quantity) for item in order.items]
    return catalog_controller.compare_pharmacy_prices(db, pairs)


def _add_matched_medicines_to_draft(
    db: Session,
    *,
    elder_id: int,
    matched_meds: list[MedicineCatalog],
    language: str,
    transcript: str,
    replace_items: bool = False,
    usual_quantities: dict[str, int] | None = None,
) -> tuple[Order | None, list[str], list[BlockedMedicineNotice]]:
    """Filter Schedule X items, audit blocks, and upsert allowed medicines into DRAFT."""
    allowed_meds: list[tuple[MedicineCatalog, int, bool]] = []
    matched_names: list[str] = []
    blocked_notices: list[BlockedMedicineNotice] = []
    qty_map = usual_quantities or {}

    for med in matched_meds:
        eval_out = catalog_controller.evaluate_medicine_policy(med, language=language)
        if eval_out.blocked:
            blocked_notices.append(
                BlockedMedicineNotice(
                    medicine_code=med.code,
                    medicine_name=med.name,
                    schedule=med.schedule,
                    reason=eval_out.reason,
                )
            )
            orders_controller.record_audit_log(
                db,
                order_id=None,
                actor_type="VOICE_ADAPTER",
                actor_id=str(elder_id),
                action="SCHEDULE_X_BLOCKED",
                details={
                    "medicine_code": med.code,
                    "medicine_name": med.name,
                    "schedule": med.schedule,
                    "transcript": transcript,
                },
            )
        else:
            qty = qty_map.get(med.code, 1)
            is_usual = med.code in qty_map
            allowed_meds.append((med, qty, is_usual))
            matched_names.append(med.name)

    if not allowed_meds:
        db.commit()
        return None, matched_names, blocked_notices

    order_obj = orders_controller.upsert_voice_draft_order(
        db,
        elder_id=elder_id,
        medicines_with_qty=allowed_meds,
        language=language,
        replace_items=replace_items,
        notes=f"Voice request: {transcript}",
    )
    return order_obj, matched_names, blocked_notices


def _pick_lang_text(language: str, *, mr: str, hi: str, en: str) -> str:
    """Return natural single-language text strictly matching the selected language."""
    if language == "mr-IN":
        return mr
    if language == "hi-IN":
        return hi
    return en


def _purchase_prompt(language, address, order, comparison, pharmacy_id=None):
    quote = next((q for q in comparison.quotes if q.pharmacy_id == (pharmacy_id or comparison.lowest_pharmacy_id)), None) if comparison else None
    amount = int(quote.total_inr if quote else order.total_amount_inr)
    items = ", ".join(f"{i.medicine_name} × {i.quantity}" for i in order.items)
    if language == "ta-IN":
        return f"{items}, ரூபாய் {amount}. முகவரி {address}. ஆர்டர் செய்ய ஆம் என்று சொல்லுங்கள்."
    return _pick_lang_text(language,
        mr=f"{items}, {amount} रुपये. पत्ता {address}. ऑर्डर करण्यासाठी हो म्हणा.",
        hi=f"{items}, {amount} रुपये। पता {address}। ऑर्डर देने के लिए हाँ कहें।",
        en=f"{items}. Total {amount} rupees. Delivery to {address}. Say yes to place this order.",
    )


def _execute_agent_tool(
    db: Session,
    *,
    tool_name: str,
    tool_args: dict[str, Any],
    session: VoiceCallSession,
    elder_id: int,
    elder_address: str,
    pharmacy_name: str,
    transcript: str,
    language: str,
) -> dict[str, Any]:
    """Execute a real backend tool with strict safety & state-machine enforcement."""
    order_obj: Order | None = (
        orders_controller.get_order_or_404(db, session.order_id)
        if session.order_id
        else orders_controller.get_active_draft_order(db, elder_id)
    )

    if tool_name == "add_medicines_to_draft":
        names = [str(n) for n in (tool_args.get("medicine_names") or [])]
        matched: list[MedicineCatalog] = []
        seen_codes: set[str] = set()
        for raw_name in names:
            for med in catalog_controller.match_medicines_in_text(db, raw_name):
                if med.code not in seen_codes:
                    seen_codes.add(med.code)
                    matched.append(med)
        if not matched:
            matched = catalog_controller.match_medicines_in_text(db, transcript)
        if not matched:
            return {
                "intent": "UNRECOGNIZED",
                "tool_used": tool_name,
                "call_state": session.call_state,
                "ui_action": None,
                "hang_up": False,
                "order": order_obj,
                "comparison": None,
                "matched_medicines": [],
                "blocked_items": [],
                "location_address": session.resolved_address,
                "delivery_captain": None,
                "default_reply": _pick_lang_text(
                    language,
                    mr="हे औषध आपल्या नागपूरच्या यादीत सापडले नाही. कृपया Telma 40, Dolo 650 किंवा Shelcal 500 असे औषधाचे नाव पुन्हा सांगा.",
                    hi="यह दवाई हमारी नागपुर की लिस्ट में नहीं मिली। कृपया Telma 40, Dolo 650 या Shelcal 500 जैसे दवाई का नाम फिर से बताइए।",
                    en="I couldn't find that medicine in our Nagpur catalog. Could you please say the medicine name again, like Telma 40, Dolo 650, or Shelcal 500?",
                ),
            }

        draft_order, matched_names, blocked_notices = _add_matched_medicines_to_draft(
            db,
            elder_id=elder_id,
            matched_meds=matched,
            language=language,
            transcript=transcript,
            replace_items=False,
        )
        if blocked_notices and draft_order is None:
            return {
                "intent": "BLOCKED_SCHEDULE_X",
                "tool_used": tool_name,
                "call_state": session.call_state,
                "ui_action": "BLOCKED_SCHEDULE_X",
                "hang_up": False,
                "order": order_obj,
                "comparison": None,
                "matched_medicines": [],
                "blocked_items": blocked_notices,
                "location_address": session.resolved_address,
                "delivery_captain": None,
                "default_reply": _build_blocked_only_readback(language, blocked_notices),
            }

        order_obj = draft_order
        if order_obj:
            session.order_id = order_obj.id
        symptom_note = tool_args.get("symptom_note")
        if symptom_note and order_obj:
            session.symptom_note = str(symptom_note)
            order_obj.symptom_note = str(symptom_note)

        # If we were already comparing stores (Step 3), re-compare immediately
        if session.call_state == STATE_3_CART_LOCK and order_obj is not None:
            comparison = _compare_order_across_pharmacies(db, order_obj)
            session.selected_pharmacy_id = comparison.lowest_pharmacy_id
            db.commit()
            min_p = int(comparison.min_price_inr)
            max_p = int(comparison.max_price_inr)
            best_store = comparison.lowest_pharmacy_name
            added_str = ", ".join(matched_names)
            return {
                "intent": "COMPARE_PHARMACIES",
                "tool_used": "add_medicines_to_draft + search_nearby_pharmacies",
                "call_state": STATE_3_CART_LOCK,
                "ui_action": "SHOW_COMPARISON",
                "hang_up": False,
                "order": order_obj,
                "comparison": comparison,
                "matched_medicines": matched_names,
                "blocked_items": blocked_notices,
                "location_address": session.resolved_address,
                "delivery_captain": None,
                "default_reply": _pick_lang_text(
                    language,
                    mr=f"{added_str} जोडले आहे. आता दर {min_p} ते {max_p} रुपयांपर्यंत आहेत आणि सर्वात स्वस्त {best_store} येथे {min_p} रुपयांना मिळतेय. हे लॉक करू का की अजून काही जोडायचे?",
                    hi=f"{added_str} जोड़ दिया है। अब दाम {min_p} से {max_p} रुपये के बीच हैं, और सबसे सस्ता {best_store} पर {min_p} रुपये में मिल रहा है। क्या इसे लॉक कर दूँ या कुछ और जोड़ना है?",
                    en=f"Added {added_str}. Updated prices range from ₹{min_p} to ₹{max_p}, and the cheapest store is {best_store} at ₹{min_p}. Would you like to lock this or add something else?",
                ),
            }

        session.call_state = STATE_1_ASK_SYMPTOM
        session.location_confirmed = False
        session.awaiting_address_confirm = False
        db.commit()
        meds_str = ", ".join(matched_names)
        blocked_str = ", ".join(b.medicine_name for b in blocked_notices)
        return {
            "intent": "ORDER_MEDICINES",
            "tool_used": tool_name,
            "call_state": STATE_1_ASK_SYMPTOM,
            "ui_action": "SHOW_DRAFT",
            "hang_up": False,
            "order": order_obj,
            "comparison": None,
            "matched_medicines": matched_names,
            "blocked_items": blocked_notices,
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "default_reply": _pick_lang_text(
                language,
                mr=(
                    (f"{blocked_str} हे Schedule X औषध बंद केले आहे. " if blocked_notices else "")
                    + f"हो, मी {meds_str} ड्राफ्टमध्ये ठेवले आहे. काय त्रास होत आहे ते सांगाल, की मी थेट पुढे जाऊ?"
                ),
                hi=(
                    (f"{blocked_str} Schedule X दवाई होने के कारण रोक दी गई है। " if blocked_notices else "")
                    + f"जी, मैंने {meds_str} ड्राफ्ट में रख लिया है। अगर बताना चाहें तो क्या तकलीफ है बताइए, या मैं सीधे आगे बढ़ूँ?"
                ),
                en=(
                    (f"Note: {blocked_str} is blocked ({blocked_notices[0].schedule}). " if blocked_notices else "")
                    + f"I added {meds_str} to your draft. If you don't mind, please tell me what happened, or should I just move forward?"
                ),
            ),
        }

    if tool_name == "order_usual_medicines":
        usual_rows = users_controller.get_elder_usual_medicines(db, elder_id)
        meds_list = [catalog_controller.get_medicine_or_404(db, u.medicine_code) for u in usual_rows]
        usual_qty = {u.medicine_code: u.default_quantity for u in usual_rows}
        draft_order, matched_names, blocked_notices = _add_matched_medicines_to_draft(
            db,
            elder_id=elder_id,
            matched_meds=meds_list,
            language=language,
            transcript=transcript,
            replace_items=True,
            usual_quantities=usual_qty,
        )
        if draft_order:
            session.order_id = draft_order.id
        session.call_state = STATE_1_ASK_SYMPTOM
        session.location_confirmed = False
        session.awaiting_address_confirm = False
        db.commit()
        usual_str = ", ".join(matched_names)
        return {
            "intent": "ORDER_USUAL",
            "tool_used": tool_name,
            "call_state": STATE_1_ASK_SYMPTOM,
            "ui_action": "SHOW_DRAFT",
            "hang_up": False,
            "order": draft_order,
            "comparison": None,
            "matched_medicines": matched_names,
            "blocked_items": blocked_notices,
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "default_reply": _pick_lang_text(
                language,
                mr=f"तुमची नेहमीची औषधे {usual_str} ड्राफ्टमध्ये घेतली आहेत. काही विशेष त्रास आहे का, की मी पुढे दर तपासू?",
                hi=f"आपकी नियमित दवाइयाँ {usual_str} ड्राफ्ट में जोड़ दी हैं। कोई खास तकलीफ है या मैं सीधे आगे बढ़ूँ?",
                en=f"I added your regular medicines ({usual_str}) to the draft. If you don't mind, tell me what happened, or should I just move forward?",
            ),
        }

    if tool_name == "search_nearby_pharmacies":
        if order_obj is None or not order_obj.items:
            return {
                "intent": "NEEDS_MEDICINE",
                "tool_used": tool_name,
                "call_state": session.call_state,
                "ui_action": None,
                "hang_up": False,
                "order": order_obj,
                "comparison": None,
                "matched_medicines": [],
                "blocked_items": [],
                "location_address": session.resolved_address,
                "delivery_captain": None,
                "default_reply": _pick_lang_text(
                    language,
                    mr="कृपया आधी तुम्हाला कोणती गोळी किंवा औषध हवे आहे ते सांगा.",
                    hi="कृपया पहले बताइए कि आपको कौन सी दवाई चाहिए ताकि मैं दाम देख सकूँ।",
                    en="Please tell me which tablet or medicine you need first so I can compare pharmacy prices.",
                ),
            }

        sym = tool_args.get("symptom_note")
        symptom_ack_mr = ""
        symptom_ack_hi = ""
        symptom_ack_en = ""
        if sym:
            session.symptom_note = str(sym).strip()
            order_obj.symptom_note = session.symptom_note
            symptom_ack_mr = "ठीक आहे, फार्मसिस्टसाठी नोंद केली आहे. "
            symptom_ack_hi = "ठीक है, मैंने फार्मासिस्ट के लिए यह बात लिख ली है। "
            symptom_ack_en = "Noted for the pharmacist. "

        comparison = _compare_order_across_pharmacies(db, order_obj)
        session.selected_pharmacy_id = comparison.lowest_pharmacy_id
        session.call_state = STATE_3_CART_LOCK
        db.commit()

        min_p = int(comparison.min_price_inr)
        max_p = int(comparison.max_price_inr)
        best_store = comparison.lowest_pharmacy_name
        return {
            "intent": "COMPARE_PHARMACIES",
            "tool_used": "search_nearby_pharmacies",
            "call_state": STATE_3_CART_LOCK,
            "ui_action": "SHOW_COMPARISON",
            "hang_up": False,
            "order": order_obj,
            "comparison": comparison,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "default_reply": _pick_lang_text(
                language,
                mr=f"{symptom_ack_mr}जवळच्या चार दुकानांमध्ये दर {min_p} ते {max_p} रुपये आहेत, आणि सर्वात कमी {best_store} येथे {min_p} रुपये आहे. हे लॉक करू का की अजून काही जोडायचे आहे?",
                hi=f"{symptom_ack_hi}आस-पास की दुकानों में दाम {min_p} से {max_p} रुपये तक हैं, और सबसे सस्ता {best_store} पर {min_p} रुपये में है। क्या इसे लॉक कर दूँ या कुछ और जोड़ना है?",
                en=f"{symptom_ack_en}I searched nearby Nagpur pharmacies. Prices vary from ₹{min_p} to ₹{max_p}, and the cheapest store is {best_store} at ₹{min_p}. Would you like to lock this or add something else to your cart?",
            ),
        }

    if tool_name == "request_gps_location":
        if order_obj is None or not order_obj.items:
            return {
                "intent": "NEEDS_MEDICINE",
                "tool_used": tool_name,
                "call_state": STATE_IDLE,
                "ui_action": None,
                "hang_up": False,
                "order": None,
                "comparison": None,
                "matched_medicines": [],
                "blocked_items": [],
                "location_address": None,
                "delivery_captain": None,
                "default_reply": _pick_lang_text(
                    language,
                    mr="कृपया आधी औषध कार्टमध्ये जोडा.",
                    hi="कृपया पहले कार्ट में कोई दवाई जोड़ लीजिए।",
                    en="Please add a medicine to your cart first before shipping.",
                ),
            }
        comparison = _compare_order_across_pharmacies(db, order_obj)
        session.call_state = STATE_4_LOCATION
        session.awaiting_address_confirm = False
        db.commit()
        return {
            "intent": "REQUEST_LOCATION",
            "tool_used": tool_name,
            "call_state": STATE_4_LOCATION,
            "ui_action": "TRIGGER_GPS",
            "hang_up": False,
            "order": order_obj,
            "comparison": comparison,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": None,
            "delivery_captain": None,
            "default_reply": _pick_lang_text(
                language,
                mr="सध्या माझ्याकडे तुमचा पत्ता नाहीये. कृपया लोकेशन सुरू करा किंवा हो म्हणा म्हणजे मी पत्ता घेते.",
                hi="अभी मेरे पास आपका पता नहीं है। कृपया लोकेशन ऑन कर दें या बस हाँ बोल दें तो मैं आपका पता ले लूँगी।",
                en="I don't have your delivery location yet. Please allow GPS location on your screen, or just say yes and I will fetch your address.",
            ),
        }

    if tool_name == "fetch_fallback_address" and (order_obj is None or order_obj.status != OrderStatus.DRAFT or not order_obj.items):
        raise HTTPException(409, "There is no order to confirm.")

    if tool_name == "fetch_fallback_address":
        comparison = _compare_order_across_pharmacies(db, order_obj) if order_obj else None
        session.call_state = STATE_4_LOCATION
        session.resolved_address = session.resolved_address or elder_address
        session.awaiting_address_confirm = True
        db.commit()
        return {
            "intent": "CONFIRM_ADDRESS",
            "tool_used": tool_name,
            "call_state": STATE_4_LOCATION,
            "ui_action": "SHOW_ADDRESS_CONFIRM",
            "hang_up": False,
            "order": order_obj,
            "comparison": comparison,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "default_reply": _purchase_prompt(language, session.resolved_address, order_obj, comparison, session.selected_pharmacy_id),
        }

    if tool_name == "lock_order_and_hangup":
        if order_obj is None or not order_obj.items:
            return {
                "intent": "NEEDS_MEDICINE",
                "tool_used": tool_name,
                "call_state": STATE_IDLE,
                "ui_action": None,
                "hang_up": False,
                "order": None,
                "comparison": None,
                "matched_medicines": [],
                "blocked_items": [],
                "location_address": None,
                "delivery_captain": None,
                "default_reply": _pick_lang_text(
                    language,
                    mr="लॉक करण्यासाठी कोणतीही ऑर्डर तयार नाही.",
                    hi="लॉक करने के लिए अभी कोई ऑर्डर नहीं है।",
                    en="There is no active order to lock yet.",
                ),
            }
        # Safety gate: never lock without confirmed/fetched location first
        if not session.awaiting_address_confirm and not session.location_confirmed:
            comparison = _compare_order_across_pharmacies(db, order_obj)
            session.call_state = STATE_4_LOCATION
            session.awaiting_address_confirm = False
            db.commit()
            return {
                "intent": "REQUEST_LOCATION",
                "tool_used": "request_gps_location",
                "call_state": STATE_4_LOCATION,
                "ui_action": "TRIGGER_GPS",
                "hang_up": False,
                "order": order_obj,
                "comparison": comparison,
                "matched_medicines": [],
                "blocked_items": [],
                "location_address": None,
                "delivery_captain": None,
                "default_reply": _pick_lang_text(
                    language,
                    mr="ऑर्डर लॉक करण्याआधी पत्ता तपासणे गरजेचे आहे. कृपया लोकेशन सुरू करा किंवा हो म्हणा.",
                    hi="ऑर्डर लॉक करने से पहले आपका पता कन्फर्म करना जरूरी है। कृपया लोकेशन ऑन करें या हाँ बोलें।",
                    en="Before locking, I need to confirm your delivery location. Please allow GPS or say yes to fetch your address.",
                ),
            }

        if order_obj.status != OrderStatus.DRAFT or not session.awaiting_address_confirm or not _confirms_purchase(transcript):
            raise HTTPException(409, "Please review the order and explicitly confirm it first.")
        comparison = _compare_order_across_pharmacies(db, order_obj)
        target_pharmacy_id = session.selected_pharmacy_id or comparison.lowest_pharmacy_id
        locked_order = orders_controller.lock_verified_call_order(
            db,
            order_id=order_obj.id,
            pharmacy_id=target_pharmacy_id,
            delivery_address=session.resolved_address or elder_address,
            delivery_captain="Captain Rajesh",
            symptom_note=session.symptom_note,
        )
        session.location_confirmed = True
        session.awaiting_address_confirm = False
        session.call_state = STATE_5_LOCKED_HANGUP
        db.commit()
        eta_mins = locked_order.eta_minutes or 15
        return {
            "intent": "ORDER_LOCKED",
            "tool_used": tool_name,
            "call_state": STATE_5_LOCKED_HANGUP,
            "ui_action": "ORDER_LOCKED_HANGUP",
            "hang_up": True,
            "order": locked_order,
            "comparison": comparison,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": "Captain Rajesh",
            "eta_minutes": eta_mins,
            "default_reply": _pick_lang_text(
                language,
                mr=f"{locked_order.order_number} ऑर्डर फार्मसीकडे तपासणीसाठी पाठवली आहे.",
                hi=f"ऑर्डर {locked_order.order_number} जांच के लिए फार्मेसी को भेज दिया है।",
                en=f"Order {locked_order.order_number} is with the pharmacy for review.",
            ),
        }

    if tool_name == "track_delivery":
        recent = orders_controller.list_orders(db, elder_id=elder_id)
        latest = next((o for o in recent if o.status == OrderStatus.OUT_FOR_DELIVERY), None)
        latest = latest or next((o for o in recent if o.status != OrderStatus.DRAFT), None)
        point = current_position(db, latest)
        text = _pick_lang_text(language,
            mr="कॅप्टनचे शेवटचे ठिकाण नकाशावर आहे." if point else "कॅप्टनचे सध्याचे ठिकाण उपलब्ध नाही.",
            hi="कैप्टन की आखिरी लोकेशन नक्शे पर है।" if point else "कैप्टन की लोकेशन अभी उपलब्ध नहीं है।",
            en="I opened the captain’s latest shared location." if point else "The captain’s live location is not available yet.",
        )
        if language == "ta-IN":
            text = "ஓட்டுநரின் இருப்பிடம் வரைபடத்தில் உள்ளது." if point else "ஓட்டுநரின் இருப்பிடம் இன்னும் கிடைக்கவில்லை."
        return {
            "intent": "TRACK_DELIVERY", "tool_used": tool_name, "call_state": session.call_state,
            "ui_action": "SHOW_TRACKING", "hang_up": False, "order": latest,
            "location_address": None, "delivery_captain": latest.delivery_captain if latest else None,
            "default_reply": text,
        }

    if tool_name == "check_home_pillbox":
        all_usual = users_controller.get_elder_usual_medicines(db, elder_id)
        usual_rows = list(all_usual)
        matches = catalog_controller.match_medicines_in_text(db, transcript)
        if matches:
            codes = {medicine.code for medicine in matches}
            filtered = [row for row in all_usual if row.medicine_code in codes]
            if filtered:
                usual_rows = filtered
        total = sum(row.remaining_tablets for row in usual_rows)
        if language == "ta-IN":
            summary = ", ".join(f"{row.medicine_name}: {row.remaining_tablets}" for row in usual_rows)
        summary_en = "; ".join(
            f"{u.medicine_name}: {u.remaining_tablets} left"
            + (" (Low Stock)" if u.remaining_tablets <= 3 else "")
            for u in usual_rows
        )
        summary_hi = ", ".join(
            f"{u.medicine_name} की {u.remaining_tablets} गोलियां बची हैं"
            + (" जो कम हैं" if u.remaining_tablets <= 3 else "")
            for u in usual_rows
        )
        summary_mr = ", ".join(
            f"{u.medicine_name} च्या {u.remaining_tablets} गोळ्या शिल्लक आहेत"
            + (" ज्या कमी आहेत" if u.remaining_tablets <= 3 else "")
            for u in usual_rows
        )
        return {
            "intent": "PILLBOX_CHECK",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": "HIGHLIGHT_PILLBOX",
            "hang_up": False,
            "order": order_obj,
            "comparison": None,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "tool_data": {
                "total_tablets": total,
                "medicines": [
                    {
                        "code": u.medicine_code,
                        "name": u.medicine_name,
                        "remaining_tablets": u.remaining_tablets,
                        "low_stock": u.remaining_tablets <= 3,
                    }
                    for u in usual_rows
                ],
            },
            "default_reply": f"மொத்தம் {total} மாத்திரைகள் உள்ளன. {summary}" if language == "ta-IN" else _pick_lang_text(
                language,
                mr=f"एकूण {total} गोळ्या शिल्लक आहेत. {summary_mr}",
                hi=f"कुल {total} गोलियां बची हैं। {summary_hi}",
                en=f"You have {total} tablets recorded across {len(usual_rows)} medicines. {summary_en}",
            ),
        }

    if tool_name == "check_order_status":
        latest = orders_controller.get_latest_elder_order(db, elder_id)
        return {
            "intent": "CHECK_STATUS",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": None,
            "hang_up": False,
            "order": latest,
            "comparison": None,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": latest.delivery_captain if latest else None,
            "default_reply": _build_status_readback(language, latest, pharmacy_name),
        }

    if tool_name == "check_purchase_history":
        usual_rows = users_controller.get_elder_usual_medicines(db, elder_id)
        days = usual_rows[0].last_purchased_days_ago if usual_rows else 14
        return {
            "intent": "PURCHASE_HISTORY",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": None,
            "hang_up": False,
            "order": order_obj,
            "comparison": None,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "default_reply": _pick_lang_text(
                language,
                mr=f"तुम्ही मागील वेळी {days} दिवसांपूर्वी {pharmacy_name} मधून नियमित औषधे घेतली होती.",
                hi=f"आपने पिछली बार {days} दिन पहले {pharmacy_name} से नियमित दवाइयां खरीदी थीं।",
                en=f"Your last medicine refill was {days} days ago from {pharmacy_name}.",
            ),
        }

    if tool_name == "search_catalog":
        q = str(tool_args.get("query") or "").strip()
        hits = catalog_controller.list_medicines(db, query=q, include_blocked=False, language=language)
        structured_hits = [
            {
                "code": m.code,
                "name": m.name,
                "generic_name": m.generic_name,
                "category": m.category,
                "schedule": m.schedule,
                "unit_label": m.unit_label,
                "price_inr": m.price_inr,
                "in_stock": m.in_stock,
            }
            for m in hits[:10]
        ]
        summary = ", ".join(f"{m.name} ({m.generic_name}, ₹{int(m.price_inr)})" for m in hits[:5])
        return {
            "intent": "CATALOG_SEARCH",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": "OPEN_SEARCH",
            "search_query": q,
            "hang_up": False,
            "order": order_obj,
            "comparison": None,
            "matched_medicines": [m.name for m in hits[:5]],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "tool_data": {"query": q, "count": len(hits), "matches": structured_hits},
            "default_reply": _pick_lang_text(
                language,
                mr=f"उपलब्ध औषधे: {summary}." if summary else "या नावाचे कोणतेही औषध सापडले नाही.",
                hi=f"उपलब्ध दवाइयां: {summary}।" if summary else "इस नाम की कोई दवाई नहीं मिली।",
                en=f"I searched our catalog for '{q}': {summary}." if summary else f"No matching medicines found for '{q}'.",
            ),
        }

    if tool_name == "compare_pharmacy_prices":
        raw_names = [str(n).strip() for n in (tool_args.get("medicine_names") or []) if str(n).strip()]
        pairs: list[tuple[str, int]] = []
        matched_meds_list: list[MedicineCatalog] = []
        for raw in raw_names:
            try:
                med = catalog_controller.get_medicine_or_404(db, raw)
                matched_meds_list.append(med)
            except HTTPException:
                for m in catalog_controller.match_medicines_in_text(db, raw):
                    matched_meds_list.append(m)
        seen_codes: set[str] = set()
        for m in matched_meds_list:
            if m.code not in seen_codes:
                seen_codes.add(m.code)
                pairs.append((m.code, 1))
        if not pairs and raw_names:
            for m in catalog_controller.list_medicines(db, query=raw_names[0], include_blocked=False)[:2]:
                if m.code not in seen_codes:
                    seen_codes.add(m.code)
                    pairs.append((m.code, 1))
        if not pairs:
            return {
                "intent": "CATALOG_SEARCH",
                "tool_used": tool_name,
                "call_state": session.call_state,
                "ui_action": "OPEN_SEARCH",
                "search_query": " ".join(raw_names),
                "hang_up": False,
                "order": order_obj,
                "comparison": None,
                "matched_medicines": [],
                "blocked_items": [],
                "location_address": session.resolved_address,
                "delivery_captain": None,
                "tool_data": {"quotes": [], "message": "No matching medicines found to compare."},
                "default_reply": "Tell me which medicine brand or code you want me to price-compare.",
            }
        comparison = catalog_controller.compare_pharmacy_prices(db, pairs)
        quotes_data = [
            {
                "pharmacy_id": q.pharmacy_id,
                "pharmacy_name": q.pharmacy_name,
                "distance_km": q.distance_km,
                "total_inr": q.total_inr,
                "items": [{"name": it.medicine_name, "unit_price": it.unit_price_inr} for it in q.items],
            }
            for q in comparison.quotes
        ]
        return {
            "intent": "COMPARE_PHARMACIES",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": "SHOW_COMPARISON",
            "hang_up": False,
            "order": order_obj,
            "comparison": comparison,
            "matched_medicines": [m.name for m in matched_meds_list],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "tool_data": {
                "min_price_inr": comparison.min_price_inr,
                "max_price_inr": comparison.max_price_inr,
                "lowest_pharmacy": comparison.lowest_pharmacy_name,
                "quotes": quotes_data,
            },
            "default_reply": (
                f"Prices range from ₹{int(comparison.min_price_inr)} to ₹{int(comparison.max_price_inr)}; "
                f"{comparison.lowest_pharmacy_name} is lowest at ₹{int(comparison.min_price_inr)}."
            ),
        }

    if tool_name == "inspect_customer_workspace":
        from app.modules.workspace.model import HealthEntry, Routine
        elder = users_controller.get_elder_or_404(db, elder_id)
        usual_rows = users_controller.get_elder_usual_medicines(db, elder_id)
        routines = list(db.scalars(select(Routine).where(Routine.elder_id == elder_id).order_by(Routine.at)))
        entries = list(db.scalars(select(HealthEntry).where(HealthEntry.elder_id == elder_id).order_by(HealthEntry.id.desc()).limit(6)))
        all_orders = orders_controller.list_orders(db, elder_id=elder_id)
        return {
            "intent": "WORKSPACE_INSPECTED",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": None,
            "hang_up": False,
            "order": order_obj,
            "comparison": None,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address or elder.address,
            "delivery_captain": None,
            "tool_data": {
                "profile": {
                    "name": elder.name,
                    "address": elder.address,
                    "preferred_language": elder.preferred_language,
                    "trusted_pharmacy": elder.trusted_pharmacy.name,
                },
                "medicine_box": [
                    {"code": u.medicine_code, "name": u.medicine_name, "remaining_tablets": u.remaining_tablets, "unit_label": u.unit_label}
                    for u in usual_rows
                ],
                "reminders": [{"id": r.id, "code": r.code, "at": r.at, "quantity": r.quantity} for r in routines],
                "recent_entries": [{"kind": e.kind, "description": e.description} for e in entries],
                "draft_cart": (
                    {
                        "order_id": order_obj.id,
                        "order_number": order_obj.order_number,
                        "payment_method": order_obj.payment_method.value,
                        "total_inr": order_obj.total_amount_inr,
                        "items": [{"code": i.medicine_code, "name": i.medicine_name, "qty": i.quantity, "price": i.line_total_inr} for i in order_obj.items],
                    }
                    if order_obj
                    else None
                ),
                "recent_orders": [
                    {"id": o.id, "order_number": o.order_number, "status": o.status.value, "total_inr": o.total_amount_inr, "captain": o.delivery_captain}
                    for o in all_orders[:4]
                ],
            },
            "default_reply": f"Loaded workspace details for {elder.name}.",
        }

    if tool_name == "manage_draft_cart":
        from app.modules.orders.model import PaymentMethod
        from app.modules.orders.schema import OrderDraftPatchIn
        action = str(tool_args.get("action") or "view").lower()
        if action == "order_usual":
            return _execute_agent_tool(
                db, tool_name="order_usual_medicines", tool_args={}, session=session,
                elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
                transcript=transcript, language=language,
            )
        if action == "add":
            return _execute_agent_tool(
                db,
                tool_name="add_medicines_to_draft",
                tool_args={"medicine_names": tool_args.get("medicine_names") or []},
                session=session, elder_id=elder_id, elder_address=elder_address,
                pharmacy_name=pharmacy_name, transcript=transcript, language=language,
            )
        if action == "remove" and order_obj and order_obj.status == OrderStatus.DRAFT:
            remove_ids = [str(x).strip() for x in (tool_args.get("remove_names") or []) if str(x).strip()]
            updated_draft, removed_names = orders_controller.remove_items_from_draft(db, order_obj.id, identifiers=remove_ids)
            return {
                "intent": "CART_UPDATED",
                "tool_used": tool_name,
                "call_state": session.call_state if updated_draft.items else STATE_IDLE,
                "ui_action": "SHOW_DRAFT" if updated_draft.items else None,
                "hang_up": False,
                "order": updated_draft,
                "comparison": _compare_order_across_pharmacies(db, updated_draft) if updated_draft.items else None,
                "matched_medicines": [],
                "blocked_items": [],
                "location_address": session.resolved_address,
                "delivery_captain": None,
                "tool_data": {
                    "removed": removed_names,
                    "remaining_items": [{"code": i.medicine_code, "name": i.medicine_name, "qty": i.quantity} for i in updated_draft.items],
                    "total_inr": updated_draft.total_amount_inr,
                },
                "default_reply": (
                    f"Removed {', '.join(removed_names)} from your draft cart."
                    if removed_names
                    else "Those items weren't in your draft cart."
                ),
            }
        if action == "clear" and order_obj and order_obj.status == OrderStatus.DRAFT:
            updated_draft, removed_names = orders_controller.remove_items_from_draft(db, order_obj.id, clear_all=True)
            session.call_state = STATE_IDLE
            db.commit()
            return {
                "intent": "CART_CLEARED",
                "tool_used": tool_name,
                "call_state": STATE_IDLE,
                "ui_action": None,
                "hang_up": False,
                "order": updated_draft,
                "comparison": None,
                "matched_medicines": [],
                "blocked_items": [],
                "location_address": session.resolved_address,
                "delivery_captain": None,
                "tool_data": {"cleared": removed_names},
                "default_reply": "Cleared all items from your draft cart.",
            }
        if action == "set_payment" and order_obj and order_obj.status == OrderStatus.DRAFT:
            raw_pm = str(tool_args.get("payment_method") or "CASH_ON_DELIVERY").upper()
            pm = PaymentMethod.UPI_ON_DELIVERY if "UPI" in raw_pm else PaymentMethod.CASH_ON_DELIVERY
            updated_draft = orders_controller.patch_draft_order(db, order_obj.id, OrderDraftPatchIn(payment_method=pm))
            return {
                "intent": "CART_UPDATED",
                "tool_used": tool_name,
                "call_state": session.call_state,
                "ui_action": "SHOW_DRAFT",
                "hang_up": False,
                "order": updated_draft,
                "comparison": _compare_order_across_pharmacies(db, updated_draft) if updated_draft.items else None,
                "matched_medicines": [],
                "blocked_items": [],
                "location_address": session.resolved_address,
                "delivery_captain": None,
                "tool_data": {"payment_method": updated_draft.payment_method.value, "total_inr": updated_draft.total_amount_inr},
                "default_reply": f"Updated your draft payment preference to {updated_draft.payment_method.value.replace('_', ' ').title()}.",
            }
        # View cart
        items_data = [{"code": i.medicine_code, "name": i.medicine_name, "qty": i.quantity, "price": i.line_total_inr} for i in (order_obj.items if order_obj else [])]
        return {
            "intent": "VIEW_CART",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": "SHOW_DRAFT" if items_data else None,
            "hang_up": False,
            "order": order_obj,
            "comparison": _compare_order_across_pharmacies(db, order_obj) if items_data else None,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "tool_data": {"items": items_data, "total_inr": order_obj.total_amount_inr if order_obj else 0},
            "default_reply": f"Your draft has {len(items_data)} item(s)." if items_data else "Your draft cart is currently empty.",
        }

    if tool_name == "manage_reminders":
        from app.modules.workspace.model import Routine
        action = str(tool_args.get("action") or "list").lower()
        usual_rows = users_controller.get_elder_usual_medicines(db, elder_id)
        names_map = {m.medicine_code: m.medicine_name for m in usual_rows}
        if action == "add":
            med_name = str(tool_args.get("medicine_name") or "").strip()
            at = str(tool_args.get("time_hhmm") or "08:00").strip()
            qty = max(1, min(99, int(tool_args.get("quantity") or 1)))
            matches = catalog_controller.match_medicines_in_text(db, med_name)
            box_codes = {m.medicine_code for m in usual_rows}
            target_med = next((m for m in matches if m.code in box_codes), None)
            if not target_med:
                return {
                    "intent": "REMINDER_CLARIFY",
                    "tool_used": tool_name,
                    "call_state": session.call_state,
                    "ui_action": "OPEN_REMINDERS",
                    "hang_up": False,
                    "order": order_obj,
                    "comparison": None,
                    "matched_medicines": [],
                    "blocked_items": [],
                    "location_address": session.resolved_address,
                    "delivery_captain": None,
                    "tool_data": {"error": "Medicine not found in customer box", "available_box": list(names_map.values())},
                    "default_reply": f"Please pick a medicine from your box: {', '.join(names_map.values()) or 'none recorded yet'}.",
                }
            if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", at):
                at = "08:00"
            existing = db.scalar(select(Routine).where(Routine.elder_id == elder_id, Routine.code == target_med.code, Routine.at == at))
            if not existing:
                db.add(Routine(elder_id=elder_id, code=target_med.code, at=at, quantity=qty))
                db.commit()
        elif action == "delete" and tool_args.get("routine_id"):
            r_obj = db.get(Routine, int(tool_args["routine_id"]))
            if r_obj and r_obj.elder_id == elder_id:
                db.delete(r_obj)
                db.commit()
        rows = list(db.scalars(select(Routine).where(Routine.elder_id == elder_id).order_by(Routine.at)))
        reminders_data = [{"id": r.id, "code": r.code, "medicine": names_map.get(r.code, r.code), "at": r.at, "quantity": r.quantity} for r in rows]
        return {
            "intent": "ROUTINE",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": "OPEN_REMINDERS",
            "hang_up": False,
            "order": order_obj,
            "comparison": None,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "tool_data": {"reminders": reminders_data},
            "default_reply": (
                "Scheduled reminders: " + ", ".join(f"{r['medicine']} at {r['at']}" for r in reminders_data)
                if reminders_data
                else "You have no scheduled reminders yet."
            ),
        }

    if tool_name == "open_ui_panel":
        panel_type = str(tool_args.get("panel_type") or "MedicineSearchPanel")
        q = str(tool_args.get("query") or "").strip() or None
        action_map = {
            "MedicineSearchPanel": "OPEN_SEARCH",
            "MedicineBoxPanel": "HIGHLIGHT_PILLBOX",
            "OrderPreviewPanel": "SHOW_DRAFT",
            "OrderTrackingPanel": "SHOW_TRACKING",
            "ReminderPanel": "OPEN_REMINDERS",
            "PrescriptionViewer": "OPEN_PRESCRIPTIONS",
            "FamilySharingPanel": "OPEN_FAMILY",
        }
        return {
            "intent": "OPEN_PANEL",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": action_map.get(panel_type, "OPEN_SEARCH"),
            "search_query": q,
            "hang_up": False,
            "order": order_obj,
            "comparison": None,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "tool_data": {"opened_panel": panel_type, "query": q},
            "default_reply": f"Opened {panel_type.replace('Panel', '')} on your screen.",
        }

    if tool_name == "check_pending_substitutions":
        all_orders = orders_controller.list_orders(db, elder_id=elder_id)
        pending = [o for o in all_orders if o.status == OrderStatus.CHANGES_PROPOSED]
        if not pending:
            msg = _pick_lang_text(
                language,
                mr="सध्या फार्मसिस्टकडून कोणताही औषध बदलाचा प्रस्ताव प्रलंबित नाही.",
                hi="फिलहाल फार्मासिस्ट की तरफ से कोई दवाई बदलने का अनुरोध नहीं है।",
                en="You have no pending pharmacist substitution requests right now.",
            )
        else:
            subs = [s for s in pending[0].substitutions if s.status == "PENDING"]
            sub_txt = ", ".join(f"{s.original_medicine_name} ते {s.proposed_medicine_name}" for s in subs)
            msg = _pick_lang_text(
                language,
                mr=f"ऑर्डर {pending[0].order_number} मध्ये फार्मसिस्टने पर्याय सुचवला आहे: {sub_txt}. कृपया स्क्रीनवर मंजूर करा.",
                hi=f"ऑर्डर {pending[0].order_number} में फार्मासिस्ट ने विकल्प भेजा है: {sub_txt}। कृपया स्क्रीन पर Approve दबाएं।",
                en=f"Order {pending[0].order_number} has a substitution request: {sub_txt}. Please tap Approve Change or Reject on screen.",
            )
        return {
            "intent": "CHECK_SUBSTITUTIONS",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": None,
            "hang_up": False,
            "order": pending[0] if pending else order_obj,
            "comparison": None,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "default_reply": msg,
        }

    if tool_name == "record_medicine_intake":
        med_names = [str(n).strip() for n in (tool_args.get("medicine_names") or []) if str(n).strip()]
        qty_raw = tool_args.get("quantity") or 1
        try:
            qty = max(1, min(20, int(qty_raw)))
        except (TypeError, ValueError):
            qty = 1
        matched_codes: list[str] = []
        for raw_name in med_names:
            for med in catalog_controller.match_medicines_in_text(db, raw_name):
                if med.code not in matched_codes:
                    matched_codes.append(med.code)
        intake = log_medicine_intake(
            db,
            elder_id,
            medicine_codes=matched_codes or None,
            quantity=qty,
            note=transcript,
        )
        if not intake["updated"]:
            dep_names = ", ".join(d["medicine_name"] for d in intake["depleted"])
            msg = (
                f"Recorded your note, though {dep_names} already has 0 tablets remaining in your medicine box. Would you like to order a refill?"
                if dep_names
                else "Your home medicine box does not have any active medicines to deduct."
            )
            return {
                "intent": "BOX_DEPLETED" if dep_names else "PILLBOX_EMPTY",
                "tool_used": tool_name,
                "call_state": session.call_state,
                "ui_action": "HIGHLIGHT_PILLBOX",
                "hang_up": False,
                "order": order_obj,
                "comparison": None,
                "matched_medicines": [],
                "blocked_items": [],
                "location_address": session.resolved_address,
                "delivery_captain": None,
                "default_reply": msg,
            }
        summary = ", ".join(
            f"{item['medicine_name']} ({item['remaining_tablets']} left)"
            for item in intake["updated"]
        )
        return {
            "intent": "BOX_UPDATED",
            "tool_used": tool_name,
            "call_state": session.call_state,
            "ui_action": "HIGHLIGHT_PILLBOX",
            "hang_up": False,
            "order": order_obj,
            "comparison": None,
            "matched_medicines": [item["medicine_name"] for item in intake["updated"]],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "default_reply": f"Recorded today's intake and reduced your available medicine stock: {summary}.",
        }

    return {
        "intent": "UNRECOGNIZED",
        "tool_used": None,
        "call_state": session.call_state,
        "ui_action": None,
        "hang_up": False,
        "order": order_obj,
        "comparison": None,
        "matched_medicines": [],
        "blocked_items": [],
        "location_address": session.resolved_address,
        "delivery_captain": None,
        "default_reply": _pick_lang_text(
            language,
            mr="कृपया तुम्हाला कोणते औषध हवे आहे ते सांगा, किंवा ऑर्डर स्टेटस विचारा.",
            hi="कृपया बताइए आपको कौन सी दवाई चाहिए, या अपनी दवाई पेटी के बारे में पूछें।",
            en="Tell me which medicine you need, or ask about your pillbox or order status.",
        ),
    }


async def _run_openrouter_agent(
    db: Session,
    *,
    api_key: str,
    session: VoiceCallSession,
    elder_id: int,
    elder_address: str,
    pharmacy_name: str,
    transcript: str,
    language: str,
    english_transcript: str | None = None,
) -> dict[str, Any] | None:
    """Invoke OpenRouter with real backend tools so the call is genuinely agentic."""
    order_obj = (
        orders_controller.get_order_or_404(db, session.order_id)
        if session.order_id
        else orders_controller.get_active_draft_order(db, elder_id)
    )
    cart_summary = (
        [{"name": i.medicine_name, "qty": i.quantity, "schedule": i.schedule} for i in order_obj.items]
        if order_obj
        else []
    )

    lang_name = SARVAM_LANGUAGES.get(language, SARVAM_LANGUAGES["en-IN"])["name"]
    system_prompt = (
        "You are Sahayak, a truly agentic pharmacy and medicine care assistant. "
        "Speak naturally and concisely in 1-3 short spoken sentences with no scripts or robotic templates. "
        "CRITICAL RULES FOR EXPLORING & ANSWERING ACCURATELY:\n"
        "1. QUESTIONS vs ORDERS: If the user is ASKING about a medicine or composition (e.g., 'Can I get paracetamol today?', 'Do you have...', 'I am asking about Paracetamol not Dolo 650'), DO NOT call add_medicines_to_draft! Call search_catalog (and compare_pharmacy_prices if helpful) to inspect all exact options (both generic Acetaminophen/Paracetamol items and brands like Crocin Advance 500mg or Dolo 650mg), explain the actual options transparently, and ask which one they prefer.\n"
        "2. CORRECTIONS & CART EDITS: If a user corrects you or says they did not want an item in the draft cart (like Dolo 650), call manage_draft_cart(action='remove', remove_names=[...]) immediately AND search_catalog for what they actually asked about.\n"
        "3. EXPLORE THE APP: Use inspect_customer_workspace, search_catalog, compare_pharmacy_prices, manage_draft_cart, manage_reminders, check_home_pillbox, record_medicine_intake, check_order_status, and open_ui_panel so the screen panel stays synced with the conversation.\n"
        "4. ORDERING FLOW (when user actually requests to order/buy): Step 1 add_medicines_to_draft -> Step 2 search_nearby_pharmacies -> Step 4 request_gps_location / fetch_fallback_address -> Step 5 lock_order_and_hangup ONLY when awaiting_address_confirm=true and user explicitly says yes. NEVER give medical advice or prescribe.\n"
        f"- Current call_state: {session.call_state}\n"
        f"- Current draft cart: {json.dumps(cart_summary)}\n"
        f"- Location fetched: {session.resolved_address or 'NONE'} | awaiting_address_confirm: {session.awaiting_address_confirm}\n"
        f"LANGUAGE RULE: Understand any of 11 Indian languages natively, and respond strictly and naturally in {lang_name} ({language}). Never say 'Namaste' unless the user greets with it first."
    )

    history = _load_history(session)
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    messages.extend(history)
    user_turn_msg = (
        f"{transcript}\n[English meaning: {english_transcript}]"
        if english_transcript and english_transcript.strip() and english_transcript != transcript
        else transcript
    )
    messages.append({"role": "user", "content": user_turn_msg})

    url = f"{settings.OPENROUTER_BASE_URL.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://sahayak.local",
        "X-Title": "Sahayak Agentic Call",
    }

    for model_id in (settings.OPENROUTER_MODEL, settings.OPENROUTER_FALLBACK_MODEL):
        loop_messages = list(messages)
        merged_state: dict[str, Any] | None = None
        tools_invoked: list[str] = []
        try:
            async with _http_client(16.0) as client:
                for _hop in range(4):
                    payload = {
                        "model": model_id,
                        "max_tokens": 280,
                        "temperature": 0.25,
                        "reasoning": {"effort": "none"},
                        "messages": loop_messages,
                        "tools": AGENT_TOOLS,
                        "tool_choice": "auto",
                    }
                    resp = await client.post(url, headers=headers, json=payload)
                    resp.raise_for_status()
                    choice_msg = resp.json()["choices"][0]["message"]
                    tool_calls = choice_msg.get("tool_calls") or []

                    if not tool_calls:
                        text_reply = str(choice_msg.get("content") or "").strip()
                        if merged_state is not None:
                            if text_reply:
                                merged_state["default_reply"] = text_reply
                            if tools_invoked:
                                merged_state["tool_used"] = " -> ".join(dict.fromkeys(tools_invoked))
                            return merged_state

                        match_source = english_transcript or transcript
                        has_indic_med_cue = bool(
                            re.search(
                                r"पैरासिटामोल|पॅरासिटामॉल|दवाई|दवा|गोली|गोळी|औषध|औषधे|દવા|மருந்து|மாத்திரை|మందు|ওষুধ|ಮందు|മരുന്ന്|ਦਵਾਈ",
                                transcript.lower(),
                            )
                        )
                        if (
                            text_reply
                            and not has_indic_med_cue
                            and not catalog_controller.match_medicines_in_text(db, match_source)
                            and _detect_intent(match_source) == "ORDER_MEDICINES"
                        ):
                            return {
                                "intent": "CONVERSATION",
                                "tool_used": None,
                                "call_state": session.call_state,
                                "ui_action": None,
                                "search_query": None,
                                "hang_up": False,
                                "order": order_obj,
                                "comparison": None,
                                "matched_medicines": [],
                                "blocked_items": [],
                                "location_address": session.resolved_address,
                                "delivery_captain": None,
                                "default_reply": text_reply,
                            }
                        return None

                    loop_messages.append(choice_msg)
                    for tc in tool_calls[:4]:
                        fn_name = str(tc["function"]["name"])
                        raw_args = tc["function"].get("arguments") or "{}"
                        fn_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                        exec_res = _execute_agent_tool(
                            db,
                            tool_name=fn_name,
                            tool_args=fn_args,
                            session=session,
                            elder_id=elder_id,
                            elder_address=elder_address,
                            pharmacy_name=pharmacy_name,
                            transcript=transcript,
                            language=language,
                        )
                        tools_invoked.append(fn_name)
                        if merged_state is None:
                            merged_state = dict(exec_res)
                        else:
                            for keep_key in ("order", "comparison", "ui_action", "search_query", "location_address", "delivery_captain"):
                                if exec_res.get(keep_key) is not None:
                                    merged_state[keep_key] = exec_res[keep_key]
                            for list_key in ("matched_medicines", "blocked_items"):
                                if exec_res.get(list_key):
                                    merged_state[list_key] = exec_res[list_key]
                            merged_state["hang_up"] = bool(merged_state.get("hang_up") or exec_res.get("hang_up"))
                            merged_state["call_state"] = exec_res.get("call_state", merged_state["call_state"])
                            merged_state["intent"] = exec_res.get("intent", merged_state["intent"])
                            merged_state["default_reply"] = exec_res.get("default_reply", merged_state["default_reply"])

                        observation = exec_res.get("tool_data") or {
                            "intent": exec_res.get("intent"),
                            "ui_action": exec_res.get("ui_action"),
                            "call_state": exec_res.get("call_state"),
                            "matched_medicines": exec_res.get("matched_medicines"),
                            "blocked_items": [b.medicine_name for b in (exec_res.get("blocked_items") or [])],
                            "order_items": [
                                {"name": i.medicine_name, "qty": i.quantity, "price": i.line_total_inr}
                                for i in (exec_res["order"].items if exec_res.get("order") else [])
                            ],
                            "reply_summary": exec_res.get("default_reply"),
                        }
                        loop_messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": str(tc.get("id") or fn_name),
                                "content": json.dumps(observation, ensure_ascii=False),
                            }
                        )

                    # Terminal lock & hangup stops immediately without extra LLM turn
                    if merged_state and merged_state.get("hang_up"):
                        return merged_state
                if merged_state is not None:
                    return merged_state
        except Exception:
            continue
    return None


def _run_deterministic_step(
    db: Session,
    *,
    session: VoiceCallSession,
    elder_id: int,
    elder_address: str,
    pharmacy_name: str,
    transcript: str,
    language: str,
) -> dict[str, Any]:
    """Deterministic 5-step fallback brain preserving full parity without OpenRouter."""
    intent = _detect_intent(transcript)
    order_obj = (
        orders_controller.get_order_or_404(db, session.order_id)
        if session.order_id
        else orders_controller.get_active_draft_order(db, elder_id)
    )

    if intent == "TRACK_DELIVERY":
        return _execute_agent_tool(
            db, tool_name="track_delivery", tool_args={}, session=session,
            elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
            transcript=transcript, language=language,
        )
    if intent == "PILLBOX_CHECK":
        return _execute_agent_tool(
            db, tool_name="check_home_pillbox", tool_args={}, session=session,
            elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
            transcript=transcript, language=language,
        )
    if intent == "PURCHASE_HISTORY":
        return _execute_agent_tool(
            db, tool_name="check_purchase_history", tool_args={}, session=session,
            elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
            transcript=transcript, language=language,
        )
    if intent == "CHECK_STATUS":
        return _execute_agent_tool(
            db, tool_name="check_order_status", tool_args={}, session=session,
            elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
            transcript=transcript, language=language,
        )
    if intent == "CONFIRM_REQUIRES_SCREEN" and not (
        session.call_state == STATE_4_LOCATION and session.awaiting_address_confirm
    ):
        orders_controller.record_audit_log(
            db,
            order_id=order_obj.id if order_obj else None,
            actor_type="VOICE_ADAPTER",
            actor_id=str(elder_id),
            action="VOICE_CONFIRM_BLOCKED",
            from_state=order_obj.status if order_obj else None,
            to_state=order_obj.status if order_obj else None,
            details={"transcript": transcript, "session_id": session.session_id},
        )
        db.commit()
        return {
            "intent": "CONFIRM_REQUIRES_SCREEN",
            "tool_used": None,
            "call_state": session.call_state,
            "ui_action": None,
            "hang_up": False,
            "order": order_obj,
            "comparison": None,
            "matched_medicines": [],
            "blocked_items": [],
            "location_address": session.resolved_address,
            "delivery_captain": None,
            "default_reply": (
                "For safety, shortcut voice confirm is disabled. Please complete location verification "
                "or tap the blue 'CONFIRM & SEND TO PHARMACY' button on screen."
            ),
        }

    if intent == "ORDER_USUAL":
        return _execute_agent_tool(
            db, tool_name="order_usual_medicines", tool_args={}, session=session,
            elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
            transcript=transcript, language=language,
        )

    matched_meds = catalog_controller.match_medicines_in_text(db, transcript)
    if matched_meds and session.call_state in {
        STATE_IDLE, STATE_1_ASK_SYMPTOM, STATE_3_CART_LOCK, STATE_5_LOCKED_HANGUP
    }:
        return _execute_agent_tool(
            db,
            tool_name="add_medicines_to_draft",
            tool_args={"medicine_names": [m.name for m in matched_meds]},
            session=session, elder_id=elder_id, elder_address=elder_address,
            pharmacy_name=pharmacy_name, transcript=transcript, language=language,
        )

    if session.call_state == STATE_1_ASK_SYMPTOM and order_obj is not None:
        sym = None if _wants_move_forward(transcript) else transcript.strip()
        return _execute_agent_tool(
            db,
            tool_name="search_nearby_pharmacies",
            tool_args={"symptom_note": sym} if sym else {},
            session=session, elder_id=elder_id, elder_address=elder_address,
            pharmacy_name=pharmacy_name, transcript=transcript, language=language,
        )

    if session.call_state == STATE_3_CART_LOCK and order_obj is not None:
        if _wants_lock_offer(transcript) or _is_negative(transcript):
            return _execute_agent_tool(
                db, tool_name="request_gps_location", tool_args={}, session=session,
                elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
                transcript=transcript, language=language,
            )

    if session.call_state == STATE_4_LOCATION and order_obj is not None:
        if not session.awaiting_address_confirm:
            if _is_affirmative(transcript) or re.search(r"saved address|home address|घर का पता|घरचा पत्ता|வீட்டு முகவரி", transcript.lower()):
                return _execute_agent_tool(
                    db, tool_name="fetch_fallback_address", tool_args={}, session=session,
                    elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
                    transcript=transcript, language=language,
                )
            return _execute_agent_tool(
                db, tool_name="request_gps_location", tool_args={}, session=session,
                elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
                transcript=transcript, language=language,
            )

        if _confirms_purchase(transcript):
            return _execute_agent_tool(
                db, tool_name="lock_order_and_hangup", tool_args={}, session=session,
                elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
                transcript=transcript, language=language,
            )
        if _is_negative(transcript):
            session.awaiting_address_confirm = False
            session.resolved_address = None
            db.commit()
            return _execute_agent_tool(
                db, tool_name="request_gps_location", tool_args={}, session=session,
                elder_id=elder_id, elder_address=elder_address, pharmacy_name=pharmacy_name,
                transcript=transcript, language=language,
            )

    return {
        "intent": "UNRECOGNIZED",
        "tool_used": None,
        "call_state": session.call_state,
        "ui_action": None,
        "hang_up": False,
        "order": order_obj,
        "comparison": None,
        "matched_medicines": [],
        "blocked_items": [],
        "location_address": session.resolved_address,
        "delivery_captain": None,
        "default_reply": "Tell me which medicine you would like, or ask to check your home medicine box or order status.",
    }


def _build_draft_readback(
    *,
    language: str,
    order: Order,
    blocked_items: list[BlockedMedicineNotice],
    pharmacy_name: str,
) -> str:
    """Construct a slow, clear bilingual read-back string for stateless drafts."""
    items_summary = ", ".join(
        f"{item.medicine_name} ({item.unit_label}, ₹{int(item.line_total_inr)})"
        for item in order.items
    )
    rx_note_mr = " डॉक्टरांची चिठ्ठी (Schedule H) फार्मसिस्ट तपासतील." if order.requires_prescription else ""
    rx_note_hi = " फार्मासिस्ट डॉक्टर की पर्ची (Schedule H) जांचेंगे।" if order.requires_prescription else ""
    rx_note_en = " Schedule H prescription will be verified by pharmacist." if order.requires_prescription else ""

    blocked_note = (
        f" Note: {', '.join(b.medicine_name for b in blocked_items)} blocked ({blocked_items[0].schedule}) — not added."
        if blocked_items
        else ""
    )

    if language == "mr-IN":
        return (
            f"हळू आणि स्पष्ट वाचन: {pharmacy_name} साठी तुमचा ड्राफ्ट तयार आहे — "
            f"{items_summary}. एकूण ₹{int(order.total_amount_inr)} (Cash किंवा UPI घरी पोहोचल्यावर)."
            f"{rx_note_mr}{blocked_note} "
            f"ऑर्डर पक्की करण्यासाठी कृपया स्क्रीनवरील 'Confirm Order' बटण दाबा."
        )
    if language == "hi-IN":
        return (
            f"धीरे और साफ़ जानकारी: {pharmacy_name} के लिए आपका ड्राफ्ट तैयार है — "
            f"{items_summary}. कुल ₹{int(order.total_amount_inr)} (डिलीवरी पर Cash या UPI)."
            f"{rx_note_hi}{blocked_note} "
            f"ऑर्डर पक्का करने के लिए कृपया स्क्रीन पर 'Confirm Order' बटन दबाएं।"
        )
    return (
        f"Slow read-back: Your draft order for {pharmacy_name} is ready — "
        f"{items_summary}. Total ₹{int(order.total_amount_inr)} via Cash or UPI on delivery."
        f"{rx_note_en}{blocked_note} "
        f"Voice cannot place orders: please press the 'Confirm Order' button on screen to place it."
    )


def _build_blocked_only_readback(language: str, blocked_items: list[BlockedMedicineNotice]) -> str:
    names = ", ".join(b.medicine_name for b in blocked_items)
    first_reason = blocked_items[0].reason
    if language == "mr-IN":
        return (
            f"क्षमस्व, {names} हे Schedule X नियंत्रित औषध आहे आणि सहाय्यक वरून मागवता येत नाही. "
            f"कृपया थेट डॉक्टरांचा सल्ला घ्या. ({first_reason})"
        )
    if language == "hi-IN":
        return (
            f"माफ़ कीजिए, {names} एक Schedule X नियंत्रित दवाई है और इसे सहायक से नहीं मंगाया जा सकता। "
            f"कृपया सीधे डॉक्टर से मिलें। ({first_reason})"
        )
    return f"Sorry, {names} is blocked ({blocked_items[0].schedule}) and cannot be ordered via Sahayak. {first_reason}"


def _build_status_readback(language: str, order: Order | None, pharmacy_name: str) -> str:
    if order is None:
        if language == "mr-IN":
            return "सध्या कोणतीही ऑर्डर नाही. कृपया 'माझी नेहमीची औषधे पाठवा' असे सांगा. (No active orders found.)"
        if language == "hi-IN":
            return "अभी कोई ऑर्डर नहीं है। कृपया 'मेरी नियमित दवाई भेजो' बोलें। (No active orders found.)"
        return "You have no orders yet. Tell me which medicine you need."

    status_label = order.status.value
    captain_hint = f" {order.delivery_captain} assigned." if order.delivery_captain else ""
    if language == "mr-IN":
        return (
            f"तुमच्या ऑर्डर ({order.order_number}) ची स्थिती: {status_label}. "
            f"फार्मसी: {pharmacy_name}. एकूण रक्कम: ₹{int(order.total_amount_inr)}.{captain_hint}"
        )
    if language == "hi-IN":
        return (
            f"आपके ऑर्डर ({order.order_number}) की स्थिति: {status_label}। "
            f"फार्मेसी: {pharmacy_name}। कुल राशि: ₹{int(order.total_amount_inr)}।{captain_hint}"
        )
    return (
        f"Order {order.order_number} at {pharmacy_name} is currently {status_label}. "
        f"Total ₹{int(order.total_amount_inr)} ({order.payment_method.value}).{captain_hint}"
    )


async def _generate_interactive_greeting(
    *,
    language: str,
    sarvam_key: str,
    openrouter_key: str,
) -> str:
    """Create a natural, non-templated opening greeting starting in English or requested Sarvam language."""
    lang_name = SARVAM_LANGUAGES.get(language, SARVAM_LANGUAGES["en-IN"])["name"]
    base_greeting = "Hello! I'm Sahayak, your care assistant. How can I help with your medicines or daily health today?"

    if openrouter_key:
        url = f"{settings.OPENROUTER_BASE_URL.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {openrouter_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://sahayak.local",
            "X-Title": "Sahayak Interactive Voice",
        }
        payload = {
            "model": settings.OPENROUTER_MODEL,
            "max_tokens": 75,
            "temperature": 0.4,
            "reasoning": {"effort": "none"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"You are Sahayak, a warm voice pharmacy & medicine assistant speaking in {lang_name} ({language}). "
                        "Give a short, natural, friendly opening greeting in 1-2 short sentences inviting the user to speak. "
                        "Do NOT mention 'Namaste', 'नमस्ते', or 'नमस्कार', do NOT mention any person's name, and do NOT mention Apollo or specific store names."
                    ),
                },
                {"role": "user", "content": "Call connected. Say hello and ask how you can help."},
            ],
        }
        try:
            async with _http_client(8.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
                if resp.is_success:
                    text = str(resp.json()["choices"][0]["message"].get("content") or "").strip()
                    if text:
                        return text
        except Exception:
            pass

    if language != "en-IN" and sarvam_key:
        return await translate_turn(base_greeting, "en-IN", language, sarvam_key)
    return base_greeting


async def handle_voice_greet(
    db: Session,
    *,
    session_id: str,
    elder_id: int,
    language: str,
) -> VoiceTurnOut:
    """Initiate an interactive two-sided call starting in English (or requested language) across all 11 Sarvam languages."""
    elder = users_controller.get_elder_or_404(db, elder_id)
    req_raw = (language or "").strip()
    lang = "en-IN" if req_raw.lower() in {"", "auto"} else normalize_language(req_raw or elder.preferred_language)
    api_key = _effective_sarvam_key()
    openrouter_key = _effective_openrouter_key()

    session = _get_or_create_call_session(db, session_id=session_id, elder_id=elder.id)
    session.active_language = lang
    greeting = await _generate_interactive_greeting(
        language=lang,
        sarvam_key=api_key,
        openrouter_key=openrouter_key,
    )

    _append_history(session, "assistant", greeting)
    db.commit()

    audio_b64: str | None = None
    if api_key:
        try:
            audio_b64 = await _sarvam_tts(api_key=api_key, text=greeting, language=lang)
        except Exception:
            audio_b64 = None

    return VoiceTurnOut(
        voice_mode="SARVAM_LIVE" if api_key else "FALLBACK_SIMULATION",
        brain_mode="OPENROUTER_LIVE" if openrouter_key else "BUILTIN_STATE_MACHINE",
        status=LIVE_STATUS if api_key else SIMULATION_STATUS,
        language=lang,
        transcript="",
        intent="GREETING",
        session_id=session_id,
        call_state=session.call_state,
        ui_action=None,
        hang_up=False,
        can_voice_place_order=False,
        requires_ui_confirmation=False,
        readback_text=greeting,
        tts_pace=settings.SARVAM_TTS_PACE,
        audio_base64=audio_b64,
    )


async def handle_voice_location(
    db: Session,
    *,
    session_id: str,
    elder_id: int,
    latitude: float | None,
    longitude: float | None,
    language: str,
) -> VoiceTurnOut:
    """Receive browser GPS coords during Step 4, reverse-geocode, and ask confirmation."""
    elder = users_controller.get_elder_or_404(db, elder_id)
    lang = normalize_language(language or elder.preferred_language)
    api_key = _effective_sarvam_key()
    openrouter_key = _effective_openrouter_key()

    session = _get_or_create_call_session(db, session_id=session_id, elder_id=elder.id)
    if session.call_state != STATE_4_LOCATION:
        raise HTTPException(409, "Location was not requested for this order.")
    session.latitude = latitude
    session.longitude = longitude

    fetched_address = await reverse_geocode_location(
        latitude=latitude,
        longitude=longitude,
        fallback_address=elder.address,
    )
    session.resolved_address = fetched_address
    session.call_state = STATE_4_LOCATION
    session.awaiting_address_confirm = True

    order_obj = (
        orders_controller.get_order_or_404(db, session.order_id)
        if session.order_id
        else orders_controller.get_active_draft_order(db, elder.id)
    )
    comparison = _compare_order_across_pharmacies(db, order_obj) if order_obj else None
    if not order_obj or order_obj.status != OrderStatus.DRAFT or not order_obj.items:
        raise HTTPException(409, "There is no order to confirm.")
    readback_text = _purchase_prompt(lang, fetched_address, order_obj, comparison, session.selected_pharmacy_id)
    _append_history(session, "assistant", readback_text)
    db.commit()

    audio_b64: str | None = None
    if api_key:
        try:
            audio_b64 = await _sarvam_tts(api_key=api_key, text=readback_text, language=lang)
        except Exception:
            audio_b64 = None

    voice_mode = "SARVAM_LIVE" if api_key else "FALLBACK_SIMULATION"
    mode_status = LIVE_STATUS if api_key else SIMULATION_STATUS
    brain_mode = "OPENROUTER_LIVE" if openrouter_key else "BUILTIN_STATE_MACHINE"

    db.add(
        VoiceTurnLog(
            elder_id=elder.id,
            order_id=order_obj.id if order_obj else None,
            session_id=session_id,
            language=lang,
            voice_mode=voice_mode,
            transcript=f"[GPS coords: {latitude}, {longitude}]",
            detected_intent="CONFIRM_ADDRESS",
            readback_text=readback_text,
        )
    )
    db.commit()

    return VoiceTurnOut(
        voice_mode=voice_mode,
        brain_mode=brain_mode,
        status=mode_status,
        language=lang,
        transcript=f"GPS ({latitude}, {longitude})",
        intent="CONFIRM_ADDRESS",
        session_id=session_id,
        call_state=STATE_4_LOCATION,
        ui_action="SHOW_ADDRESS_CONFIRM",
        tool_used="reverse_geocode_location",
        hang_up=False,
        can_voice_place_order=False,
        requires_ui_confirmation=True,
        readback_text=readback_text,
        tts_pace=settings.SARVAM_TTS_PACE,
        audio_base64=audio_b64,
        pharmacy_comparison=comparison,
        location_address=fetched_address,
        order=OrderOut.model_validate(order_obj) if order_obj else None,
    )


async def handle_voice_turn(
    db: Session,
    *,
    elder_id: int,
    language: str,
    transcript: str | None = None,
    session_id: str | None = None,
    audio_bytes: bytes | None = None,
    audio_filename: str | None = None,
    audio_content_type: str | None = None,
) -> VoiceTurnOut:
    """Process a voice turn across Sarvam STT/TTS, OpenRouter agentic tools, and 5-step call."""
    elder = users_controller.get_elder_or_404(db, elder_id)
    req_language = (language or "").strip()
    lang = normalize_language(req_language or elder.preferred_language)
    api_key = _effective_sarvam_key()
    openrouter_key = _effective_openrouter_key()

    voice_mode = "SARVAM_LIVE" if api_key else "FALLBACK_SIMULATION"
    mode_status = LIVE_STATUS if api_key else SIMULATION_STATUS
    brain_mode = "OPENROUTER_LIVE" if openrouter_key else "BUILTIN_STATE_MACHINE"
    resolved_transcript = (transcript or "").strip()
    stt_detected_lang: str | None = None

    if audio_bytes and not resolved_transcript:
        if api_key:
            try:
                keyterms = catalog_controller.get_medicine_keyterms(db)
                resolved_transcript, stt_detected_lang = await _sarvam_stt(
                    api_key=api_key,
                    audio_bytes=audio_bytes,
                    filename=audio_filename or "audio.webm",
                    content_type=audio_content_type or "audio/webm",
                    language=lang,
                    keyterms=keyterms,
                    auto_detect=True,
                )
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Sarvam STT request failed: {exc}",
                ) from exc

            if not resolved_transcript:
                retry_text = _pick_lang_text(
                    lang,
                    mr="क्षमस्व, आवाज स्पष्ट ऐकू आला नाही. कृपया पुन्हा एकदा सांगाल का?",
                    hi="माफ़ कीजिए, आवाज़ साफ नहीं आई। कृपया एक बार फिर से बोलेंगे?",
                    en="I didn't catch that clearly — could you please repeat once?",
                )
                return VoiceTurnOut(
                    voice_mode=voice_mode,
                    brain_mode=brain_mode,
                    status=mode_status,
                    language=lang,
                    transcript="",
                    intent="RETRY_LISTEN",
                    session_id=session_id,
                    call_state=STATE_IDLE,
                    can_voice_place_order=False,
                    requires_ui_confirmation=False,
                    readback_text=retry_text,
                    tts_pace=settings.SARVAM_TTS_PACE,
                )
        else:
            readback = (
                "Sarvam API key नसल्याने ऑडिओ ट्रान्स्क्रिप्शन सिम्युलेशन मोडमध्ये आहे. कृपया मजकूर किंवा ब्राउझर व्हॉइस वापरा."
                if lang == "mr-IN"
                else "Sarvam API key not set — please provide transcript text or use Browser Web Speech recognition."
            )
            db.add(
                VoiceTurnLog(
                    elder_id=elder.id,
                    order_id=None,
                    session_id=session_id,
                    language=lang,
                    voice_mode=voice_mode,
                    transcript="[audio uploaded without transcript in simulation mode]",
                    detected_intent="NEEDS_BROWSER_TRANSCRIPT",
                    readback_text=readback,
                )
            )
            db.commit()
            return VoiceTurnOut(
                voice_mode=voice_mode,
                brain_mode=brain_mode,
                status=mode_status,
                language=lang,
                transcript="",
                intent="NEEDS_BROWSER_TRANSCRIPT",
                session_id=session_id,
                call_state=STATE_IDLE,
                can_voice_place_order=False,
                requires_ui_confirmation=False,
                readback_text=readback,
                tts_pace=settings.SARVAM_TTS_PACE,
            )

    if not resolved_transcript:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'transcript' or non-empty speech audio must be provided.",
        )

    # Active 5-Step Agentic Call when session_id is provided
    if session_id:
        session = _get_or_create_call_session(db, session_id=session_id, elder_id=elder.id)
        # Skip extra /text-lid call when Sarvam STT already returned the detected audio language
        text_detected_lang = (
            _explicit_language_request(resolved_transcript)
            or _heuristic_script_language(resolved_transcript)
            or _has_transliterated_indic(resolved_transcript)
        )
        if not text_detected_lang and not stt_detected_lang:
            text_detected_lang = await _detect_text_language(resolved_transcript, api_key)

        spoken_language = _resolve_call_language(
            requested_language=req_language or elder.preferred_language,
            session=session,
            stt_detected_lang=stt_detected_lang,
            text_detected_lang=text_detected_lang,
            transcript=resolved_transcript,
        )
        session.active_language = spoken_language
        lang = spoken_language
        original = resolved_transcript

        pending_box = db.get(PendingBoxChange, session.session_id)
        result = None
        english_hint: str | None = original if _looks_mostly_english(original) else None

        # Pending single-medicine box confirmation or final address confirmation stays strictly deterministic
        if pending_box or session.call_state == STATE_4_LOCATION:
            tool_input = original
            if spoken_language != "en-IN" and api_key and not _looks_mostly_english(original):
                tool_input = await translate_turn(original, spoken_language, "en-IN", api_key)
                english_hint = tool_input
            result = workspace_turn(db, session, elder, tool_input, spoken_language)
            if result is None:
                result = _run_deterministic_step(
                    db,
                    session=session,
                    elder_id=elder.id,
                    elder_address=elder.address,
                    pharmacy_name=elder.trusted_pharmacy.name,
                    transcript=tool_input,
                    language=spoken_language,
                )
        else:
            # OpenRouter understands all 11 languages directly without extra pre-translation latency
            if openrouter_key:
                result = await _run_openrouter_agent(
                    db,
                    api_key=openrouter_key,
                    session=session,
                    elder_id=elder.id,
                    elder_address=elder.address,
                    pharmacy_name=elder.trusted_pharmacy.name,
                    transcript=original,
                    language=spoken_language,
                    english_transcript=english_hint,
                )

            if result is None:
                tool_input = original
                if spoken_language != "en-IN" and api_key and not _looks_mostly_english(original):
                    tool_input = await translate_turn(original, spoken_language, "en-IN", api_key)
                result = workspace_turn(db, session, elder, tool_input, "en-IN" if spoken_language != "en-IN" and api_key and not _looks_mostly_english(original) else spoken_language)
                if result is None and tool_input != original:
                    result = workspace_turn(db, session, elder, original, spoken_language)
                if result is None:
                    result = _run_deterministic_step(
                        db,
                        session=session,
                        elder_id=elder.id,
                        elder_address=elder.address,
                        pharmacy_name=elder.trusted_pharmacy.name,
                        transcript=tool_input,
                        language=spoken_language,
                    )

        if result.get("ui_action") == "SHOW_DRAFT" and result.get("order") and not result.get("comparison"):
            result["comparison"] = _compare_order_across_pharmacies(db, result["order"])

        explicit_switch = _explicit_language_request(original)
        if explicit_switch and result.get("intent") == "UNRECOGNIZED":
            lang_label = SARVAM_LANGUAGES[explicit_switch]["name"]
            result = {
                **result,
                "intent": "LANGUAGE_SWITCHED",
                "default_reply": f"Sure, I will speak with you in {lang_label} now. How can I help you today?",
            }

        readback_text = str(result["default_reply"])
        if spoken_language == "ta-IN" and not api_key:
            ta_intent = result["intent"]
            order = result.get("order")
            quotes = result.get("comparison")
            if ta_intent == "ORDER_LOCKED" and order:
                readback_text = f"ஆர்டர் {order.order_number} மருந்தகத்தின் சரிபார்ப்புக்கு அனுப்பப்பட்டது."
            elif result["ui_action"] == "TRIGGER_GPS":
                readback_text = "சேமித்த முகவரியைப் பயன்படுத்த ஆம் என்று சொல்லுங்கள்."
            elif result["ui_action"] == "SHOW_COMPARISON" and quotes:
                readback_text = f"குறைந்த விலை ரூபாய் {int(quotes.min_price_inr)}. அனுப்புங்கள் என்று சொல்லுங்கள்."
            elif result["ui_action"] == "SHOW_DRAFT" and order:
                names = ", ".join(i.medicine_name for i in order.items)
                readback_text = f"{names} சேர்க்கப்பட்டது. தொடருங்கள் என்று சொல்லுங்கள்."
            elif ta_intent == "UNRECOGNIZED":
                readback_text = "மருந்தின் பெயரை அல்லது எத்தனை மாத்திரை உள்ளது என்று சொல்லுங்கள்."
        elif spoken_language != "en-IN" and api_key and _looks_mostly_english(readback_text):
            readback_text = await translate_turn(readback_text, "en-IN", spoken_language, api_key)

        lang = spoken_language
        resolved_transcript = original
        _append_history(session, "user", resolved_transcript)
        _append_history(session, "assistant", readback_text)

        audio_b64: str | None = None
        if api_key:
            try:
                audio_b64 = await _sarvam_tts(api_key=api_key, text=readback_text, language=lang)
            except Exception:
                audio_b64 = None

        order_obj: Order | None = result["order"]
        db.add(
            VoiceTurnLog(
                elder_id=elder.id,
                order_id=order_obj.id if order_obj else None,
                session_id=session_id,
                language=lang,
                voice_mode=voice_mode,
                transcript=resolved_transcript,
                detected_intent=str(result["intent"]),
                readback_text=readback_text,
            )
        )
        db.commit()
        if result.get("intent") in {"BOX_UPDATED", "BOX_DEPLETED"} or result.get("ui_action") == "HIGHLIGHT_PILLBOX":
            await hub.publish("box.updated", {"elder_id": elder.id}, elder_id=elder.id)

        return VoiceTurnOut(
            voice_mode=voice_mode,
            brain_mode=brain_mode,
            status=mode_status,
            language=lang,
            transcript=resolved_transcript,
            intent=str(result["intent"]),
            session_id=session_id,
            call_state=str(result["call_state"]),
            ui_action=result["ui_action"],
            tool_used=result.get("tool_used"),
            search_query=result.get("search_query"),
            hang_up=bool(result.get("hang_up", False)),
            can_voice_place_order=False,
            requires_ui_confirmation=bool(order_obj and order_obj.status == OrderStatus.DRAFT),
            readback_text=readback_text,
            tts_pace=settings.SARVAM_TTS_PACE,
            audio_base64=audio_b64,
            matched_medicines=result.get("matched_medicines", []),
            blocked_items=result.get("blocked_items", []),
            pharmacy_comparison=result.get("comparison"),
            location_address=result.get("location_address"),
            delivery_captain=result.get("delivery_captain"),
            eta_minutes=result.get("eta_minutes") or (order_obj.eta_minutes if order_obj else None),
            order=OrderOut.model_validate(order_obj) if order_obj else None,
        )

    # Stateless single-turn mode (never places orders)
    intent = _detect_intent(resolved_transcript)
    blocked_notices: list[BlockedMedicineNotice] = []
    matched_names: list[str] = []
    order_obj = None
    requires_ui_confirmation = False
    ui_action: str | None = None

    if intent == "PILLBOX_CHECK":
        usual_rows = users_controller.get_elder_usual_medicines(db, elder.id)
        pill_summary = "; ".join(
            f"{u.medicine_name}: {u.remaining_tablets} left" for u in usual_rows
        )
        readback_text = f"Your home medicine box: {pill_summary}."
        ui_action = "HIGHLIGHT_PILLBOX"
    elif intent == "PURCHASE_HISTORY":
        usual_rows = users_controller.get_elder_usual_medicines(db, elder.id)
        days = usual_rows[0].last_purchased_days_ago if usual_rows else 14
        readback_text = f"Last purchase was {days} days ago at {elder.trusted_pharmacy.name}."
    elif intent == "CHECK_STATUS":
        order_obj = orders_controller.get_latest_elder_order(db, elder.id)
        readback_text = _build_status_readback(lang, order_obj, elder.trusted_pharmacy.name)
        requires_ui_confirmation = bool(
            order_obj and order_obj.status in {OrderStatus.DRAFT, OrderStatus.CHANGES_PROPOSED}
        )
    elif intent == "CONFIRM_REQUIRES_SCREEN":
        order_obj = orders_controller.get_active_draft_order(db, elder.id)
        orders_controller.record_audit_log(
            db,
            order_id=order_obj.id if order_obj else None,
            actor_type="VOICE_ADAPTER",
            actor_id=str(elder.id),
            action="VOICE_CONFIRM_BLOCKED",
            from_state=order_obj.status if order_obj else None,
            to_state=order_obj.status if order_obj else None,
            details={"transcript": resolved_transcript},
        )
        db.commit()
        requires_ui_confirmation = order_obj is not None
        if lang == "mr-IN":
            readback_text = (
                "सुरक्षेसाठी व्हॉइसवरून ऑर्डर पक्की करता येत नाही. कृपया स्क्रीनवरील 'Confirm Order' बटण दाबा."
            )
        elif lang == "hi-IN":
            readback_text = (
                "सुरक्षा के लिए आवाज़ से ऑर्डर पक्का नहीं हो सकता। कृपया स्क्रीन पर 'Confirm Order' बटन दबाएं।"
            )
        else:
            readback_text = (
                "For safety, voice cannot place an order. Your items remain in DRAFT — "
                "please tap the 'Confirm Order' button on screen."
            )
    elif intent == "ORDER_USUAL":
        usual_rows = users_controller.get_elder_usual_medicines(db, elder.id)
        meds_list = [catalog_controller.get_medicine_or_404(db, u.medicine_code) for u in usual_rows]
        usual_qty = {u.medicine_code: u.default_quantity for u in usual_rows}
        order_obj, matched_names, blocked_notices = _add_matched_medicines_to_draft(
            db,
            elder_id=elder.id,
            matched_meds=meds_list,
            language=lang,
            transcript=resolved_transcript,
            replace_items=True,
            usual_quantities=usual_qty,
        )
        if order_obj is not None:
            requires_ui_confirmation = True
            readback_text = _build_draft_readback(
                language=lang,
                order=order_obj,
                blocked_items=blocked_notices,
                pharmacy_name=elder.trusted_pharmacy.name,
            )
        else:
            readback_text = "No usual medicines could be added to draft."
    else:
        matched_meds = catalog_controller.match_medicines_in_text(db, resolved_transcript)
        if not matched_meds:
            intent = "UNRECOGNIZED"
            readback_text = _pick_lang_text(
                lang,
                mr="मला औषधाचे नाव समजले नाही. कृपया औषधाचे नाव पुन्हा सांगा.",
                hi="मुझे दवाई का नाम समझ नहीं आया। कृपया दवाई का नाम फिर से बताएं।",
                en="I couldn't catch a medicine name in that message. Tell me which medicine or check you need.",
            )
            if lang not in {"en-IN", "hi-IN", "mr-IN"} and api_key and _looks_mostly_english(readback_text):
                readback_text = await translate_turn(readback_text, "en-IN", lang, api_key)
        else:
            order_obj, matched_names, blocked_notices = _add_matched_medicines_to_draft(
                db,
                elder_id=elder.id,
                matched_meds=matched_meds,
                language=lang,
                transcript=resolved_transcript,
                replace_items=False,
            )
            if order_obj is not None:
                requires_ui_confirmation = True
                readback_text = _build_draft_readback(
                    language=lang,
                    order=order_obj,
                    blocked_items=blocked_notices,
                    pharmacy_name=elder.trusted_pharmacy.name,
                )
            else:
                intent = "BLOCKED_SCHEDULE_X"
                readback_text = _build_blocked_only_readback(lang, blocked_notices)

    audio_b64 = None
    if api_key:
        try:
            audio_b64 = await _sarvam_tts(api_key=api_key, text=readback_text, language=lang)
        except Exception:
            audio_b64 = None

    db.add(
        VoiceTurnLog(
            elder_id=elder.id,
            order_id=order_obj.id if order_obj else None,
            language=lang,
            voice_mode=voice_mode,
            transcript=resolved_transcript,
            detected_intent=intent,
            readback_text=readback_text,
        )
    )
    db.commit()

    return VoiceTurnOut(
        voice_mode=voice_mode,
        brain_mode=brain_mode,
        status=mode_status,
        language=lang,
        transcript=resolved_transcript,
        intent=intent,
        ui_action=ui_action,
        hang_up=False,
        can_voice_place_order=False,
        requires_ui_confirmation=requires_ui_confirmation,
        readback_text=readback_text,
        tts_pace=settings.SARVAM_TTS_PACE,
        audio_base64=audio_b64,
        matched_medicines=matched_names,
        blocked_items=blocked_notices,
        order=OrderOut.model_validate(order_obj) if order_obj else None,
    )
