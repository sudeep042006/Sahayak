"""Pydantic schemas for voice turns, greetings, GPS reverse-geocoding, and agentic responses."""

from pydantic import BaseModel, Field

from app.modules.catalog.schema import PharmacyComparisonOut
from app.modules.orders.schema import OrderOut


class VoiceTurnJsonIn(BaseModel):
    """JSON body payload for POST /api/voice/turn."""

    transcript: str = Field(..., min_length=1)
    language: str = Field(default="en-IN")
    elder_id: int = Field(default=1)
    session_id: str | None = Field(default=None)


class VoiceGreetIn(BaseModel):
    """Payload for POST /api/voice/greet when call connects."""

    session_id: str = Field(..., min_length=1)
    elder_id: int = Field(default=1)
    language: str = Field(default="en-IN")


class VoiceLocationIn(BaseModel):
    """Browser GPS coordinate submission for POST /api/voice/location."""

    session_id: str = Field(..., min_length=1)
    elder_id: int = Field(default=1)
    latitude: float | None = Field(default=None)
    longitude: float | None = Field(default=None)
    language: str = Field(default="en-IN")


class BlockedMedicineNotice(BaseModel):
    """Describes a medicine blocked by drug schedule policy during voice NLU."""

    medicine_code: str
    medicine_name: str
    schedule: str
    reason: str


class VoiceTurnOut(BaseModel):
    """Dual-mode voice turn output with 5-step agentic orchestration and UI actions."""

    voice_mode: str
    brain_mode: str = "BUILTIN_STATE_MACHINE"
    status: str
    language: str
    transcript: str
    intent: str
    session_id: str | None = None
    call_state: str = "IDLE"
    ui_action: str | None = None
    tool_used: str | None = None
    search_query: str | None = None
    hang_up: bool = False
    can_voice_place_order: bool = False
    requires_ui_confirmation: bool = False
    readback_text: str
    tts_pace: float = 0.85
    audio_base64: str | None = None
    matched_medicines: list[str] = Field(default_factory=list)
    blocked_items: list[BlockedMedicineNotice] = Field(default_factory=list)
    pharmacy_comparison: PharmacyComparisonOut | None = None
    location_address: str | None = None
    delivery_captain: str | None = None
    eta_minutes: int | None = None
    order: OrderOut | None = None
