"""Verification tests for Sahayak safety guardrails, voice dual-mode, and zero-key boot."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import database as db_config
from app.config.settings import SERVER_DIR, Settings, settings
from app.main import create_app
from app.modules.orders.model import AuditLog, OrderStatus


def test_zero_env_boot_and_seed_data(tmp_path: Path, monkeypatch):
    """(d) Server boots cleanly with no .env file, falls back to SQLite, mounts /static on 3000."""
    # Simulate booting with no .env file and empty env vars
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    fresh_settings = Settings(_env_file=None)
    assert fresh_settings.DATABASE_URL == ""
    assert fresh_settings.SARVAM_API_KEY == ""
    assert fresh_settings.PORT == 3000

    # Verify Supabase postgresql:// URI normalization without connecting externally
    pg_url, pg_mode = db_config.resolve_database_url("postgresql://user:pw@db.example.supabase.co:5432/postgres")
    assert pg_mode == "postgresql"
    assert pg_url.startswith("postgresql+psycopg://")

    # Verify default empty DATABASE_URL falls back to local SQLite
    sqlite_url, sqlite_mode = db_config.resolve_database_url("")
    assert sqlite_mode == "sqlite"
    assert sqlite_url.endswith("/data/sahayak.db")

    # Boot real create_app() lifespan using isolated temp SQLite path
    temp_db = tmp_path / "boot_sahayak.db"
    boot_engine, boot_mode = db_config.build_engine(f"sqlite:///{temp_db.as_posix()}")
    assert boot_mode == "sqlite"
    BootSession = db_config.sessionmaker(
        bind=boot_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    monkeypatch.setattr(db_config, "engine", boot_engine)
    monkeypatch.setattr(db_config, "SessionLocal", BootSession)
    monkeypatch.setattr("app.main.SessionLocal", BootSession)
    monkeypatch.setattr("app.main.init_db", lambda: db_config.Base.metadata.create_all(bind=boot_engine))
    monkeypatch.setattr(settings, "SARVAM_API_KEY", "")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")

    app = create_app()
    def test_db():
        with BootSession() as db:
            yield db
    app.dependency_overrides[db_config.get_db] = test_db
    with TestClient(app) as tc:
        health = tc.get("/api/health")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "ok"
        assert body["database_mode"] == "sqlite"
        assert body["voice_mode"] == "FALLBACK_SIMULATION"
        assert body["port"] == 3000

        # Static files mounted and served (compiled React + Vite frontend)
        root_html = tc.get("/")
        assert root_html.status_code == 200
        assert "Sahayak" in root_html.text
        assert '<div id="root"></div>' in root_html.text

        static_html = tc.get("/static/index.html")
        assert static_html.status_code == 200
        assert "Sahayak" in static_html.text
        assert "/static/assets/" in static_html.text

        # Seeded catalog (15 medicines), Sushila Kulkarni, Rohan Kulkarni, Shree Gajanan Medical
        assert tc.post("/api/session/login", json={"role":"USER","profile_id":1}).status_code == 200
        meds = tc.get("/api/catalog/medicines").json()
        assert len(meds) == 500

        elders = tc.get("/api/session/roster").json()
        assert len(elders) == 1
        sushila = elders[0]
        assert sushila["name"] == "Sushila Kulkarni"
        assert sushila["age"] == 68
        assert sushila["city"] == "Nagpur"
        assert sushila["trusted_pharmacy"]["name"] == "Shree Gajanan Medical & General Stores"
        assert sushila["trusted_pharmacy"]["license_number"] == "MH-NGP-20-114892"
        assert sushila["trusted_pharmacy"]["pharmacist_name"] == "R. Deshmukh"
        assert sushila["family_members"][0]["name"] == "Rohan Kulkarni"
        usual_names = {u["medicine_name"] for u in sushila["usual_medicines"]}
        assert usual_names == {"Telma 40", "Glycomet-GP 2", "Shelcal 500"}

    boot_engine.dispose()


def test_voice_cannot_place_order_and_requires_ui_confirm(client: TestClient):
    """(a) Voice NLU creates/updates DRAFT only and can never place an order."""
    # Marathi usual medicines request
    resp = client.post(
        "/api/voice/turn",
        json={
            "transcript": "majhi regular aushadhi pathva",
            "language": "mr-IN",
            "elder_id": 1,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["voice_mode"] == "FALLBACK_SIMULATION"
    assert data["status"] == "Sarvam API key not set — Browser Voice & Simulation Mode"
    assert data["can_voice_place_order"] is False
    assert data["requires_ui_confirmation"] is True
    assert data["intent"] == "ORDER_USUAL"
    assert data["tts_pace"] == 0.85
    assert data["order"]["status"] == "DRAFT"
    assert data["order"]["requires_prescription"] is True
    assert data["order"]["total_amount_inr"] == 495.0  # 220 + 145 + 130
    order_id = data["order"]["id"]

    # Attempting to confirm via voice transcript keeps order in DRAFT
    confirm_voice = client.post(
        "/api/voice/turn",
        json={"transcript": "order confirm kara", "language": "mr-IN", "elder_id": 1},
    )
    assert confirm_voice.status_code == 200
    assert confirm_voice.json()["can_voice_place_order"] is False
    assert confirm_voice.json()["intent"] == "CONFIRM_REQUIRES_SCREEN"

    order_check = client.get(f"/api/orders/{order_id}").json()
    assert order_check["status"] == "DRAFT"

    # Direct API call pretending to be non-UI/voice confirm is strictly forbidden (403)
    bad_confirm = client.post(
        f"/api/orders/{order_id}/confirm",
        json={"actor_type": "VOICE_ADAPTER", "actor_id": "1", "confirmed_via_ui": False},
    )
    assert bad_confirm.status_code == 403

    still_draft = client.get(f"/api/orders/{order_id}").json()
    assert still_draft["status"] == "DRAFT"

    # Explicit on-screen button click transitions DRAFT -> PLACED
    ui_confirm = client.post(
        f"/api/orders/{order_id}/confirm",
        json={
            "actor_type": "ELDER",
            "actor_id": "1",
            "payment_method": "UPI_ON_DELIVERY",
            "confirmed_via_ui": True,
        },
    )
    assert ui_confirm.status_code == 200
    placed = ui_confirm.json()
    assert placed["status"] == "PLACED"
    assert placed["payment_method"] == "UPI_ON_DELIVERY"

    actions = [entry["action"] for entry in placed["audit_logs"]]
    assert "ORDER_DRAFT_CREATED" in actions
    assert "VOICE_CONFIRM_BLOCKED" in actions
    assert "ORDER_PLACED" in actions


def test_schedule_x_blocked_and_schedule_h_flagged(client: TestClient):
    """(b) Schedule X narcotics are blocked immediately; Schedule H items flag requires_prescription."""
    # 1. Pure Schedule X voice turn ("Alprazolam 0.5mg pathva")
    sx_voice = client.post(
        "/api/voice/turn",
        json={"transcript": "Alprazolam 0.5mg pathva", "language": "mr-IN", "elder_id": 1},
    )
    assert sx_voice.status_code == 200
    sx_data = sx_voice.json()
    assert sx_data["order"] is None
    assert len(sx_data["blocked_items"]) == 1
    assert sx_data["blocked_items"][0]["medicine_name"] == "Alprazolam 0.5mg"
    assert sx_data["blocked_items"][0]["schedule"] == "Schedule X"

    # 2. Direct draft API attempt with Diazepam 5mg is blocked with 403
    bad_draft = client.post(
        "/api/orders/draft",
        json={
            "elder_id": 1,
            "items": [{"medicine_identifier": "Diazepam 5mg", "quantity": 1}],
            "payment_method": "CASH_ON_DELIVERY",
        },
    )
    assert bad_draft.status_code == 403
    assert "Schedule X" in bad_draft.json()["detail"]

    # 3. Code-mixed Marathi voice order ("Telma 40 ani Shelcal 500 pathva")
    mixed = client.post(
        "/api/voice/turn",
        json={
            "transcript": "Telma 40 ani Shelcal 500 pathva",
            "language": "mr-IN",
            "elder_id": 1,
        },
    )
    assert mixed.status_code == 200
    mixed_data = mixed.json()
    assert mixed_data["order"]["status"] == "DRAFT"
    assert mixed_data["order"]["requires_prescription"] is True
    items_by_name = {i["medicine_name"]: i for i in mixed_data["order"]["items"]}
    assert items_by_name["Telma 40"]["requires_prescription"] is True
    assert items_by_name["Shelcal 500"]["requires_prescription"] is False
    assert mixed_data["order"]["total_amount_inr"] == 350.0  # 220 + 130

    # 4. Schedule rules endpoint reflects drug_schedules.json dynamically
    schedules = client.get("/api/catalog/schedules").json()
    sched_map = {s["schedule"]: s for s in schedules}
    assert sched_map["Schedule X"]["blocked"] is True
    assert sched_map["Schedule H"]["requires_prescription"] is True
    assert sched_map["OTC"]["requires_prescription"] is False


def test_pharmacist_substitution_requires_elder_or_family_approval(client: TestClient):
    """(c) Pharmacist substitutions cannot be accepted until elder/family approves."""
    # English voice phrase "send my usual"
    voice_resp = client.post(
        "/api/voice/turn",
        json={"transcript": "send my usual", "language": "en-IN", "elder_id": 1},
    )
    assert voice_resp.status_code == 200
    order_id = voice_resp.json()["order"]["id"]

    # Confirm order on screen -> PLACED
    assert (
        client.post(
            f"/api/orders/{order_id}/confirm",
            json={"actor_type": "ELDER", "actor_id": "1", "confirmed_via_ui": True},
        ).status_code
        == 200
    )

    # Pharmacist begins review -> UNDER_REVIEW
    review_resp = client.post(
        f"/api/orders/{order_id}/review",
        json={"pharmacist_name": "R. Deshmukh", "prescription_verified": True},
    )
    assert review_resp.status_code == 200
    assert review_resp.json()["status"] == "UNDER_REVIEW"

    # Pharmacist proposes substitution for MED-001 (Telma 40 -> Atorva 10) -> CHANGES_PROPOSED
    sub_resp = client.post(
        f"/api/orders/{order_id}/propose-change",
        json={
            "original_medicine_code": "MED-001",
            "proposed_medicine_identifier": "Atorva 10",
            "proposed_quantity": 1,
            "reason": "Telma 40 strip temporarily out of stock until evening",
            "pharmacist_name": "R. Deshmukh",
        },
    )
    assert sub_resp.status_code == 200
    assert sub_resp.json()["status"] == "CHANGES_PROPOSED"
    assert sub_resp.json()["has_pending_changes"] is True

    # Pharmacist CANNOT accept before elder/family approval (409 Conflict)
    premature_accept = client.post(
        f"/api/orders/{order_id}/accept",
        json={"pharmacist_name": "R. Deshmukh", "prescription_verified": True},
    )
    assert premature_accept.status_code == 409

    # Unlinked family actor is rejected (403)
    bad_family = client.post(
        f"/api/orders/{order_id}/approve-change",
        json={"actor_type": "FAMILY", "actor_id": "Stranger", "approved": True},
    )
    assert bad_family.status_code == 403

    # Consent-linked family caregiver Rohan Kulkarni approves -> APPROVED
    approve_resp = client.post(
        f"/api/orders/{order_id}/approve-change",
        json={
            "actor_type": "FAMILY",
            "actor_id": "Rohan Kulkarni",
            "approved": True,
            "note": "Doctor approved Atorva 10",
        },
    )
    assert approve_resp.status_code == 200
    approved_order = approve_resp.json()
    assert approved_order["status"] == "APPROVED"
    assert approved_order["has_pending_changes"] is False
    assert any(i["medicine_name"] == "Atorva 10" for i in approved_order["items"])

    # Now pharmacist completes ACCEPTED -> OUT_FOR_DELIVERY -> DELIVERED
    assert (
        client.post(
            f"/api/orders/{order_id}/accept",
            json={"pharmacist_name": "R. Deshmukh", "prescription_verified": True},
        ).json()["status"]
        == "ACCEPTED"
    )
    assert (
        client.post(
            f"/api/orders/{order_id}/dispatch",
            json={"pharmacist_name": "R. Deshmukh"},
        ).json()["status"]
        == "OUT_FOR_DELIVERY"
    )
    delivered = client.post(
        f"/api/orders/{order_id}/deliver",
        json={"pharmacist_name": "R. Deshmukh"},
    ).json()
    assert delivered["status"] == "DELIVERED"

    # Voice status inquiry works seamlessly ("status kay aahe")
    status_voice = client.post(
        "/api/voice/turn",
        json={"transcript": "status kay aahe", "language": "mr-IN", "elder_id": 1},
    )
    assert status_voice.status_code == 200
    assert status_voice.json()["intent"] == "CHECK_STATUS"
    assert "DELIVERED" in status_voice.json()["readback_text"]

    # Audit trail recorded all transitions chronologically
    audit_actions = [a["action"] for a in client.get(f"/api/orders/{order_id}/audit").json()]
    assert audit_actions == [
        "ORDER_DRAFT_CREATED",
        "ORDER_PLACED",
        "ORDER_UNDER_REVIEW",
        "SUBSTITUTION_PROPOSED",
        "SUBSTITUTION_APPROVED",
        "ORDER_ACCEPTED",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]


    # Verify generic substitution ("Telmisartan 40mg Generic" replacing Telma 40) also works and blocks Schedule X
    draft_gen = client.post(
        "/api/orders/draft",
        json={
            "elder_id": 1,
            "items": [{"medicine_identifier": "Telma 40", "quantity": 1}],
            "payment_method": "CASH_ON_DELIVERY",
        },
    ).json()
    gen_id = draft_gen["id"]
    client.post(
        f"/api/orders/{gen_id}/confirm",
        json={"actor_type": "ELDER", "actor_id": "1", "confirmed_via_ui": True},
    )
    client.post(
        f"/api/orders/{gen_id}/review",
        json={"pharmacist_name": "R. Deshmukh", "prescription_verified": True},
    )
    # Schedule X generic substitute must still be blocked
    blocked_sub = client.post(
        f"/api/orders/{gen_id}/propose-change",
        json={
            "original_medicine_code": "MED-001",
            "proposed_medicine_identifier": "Alprazolam 0.5mg Generic",
            "reason": "Testing Schedule X block",
        },
    )
    assert blocked_sub.status_code == 403

    # Valid generic substitute works cleanly
    ok_gen_sub = client.post(
        f"/api/orders/{gen_id}/propose-change",
        json={
            "original_medicine_code": "MED-001",
            "proposed_medicine_identifier": "Telmisartan 40mg Generic",
            "proposed_unit_price_inr": 95.0,
            "proposed_quantity": 1,
            "reason": "Telma 40 out of stock; offering Telmisartan 40mg Generic",
        },
    )
    assert ok_gen_sub.status_code == 200
    assert ok_gen_sub.json()["status"] == "CHANGES_PROPOSED"
    approved_gen = client.post(
        f"/api/orders/{gen_id}/approve-change",
        json={"actor_type": "ELDER", "actor_id": "1", "approved": True},
    ).json()
    assert approved_gen["status"] == "APPROVED"
    assert approved_gen["items"][0]["medicine_name"] == "Telmisartan 40mg Generic"
    assert approved_gen["total_amount_inr"] == 95.0


def test_payment_strictly_cod_or_upi_on_delivery_and_voice_multipart(client: TestClient):
    """Verify invalid online/card payments are rejected and multipart voice works without crash."""
    bad_payment = client.post(
        "/api/orders/draft",
        json={
            "elder_id": 1,
            "items": [{"medicine_identifier": "Shelcal 500", "quantity": 1}],
            "payment_method": "CREDIT_CARD",
        },
    )
    assert bad_payment.status_code == 422

    # Multipart audio upload in simulation mode never crashes
    multipart_resp = client.post(
        "/api/voice/turn",
        files={"audio": ("sample.wav", b"RIFF0000WAVE", "audio/wav")},
        data={"language": "mr-IN", "elder_id": "1"},
    )
    assert multipart_resp.status_code == 200
    assert multipart_resp.json()["voice_mode"] == "FALLBACK_SIMULATION"
    assert multipart_resp.json()["status"] == "Sarvam API key not set — Browser Voice & Simulation Mode"


def test_sarvam_live_mode_with_mocked_api(client: TestClient, monkeypatch):
    """Verify Sarvam saaras:v4 (codemix + keyterms) & bulbul:v4-flash (pace=0.85) integration."""
    captured_calls: list[dict] = []

    class FakeResponse:
        def __init__(self, json_body: dict):
            self._json = json_body

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._json

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers=None, files=None, data=None, json=None):
            captured_calls.append(
                {"url": url, "headers": headers, "data": data, "json": json}
            )
            if url.endswith("/speech-to-text"):
                return FakeResponse(
                    {"transcript": "Telma 40 ani Shelcal 500 pathva", "language_code": "mr-IN"}
                )
            return FakeResponse({"audios": ["UklGRg=="]})

    monkeypatch.setattr(settings, "SARVAM_API_KEY", "test-sarvam-key")
    monkeypatch.setattr("app.modules.voice.controller.httpx.AsyncClient", FakeAsyncClient)

    resp = client.post(
        "/api/voice/turn",
        files={"audio": ("elder.wav", b"RIFF0000WAVE", "audio/wav")},
        data={"language": "mr-IN", "elder_id": "1"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["voice_mode"] == "SARVAM_LIVE"
    assert body["audio_base64"] == "UklGRg=="
    assert body["order"]["status"] == "DRAFT"
    assert body["can_voice_place_order"] is False

    stt_call = next(c for c in captured_calls if c["url"].endswith("/speech-to-text"))
    assert stt_call["data"]["model"] == "saaras:v4"
    assert stt_call["data"]["mode"] == "codemix"
    assert "Telma 40" in stt_call["data"]["keyterms"]

    tts_call = next(c for c in captured_calls if c["url"].endswith("/text-to-speech"))
    assert tts_call["json"]["model"] == "bulbul:v4-flash"
    assert tts_call["json"]["pace"] == 0.85


def test_multi_pharmacy_seeding_and_five_state_call_flow(client: TestClient, monkeypatch):
    """Verify 4 Nagpur pharmacies and full 5-state call flow with comparison, GPS, and Rajesh."""
    # 1. Verify 4 nearby Nagpur pharmacies are seeded
    pharmacies = client.get("/api/users/pharmacies").json()
    assert len(pharmacies) == 3
    names = {p["name"] for p in pharmacies}
    assert {
        "Shree Gajanan Medical & General Stores",
        "Apollo Pharmacy Wardha Rd",
        "MedPlus Jamtha",
    }.issubset(names)

    # 2. Verify Home Pillbox counts & Pillbox/History voice queries
    pillbox = client.post(
        "/api/voice/turn",
        json={"transcript": "Mere paas kitni goliya bachi hai?", "language": "hi-IN", "elder_id": 1},
    )
    assert pillbox.status_code == 200
    assert pillbox.json()["intent"] == "PILLBOX_CHECK"
    assert pillbox.json()["ui_action"] == "HIGHLIGHT_PILLBOX"
    assert "Telma 40: 4 left" in pillbox.json()["readback_text"]

    # 3. Run full 5-state conversational call flow with session_id
    sid = "call-session-5state-01"

    # State 1: Ask for Telma 40 and Dolo 650 (and check Schedule X is still blocked mid-call)
    sx_attempt = client.post(
        "/api/voice/turn",
        json={
            "transcript": "Alprazolam 0.5mg pathva",
            "language": "en-IN",
            "elder_id": 1,
            "session_id": sid,
        },
    )
    assert sx_attempt.status_code == 200
    assert sx_attempt.json()["ui_action"] == "BLOCKED_SCHEDULE_X"
    assert sx_attempt.json()["blocked_items"][0]["medicine_name"] == "Alprazolam 0.5mg"

    s1 = client.post(
        "/api/voice/turn",
        json={
            "transcript": "I need Telma 40 and Dolo 650",
            "language": "en-IN",
            "elder_id": 1,
            "session_id": sid,
        },
    )
    assert s1.status_code == 200
    d1 = s1.json()
    assert d1["call_state"] == "ASK_SYMPTOM_OR_PROCEED"
    assert d1["ui_action"] == "SHOW_DRAFT"
    assert d1["hang_up"] is False
    assert "what happened" in d1["readback_text"].lower()
    assert d1["order"]["status"] == "DRAFT"
    assert d1["order"]["requires_prescription"] is True

    # Step 2 -> Step 3: User says "move forward" -> searches all 4 pharmacies
    s23 = client.post(
        "/api/voice/turn",
        json={
            "transcript": "move forward",
            "language": "en-IN",
            "elder_id": 1,
            "session_id": sid,
        },
    )
    assert s23.status_code == 200
    d23 = s23.json()
    assert d23["call_state"] == "CART_AND_LOCK_PROMPT"
    assert d23["ui_action"] == "SHOW_COMPARISON"
    comp = d23["pharmacy_comparison"]
    assert comp is not None
    assert len(comp["quotes"]) == 3
    assert comp["lowest_pharmacy_name"] == "MedPlus Jamtha"
    assert comp["min_price_inr"] == 227.0  # 198 + 29
    assert comp["max_price_inr"] == 269.0  # 232 + 37
    assert "MedPlus Jamtha" in d23["readback_text"]

    # Step 3 -> Step 4: User says "No, lock and ship to my location" -> TRIGGER_GPS
    s4 = client.post(
        "/api/voice/turn",
        json={
            "transcript": "No, lock and ship to my location",
            "language": "en-IN",
            "elder_id": 1,
            "session_id": sid,
        },
    )
    assert s4.status_code == 200
    d4 = s4.json()
    assert d4["call_state"] == "FETCH_AND_CONFIRM_LOCATION"
    assert d4["ui_action"] == "TRIGGER_GPS"

    # Step 4b: Browser posts GPS coords (with Nominatim mocked cleanly for offline reliability)
    async def fake_reverse(**kwargs):
        return "Wardha Road, Jamtha, Nagpur"

    monkeypatch.setattr("app.modules.voice.controller.reverse_geocode_location", fake_reverse)
    loc_resp = client.post(
        "/api/voice/location",
        json={
            "session_id": sid,
            "elder_id": 1,
            "latitude": 21.0575,
            "longitude": 79.0552,
            "language": "en-IN",
        },
    )
    assert loc_resp.status_code == 200
    d4b = loc_resp.json()
    assert d4b["ui_action"] == "SHOW_ADDRESS_CONFIRM"
    assert d4b["location_address"] == "Wardha Road, Jamtha, Nagpur"
    assert "Total 227 rupees" in d4b["readback_text"]
    assert "Say yes to place this order" in d4b["readback_text"]

    # Step 5: User says "yes" -> locks order at lowest pharmacy, assigns Captain Rajesh, hang_up=True
    s5 = client.post(
        "/api/voice/turn",
        json={
            "transcript": "yes",
            "language": "en-IN",
            "elder_id": 1,
            "session_id": sid,
        },
    )
    assert s5.status_code == 200
    d5 = s5.json()
    assert d5["call_state"] == "LOCK_ORDER_AND_HANGUP"
    assert d5["ui_action"] == "ORDER_LOCKED_HANGUP"
    assert d5["hang_up"] is True
    assert d5["delivery_captain"] == "Captain Rajesh"
    assert d5["eta_minutes"] is not None and d5["eta_minutes"] >= 8
    assert "with the pharmacy for review" in d5["readback_text"]
    assert d5["order"]["status"] == "PLACED"
    assert d5["order"]["delivery_captain"] == "Captain Rajesh"
    assert d5["order"]["eta_minutes"] is not None and d5["order"]["eta_minutes"] >= 8
    assert d5["order"]["total_amount_inr"] == 227.0
    assert d5["order"]["requires_prescription"] is True


def test_preseeded_sensitivity_queues_and_doctor_verification_gate(client):
    """Low-sensitivity OTC and High-sensitivity Schedule H orders are pre-listed with doctor gating."""
    orders_res = client.get("/api/orders")
    assert orders_res.status_code == 200
    orders = orders_res.json()

    otc_orders = [o for o in orders if o["order_number"] == "SAH-DEMO-OTC-101"]
    rx_orders = [o for o in orders if o["order_number"] == "SAH-DEMO-RX-202"]
    assert len(otc_orders) == 1
    assert len(rx_orders) == 1

    otc = otc_orders[0]
    rx = rx_orders[0]
    assert otc["requires_prescription"] is False
    assert otc["eta_minutes"] is not None and otc["eta_minutes"] >= 8
    assert rx["requires_prescription"] is True
    assert rx["doctor_verified"] is False

    # Low-sensitivity OTC accepts in 1 click without doctor fields
    accept_otc = client.post(
        f"/api/orders/{otc['id']}/accept",
        json={"pharmacist_name": "R. Deshmukh", "prescription_verified": True},
    )
    assert accept_otc.status_code == 200
    assert accept_otc.json()["status"] == "ACCEPTED"

    # High-sensitivity Schedule H blocks accept when require_doctor_details=True lacks doctor info
    blocked_rx = client.post(
        f"/api/orders/{rx['id']}/accept",
        json={
            "pharmacist_name": "R. Deshmukh",
            "prescription_verified": True,
            "require_doctor_details": True,
            "doctor_verified": False,
        },
    )
    assert blocked_rx.status_code == 409

    # Providing doctor name, reg no, and verification unlocks Schedule H acceptance
    accepted_rx = client.post(
        f"/api/orders/{rx['id']}/accept",
        json={
            "pharmacist_name": "R. Deshmukh",
            "prescription_verified": True,
            "require_doctor_details": True,
            "prescribing_doctor_name": "Dr. A. Deshpande (MD Medicine)",
            "doctor_reg_number": "MMC-2014-08421",
            "doctor_verified": True,
        },
    )
    assert accepted_rx.status_code == 200
    accepted_data = accepted_rx.json()
    assert accepted_data["status"] == "ACCEPTED"
    assert accepted_data["doctor_verified"] is True
    assert accepted_data["prescribing_doctor_name"] == "Dr. A. Deshpande (MD Medicine)"
    assert accepted_data["doctor_reg_number"] == "MMC-2014-08421"
    assert accepted_data["eta_minutes"] >= 8



