"""Comprehensive end-to-end tests covering paracetamol search, daily intake stock decrement,
GET/POST/PUT/PATCH/DELETE REST endpoints, and interactive 11-language Sarvam shifting.
"""

from fastapi.testclient import TestClient

from app.config.settings import settings
from app.main import app
from app.modules.voice.controller import SARVAM_LANGUAGES, normalize_language


def test_paracetamol_catalog_search_comparison_and_voice_match(client: TestClient):
    """Searching 'paracetamol' or 'acetaminophen' resolves Indian MED-* items and compares prices."""
    assert client.post("/api/session/login", json={"role": "USER", "profile_id": 1}).status_code == 200
    resp = client.get("/api/catalog/medicines?q=paracetamol&include_blocked=false")
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert len(items) >= 2
    codes = [item["code"] for item in items[:5]]
    assert "MED-004" in codes  # Dolo 650 (Paracetamol 650mg)
    assert items[0]["code"].startswith("MED-")

    synonym_resp = client.get("/api/catalog/medicines?q=acetaminophen&include_blocked=false")
    assert synonym_resp.status_code == 200
    assert any(item["code"] == "MED-004" for item in synonym_resp.json()[:5])

    compare_resp = client.get("/api/catalog/compare?codes=MED-004")
    assert compare_resp.status_code == 200, compare_resp.text
    cmp_body = compare_resp.json()
    assert len(cmp_body["quotes"]) >= 3
    assert cmp_body["min_price_inr"] > 0

    voice_resp = client.post(
        "/api/voice/turn",
        json={
            "transcript": "I need paracetamol",
            "elder_id": 1,
            "session_id": "paracetamol-voice-test",
            "language": "en-IN",
        },
    )
    assert voice_resp.status_code == 200, voice_resp.text
    body = voice_resp.json()
    assert body["order"]["status"] == "DRAFT"
    assert any("Paracetamol" in item["medicine_name"] or "Dolo" in item["medicine_name"] for item in body["order"]["items"])


