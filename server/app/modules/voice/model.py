"""SQLAlchemy models for persisted voice interaction logs and 5-state call sessions."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.config.database import Base


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class VoiceTurnLog(Base):
    """Stores each voice turn transcript, detected intent, voice mode, and read-back."""

    __tablename__ = "voice_turn_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(ForeignKey("elders.id"), nullable=False, index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en-IN")
    voice_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    transcript: Mapped[str] = mapped_column(Text, nullable=False, default="")
    detected_intent: Mapped[str] = mapped_column(String(64), nullable=False)
    readback_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class VoiceCallSession(Base):
    """Tracks the 5-state conversational voice call flow and UI synchronization state."""

    __tablename__ = "voice_call_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    elder_id: Mapped[int] = mapped_column(ForeignKey("elders.id"), nullable=False, index=True)
    active_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en-IN")
    call_state: Mapped[str] = mapped_column(String(48), nullable=False, default="IDLE")
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    selected_pharmacy_id: Mapped[int | None] = mapped_column(
        ForeignKey("pharmacies.id"), nullable=True
    )
    symptom_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolved_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    awaiting_address_confirm: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    location_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    conversation_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
