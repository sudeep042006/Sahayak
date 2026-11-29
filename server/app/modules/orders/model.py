"""SQLAlchemy ORM models for orders, items, pharmacist substitutions, and immutable audit logs."""

from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config.database import Base


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class OrderStatus(str, Enum):
    """Deterministic order lifecycle states."""

    DRAFT = "DRAFT"
    PLACED = "PLACED"
    UNDER_REVIEW = "UNDER_REVIEW"
    CHANGES_PROPOSED = "CHANGES_PROPOSED"
    APPROVED = "APPROVED"
    ACCEPTED = "ACCEPTED"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    REJECTED = "REJECTED"


class PaymentMethod(str, Enum):
    """Supported doorstep-only payment methods (zero OTPs, cards, or in-app settlement)."""

    CASH_ON_DELIVERY = "CASH_ON_DELIVERY"
    UPI_ON_DELIVERY = "UPI_ON_DELIVERY"


class Order(Base):
    """Medicine order linking an elder to their trusted neighborhood pharmacy."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    elder_id: Mapped[int] = mapped_column(ForeignKey("elders.id"), nullable=False, index=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), nullable=False, index=True)
    status: Mapped[OrderStatus] = mapped_column(
        SAEnum(OrderStatus, native_enum=False),
        default=OrderStatus.DRAFT,
        nullable=False,
        index=True,
    )
    payment_method: Mapped[PaymentMethod] = mapped_column(
        SAEnum(PaymentMethod, native_enum=False),
        default=PaymentMethod.CASH_ON_DELIVERY,
        nullable=False,
    )
    requires_prescription: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    prescription_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_pending_changes: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    total_amount_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    source_channel: Mapped[str] = mapped_column(String(32), default="UI", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    symptom_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_captain: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    eta_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prescribing_doctor_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    doctor_reg_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    doctor_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    items: Mapped[list["OrderItem"]] = relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan"
    )
    substitutions: Mapped[list["OrderSubstitution"]] = relationship(
        "OrderSubstitution", back_populates="order", cascade="all, delete-orphan"
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog", back_populates="order", cascade="all, delete-orphan"
    )


class OrderItem(Base):
    """Line item inside an order."""

    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    medicine_code: Mapped[str] = mapped_column(String(50), nullable=False)
    medicine_name: Mapped[str] = mapped_column(String(150), nullable=False)
    schedule: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_label: Mapped[str] = mapped_column(String(80), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_price_inr: Mapped[float] = mapped_column(Float, nullable=False)
    line_total_inr: Mapped[float] = mapped_column(Float, nullable=False)
    requires_prescription: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_usual: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    order: Mapped[Order] = relationship("Order", back_populates="items")


class OrderSubstitution(Base):
    """Pharmacist-proposed medicine substitution requiring elder or family approval."""

    __tablename__ = "order_substitutions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    original_medicine_code: Mapped[str] = mapped_column(String(50), nullable=False)
    original_medicine_name: Mapped[str] = mapped_column(String(150), nullable=False)
    proposed_medicine_code: Mapped[str] = mapped_column(String(50), nullable=False)
    proposed_medicine_name: Mapped[str] = mapped_column(String(150), nullable=False)
    proposed_schedule: Mapped[str] = mapped_column(String(32), nullable=False)
    proposed_unit_price_inr: Mapped[float] = mapped_column(Float, nullable=False)
    proposed_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_by_pharmacist: Mapped[str] = mapped_column(String(150), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    approved_by_actor_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    approved_by_actor_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order: Mapped[Order] = relationship("Order", back_populates="substitutions")


class AuditLog(Base):
    """Immutable append-only audit entry written on every state change or safety block."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True, index=True)
    actor_type: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    from_state: Mapped[str | None] = mapped_column(String(40), nullable=True)
    to_state: Mapped[str | None] = mapped_column(String(40), nullable=True)
    details: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    order: Mapped[Order | None] = relationship("Order", back_populates="audit_logs")