def test_taken_medicine_today_and_rest_verbs_update_stock(client: TestClient):
    """Saying 'I have taken medicine today' and calling PUT/PATCH intake decrements customer tablet counts."""
    assert client.post("/api/session/login", json={"role": "USER", "profile_id": 1}).status_code == 200
    before = client.get("/api/users/elders/1").json()
    initial_by_code = {m["medicine_code"]: m["remaining_tablets"] for m in before["usual_medicines"]}
    assert initial_by_code["MED-001"] == 4
    assert initial_by_code["MED-002"] == 2
    assert initial_by_code["MED-003"] == 12

    # 1. Voice: "I have taken medicine today"
    intake_turn = client.post(
        "/api/voice/turn",
        json={
            "transcript": "I have taken medicine today",
            "elder_id": 1,
            "session_id": "daily-intake-session",
            "language": "en-IN",
        },
    )
    assert intake_turn.status_code == 200, intake_turn.text
    intake_data = intake_turn.json()
    assert intake_data["intent"] == "BOX_UPDATED"
    assert intake_data["ui_action"] == "HIGHLIGHT_PILLBOX"

    after_voice = client.get("/api/users/elders/1").json()
    after_by_code = {m["medicine_code"]: m["remaining_tablets"] for m in after_voice["usual_medicines"]}
    assert after_by_code["MED-001"] == initial_by_code["MED-001"] - 1
    assert after_by_code["MED-002"] == initial_by_code["MED-002"] - 1
    assert after_by_code["MED-003"] == initial_by_code["MED-003"] - 1

    # 2. Voice specific drug today: "I took Telma 40 today"
    telma_today = client.post(
        "/api/voice/turn",
        json={
            "transcript": "I took Telma 40 today",
            "elder_id": 1,
            "session_id": "daily-intake-session",
            "language": "en-IN",
        },
    )
    assert telma_today.status_code == 200
    assert telma_today.json()["intent"] == "BOX_UPDATED"

    after_telma = {
        m["medicine_code"]: m["remaining_tablets"]
        for m in client.get("/api/users/elders/1").json()["usual_medicines"]
    }
    assert after_telma["MED-001"] == after_by_code["MED-001"] - 1
    assert after_telma["MED-002"] == after_by_code["MED-002"]

    # 3. REST PUT /api/workspace/customer/1/intake
    put_intake = client.put(
        "/api/workspace/customer/1/intake",
        json={"medicine_codes": ["MED-003"], "quantity": 2, "note": "Evening calcium"},
    )
    assert put_intake.status_code == 200, put_intake.text
    assert put_intake.json()["updated"][0]["remaining_tablets"] == after_by_code["MED-003"] - 2

    # 4. REST PATCH /api/users/elders/1/usual-medicines/MED-001
    patch_med = client.patch(
        "/api/users/elders/1/usual-medicines/MED-001",
        json={"remaining_tablets": 10},
    )
    assert patch_med.status_code == 200, patch_med.text
    assert patch_med.json()["remaining_tablets"] == 10

    # 5. Customer GET / POST / PUT / PATCH / DELETE lifecycle checks
    put_profile = client.put(
        "/api/users/elders/1",
        json={"address": "Plot 99, Wardha Road, Nagpur 440015", "preferred_language": "en-IN"},
    )
    assert put_profile.status_code == 200, put_profile.text
    assert put_profile.json()["address"] == "Plot 99, Wardha Road, Nagpur 440015"

    ws_patch = client.patch(
        "/api/workspace/customer/1/profile",
        json={"name": "Sushila Kulkarni", "phone": "+91-9823011223", "address": "Plot 101, Nagpur"},
    )
    assert ws_patch.status_code == 200 and ws_patch.json()["saved"] is True

    draft_resp = client.post(
        "/api/orders/draft",
        json={"elder_id": 1, "items": [{"medicine_identifier": "MED-004", "quantity": 1}]},
    )
    assert draft_resp.status_code == 200, draft_resp.text
    order_id = draft_resp.json()["id"]

    patch_order = client.patch(
        f"/api/orders/{order_id}",
        json={"payment_method": "UPI_ON_DELIVERY", "delivery_address": "Verified Home Gate, Nagpur"},
    )
    assert patch_order.status_code == 200, patch_order.text
    assert patch_order.json()["payment_method"] == "UPI_ON_DELIVERY"
    assert patch_order.json()["delivery_address"] == "Verified Home Gate, Nagpur"

    put_order = client.put(
        f"/api/orders/{order_id}",
        json={"notes": "Ring bell on arrival"},
    )
    assert put_order.status_code == 200, put_order.text
    assert put_order.json()["notes"] == "Ring bell on arrival"

    # Routine CREATE + DELETE
    assert client.post("/api/workspace/customer/1/routines", json={"code": "MED-001", "at": "21:30", "quantity": 1}).status_code == 200
    routines = client.get("/api/workspace/customer/1").json()["routines"]
    created_routine = next(r for r in routines if r["at"] == "21:30" and r["code"] == "MED-001")
    assert client.delete(f"/api/workspace/customer/1/routines/{created_routine['id']}").status_code == 200


def test_pharmacy_session_put_patch_and_ops_endpoints(client: TestClient):
    """Verify Pharmacist session GET/POST/PUT/PATCH workflows across ops and batches."""
    with TestClient(app) as pharm_client:
        login = pharm_client.post("/api/session/login", json={"role": "PHARMACY", "profile_id": 1})
        assert login.status_code == 200, login.text

        sup_create = pharm_client.post(
            "/api/ops/pharmacies/1/suppliers",
            json={"name": "Vidarbha Pharma Depot", "phone": "+91-712-2200111", "email": "orders@vidarbha.local", "lead_days": 2},
        )
        assert sup_create.status_code == 200, sup_create.text
        sup_id = sup_create.json()["id"]
        assert sup_create.json()["lead_days"] == 2

        sup_patch = pharm_client.patch(
            f"/api/ops/suppliers/{sup_id}",
            json={"name": "Vidarbha Pharma Depot", "phone": "+91-712-2200111", "email": "orders@vidarbha.local", "lead_days": 1},
        )
        assert sup_patch.status_code == 200
        assert sup_patch.json()["lead_days"] == 1

        batch_create = pharm_client.post(
            "/api/ops/pharmacies/1/batches",
            json={
                "medicine_code": "MED-004",
                "batch_number": "DOLO-TEST-01",
                "manufacturing_date": "2025-01-01",
                "expiry_date": "2028-12-31",
                "available_qty": 40,
                "reserved_qty": 0,
                "unit_cost": 22.0,
            },
        )
        assert batch_create.status_code == 200, batch_create.text
        batch_id = batch_create.json()["id"]

        batch_patch = pharm_client.patch(
            f"/api/ops/batches/{batch_id}",
            json={
                "medicine_code": "MED-004",
                "batch_number": "DOLO-TEST-01",
                "manufacturing_date": "2025-01-01",
                "expiry_date": "2028-12-31",
                "available_qty": 55,
                "reserved_qty": 0,
                "unit_cost": 22.0,
            },
        )
        assert batch_patch.status_code == 200
        assert batch_patch.json()["available_qty"] == 55

        adj = pharm_client.post(f"/api/ops/batches/{batch_id}/adjust", json={"delta": -5, "reason": "Counter verification"})
        assert adj.status_code == 200
        assert adj.json()["available_qty"] == 50


def test_interactive_english_first_and_11_language_auto_shift(client: TestClient, monkeypatch):
    """Ensure greetings have no scripted Namaste/Apollo, start in English, and shift cleanly across all 11 languages."""
    assert client.post("/api/session/login", json={"role": "USER", "profile_id": 1}).status_code == 200
    # Verify all 11 Sarvam AI languages + Odia alias normalize cleanly
    expected_11 = {"en-IN", "hi-IN", "mr-IN", "bn-IN", "ta-IN", "te-IN", "kn-IN", "ml-IN", "gu-IN", "pa-IN", "od-IN"}
    assert set(SARVAM_LANGUAGES.keys()) == expected_11
    assert normalize_language("or-IN") == "od-IN"
    assert normalize_language("auto") == "en-IN"

    # 1. Greeting starts cleanly in English without rigid scripted strings
    greet_resp = client.post(
        "/api/voice/greet",
        json={"session_id": "lang-shift-session", "elder_id": 1, "language": "en-IN"},
    )
    assert greet_resp.status_code == 200, greet_resp.text
    greet = greet_resp.json()
    assert greet["language"] == "en-IN"
    assert "namaste" not in greet["readback_text"].lower()
    assert "sushila" not in greet["readback_text"].lower()
    assert "apollo" not in greet["readback_text"].lower()

    # 2. Mock Sarvam live APIs so multi-language shifts exercise STT auto_detect, LID, translate & TTS
    tts_languages: list[str] = []

    class FakeResp:
        def __init__(self, payload: dict):
            self._payload = payload
            self.status_code = 200
            self.is_success = True
            self.text = "ok"

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._payload

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers=None, files=None, data=None, json=None):
            if url.endswith("/speech-to-text"):
                assert data["language_code"] == "unknown"
                return FakeResp({"transcript": "मुझे आज पैरासिटामोल चाहिए", "language_code": "hi-IN"})
            if url.endswith("/text-lid"):
                txt = (json or {}).get("input", "")
                if any("\u0900" <= ch <= "\u097f" for ch in txt):
                    return FakeResp({"language_code": "hi-IN"})
                return FakeResp({"language_code": "en-IN"})
            if url.endswith("/translate"):
                tgt = (json or {}).get("target_language_code", "en-IN")
                src = (json or {}).get("source_language_code", "en-IN")
                inp = (json or {}).get("input", "")
                if tgt == "en-IN":
                    return FakeResp({"translated_text": "I need paracetamol today"})
                return FakeResp({"translated_text": f"[{tgt}] {inp} ({src}->{tgt})"})
            if url.endswith("/text-to-speech"):
                tts_languages.append((json or {}).get("language_code"))
                return FakeResp({"audios": ["UklGRg=="]})
            return FakeResp({})

    monkeypatch.setattr(settings, "SARVAM_API_KEY", "mock-sarvam-live-key")
    monkeypatch.setattr("app.modules.voice.controller.httpx.AsyncClient", FakeAsyncClient)

    # Audio turn starting from default en-IN spoken in Hindi -> auto-shifts session & TTS to hi-IN
    hi_audio = client.post(
        "/api/voice/turn",
        files={"audio": ("turn.wav", b"RIFF0000WAVE", "audio/wav")},
        data={"language": "en-IN", "elder_id": "1", "session_id": "lang-shift-session"},
    )
    assert hi_audio.status_code == 200, hi_audio.text
    hi_body = hi_audio.json()
    assert hi_body["language"] == "hi-IN"
    assert any("\u0900" <= ch <= "\u097f" for ch in hi_body["readback_text"])
    assert hi_body["order"]["status"] == "DRAFT"

    # User switches mid-call by speaking Bengali text -> shifts to bn-IN & translated reply
    bn_turn = client.post(
        "/api/voice/turn",
        json={
            "transcript": "আমি আজ ওষুধ খেয়েছি",
            "elder_id": 1,
            "session_id": "lang-shift-session",
            "language": "hi-IN",
        },
    )
    assert bn_turn.status_code == 200, bn_turn.text
    assert bn_turn.json()["language"] == "bn-IN"
    assert "[bn-IN]" in bn_turn.json()["readback_text"]

    # User explicitly asks to speak in English -> shifts cleanly back to en-IN
    en_switch = client.post(
        "/api/voice/turn",
        json={
            "transcript": "Please switch to English now, how many tablets do I have?",
            "elder_id": 1,
            "session_id": "lang-shift-session",
            "language": "bn-IN",
        },
    )
    assert en_switch.status_code == 200, en_switch.text
    en_body = en_switch.json()
    assert en_body["language"] == "en-IN"
    assert en_body["intent"] == "PILLBOX_CHECK"
    assert tts_languages == ["hi-IN", "bn-IN", "en-IN"]


def test_multi_step_react_agent_search_and_cart_correction(client: TestClient, monkeypatch):
    """Verify multi-step OpenRouter ReAct loop explores catalog/workspace tools and corrects cart without false adds."""
    assert client.post("/api/session/login", json={"role": "USER", "profile_id": 1}).status_code == 200

    # Pre-populate a draft item so correction test verifies removal + search chaining
    draft = client.post(
        "/api/orders/draft",
        json={"elder_id": 1, "items": [{"medicine_identifier": "MED-004", "quantity": 1}]},
    ).json()
    assert any(i["medicine_code"] == "MED-004" for i in draft["items"])

    openrouter_round = 0

    class FakeResp:
        def __init__(self, payload: dict):
            self._payload = payload
            self.status_code = 200
            self.is_success = True
            self.text = "ok"

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._payload

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers=None, files=None, data=None, json=None):
            nonlocal openrouter_round
            if url.endswith("/chat/completions"):
                openrouter_round += 1
                msgs = json["messages"]
                # Round 1 (turn 1): explore catalog first instead of adding draft
                if openrouter_round == 1:
                    return FakeResp({
                        "choices": [{
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [{
                                    "id": "call_search_1",
                                    "type": "function",
                                    "function": {"name": "search_catalog", "arguments": '{"query": "paracetamol"}'},
                                }],
                            }
                        }]
                    })
                if openrouter_round == 2:
                    # Verify real catalog observation was fed back to the LLM
                    tool_msg = msgs[-1]
                    assert tool_msg["role"] == "tool"
                    assert "Crocin Advance" in tool_msg["content"]
                    return FakeResp({
                        "choices": [{
                            "message": {
                                "role": "assistant",
                                "content": "We stock Paracetamol as Crocin Advance 500mg and Dolo 650mg — I opened the catalog panel for you.",
                            }
                        }]
                    })
                # Round 3 (turn 2): inspect workspace + remove Dolo 650 + search paracetamol
                if openrouter_round == 3:
                    return FakeResp({
                        "choices": [{
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": "call_ws_1",
                                        "type": "function",
                                        "function": {"name": "inspect_customer_workspace", "arguments": "{}"},
                                    },
                                    {
                                        "id": "call_rm_1",
                                        "type": "function",
                                        "function": {"name": "manage_draft_cart", "arguments": '{"action": "remove", "remove_names": ["Dolo 650"]}'},
                                    },
                                    {
                                        "id": "call_s_2",
                                        "type": "function",
                                        "function": {"name": "search_catalog", "arguments": '{"query": "paracetamol"}'},
                                    },
                                ],
                            }
                        }]
                    })
                return FakeResp({
                    "choices": [{
                        "message": {
                            "role": "assistant",
                            "content": "Done — I removed Dolo 650 from your draft and opened Paracetamol options on your screen.",
                        }
                    }]
                })
            return FakeResp({})

    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "mock-openrouter-key")
    monkeypatch.setattr("app.modules.voice.controller.httpx.AsyncClient", FakeAsyncClient)

    # Turn 1: Question about paracetamol opens search panel without changing draft
    r1 = client.post(
        "/api/voice/turn",
        json={"transcript": "Can I get paracetamol today?", "elder_id": 1, "session_id": "react-test", "language": "en-IN"},
    )
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["ui_action"] == "OPEN_SEARCH"
    assert b1["search_query"] == "paracetamol"
    assert "Crocin Advance" in b1["readback_text"]

    # Turn 2: User clarifies "not Dolo 650" -> agent removes Dolo 650 and keeps search open
    r2 = client.post(
        "/api/voice/turn",
        json={"transcript": "I am asking about Paracetamol not Dolo 650.", "elder_id": 1, "session_id": "react-test", "language": "en-IN"},
    )
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["ui_action"] == "OPEN_SEARCH"
    assert b2["order"]["items"] == []
    assert "removed Dolo 650" in b2["readback_text"]

