"""Persistence models for pharmacy operations that are not covered by the core modules."""

from datetime import datetime, timezone

from sqlalchemy import JSON, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.config.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Supplier(Base):
    """Supplier record with terms recorded by the pharmacy (not verified externally)."""

    __tablename__ = "ops_suppliers"

    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    contact_person: Mapped[str | None] = mapped_column(String(120), default=None)
    phone: Mapped[str | None] = mapped_column(String(40), default=None)
    email: Mapped[str | None] = mapped_column(String(120), default=None)
    city: Mapped[str | None] = mapped_column(String(80), default=None)
    lead_days: Mapped[int] = mapped_column(Integer, default=3)
    payment_terms: Mapped[str | None] = mapped_column(String(120), default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(default=_now)


class Batch(Base):
    """ medicine batch with separate available and reserved quantities."""

    __tablename__ = "ops_batches"
    __table_args__ = (UniqueConstraint("pharmacy_id", "medicine_code", "batch_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), index=True)
    medicine_code: Mapped[str] = mapped_column(String(50), index=True)
    batch_number: Mapped[str] = mapped_column(String(60))
    manufacturing_date: Mapped[str | None] = mapped_column(String(20), default=None)
    expiry_date: Mapped[str] = mapped_column(String(20), index=True)
    available_qty: Mapped[int] = mapped_column(Integer, default=0)
    reserved_qty: Mapped[int] = mapped_column(Integer, default=0)
    unit_cost: Mapped[float] = mapped_column(Numeric(10, 2), default=0)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("ops_suppliers.id"), default=None)
    source: Mapped[str] = mapped_column(String(24), default="DEMO_SEED")
    created_at: Mapped[datetime] = mapped_column(default=_now)


class StockAdjustment(Base):
    """Immutable reason-bearing stock movement."""

    __tablename__ = "ops_stock_adjustments"

    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), index=True)
    medicine_code: Mapped[str] = mapped_column(String(50), index=True)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("ops_batches.id"), default=None)
    delta: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(200))
    actor: Mapped[str] = mapped_column(String(120), default="Pharmacist")
    created_at: Mapped[datetime] = mapped_column(default=_now)


class PurchaseOrder(Base):
    """Purchase order or customer pre-order with an explicit workflow state."""

    __tablename__ = "ops_purchase_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), index=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(20), default="PURCHASE")
    status: Mapped[str] = mapped_column(String(40), default="REQUESTED", index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("ops_suppliers.id"), default=None)
    supplier_name: Mapped[str] = mapped_column(String(160))
    items: Mapped[list] = mapped_column(JSON, default=list)
    expected_date: Mapped[str | None] = mapped_column(String(20), default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    updated_at: Mapped[datetime] = mapped_column(default=_now, onupdate=_now)


class Prescription(Base):
    """Prescription document metadata and pharmacist verification state.

    Binary documents are never stored by this prototype; the browser keeps a local
    object URL for review and this record holds only the extracted fields.
    """

    __tablename__ = "ops_prescriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), index=True)
    elder_id: Mapped[int | None] = mapped_column(ForeignKey("elders.id"), default=None)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), default=None)
    reference: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    document_name: Mapped[str] = mapped_column(String(180))
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    extracted: Mapped[dict] = mapped_column(JSON, default=dict)
    uncertain_fields: Mapped[list] = mapped_column(JSON, default=list)
    reviewer: Mapped[str | None] = mapped_column(String(120), default=None)
    review_notes: Mapped[str | None] = mapped_column(Text, default=None)
    reviewed_at: Mapped[datetime | None] = mapped_column(default=None)
    shared_with_pharmacy: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=_now)


class Policy(Base):
    """Versioned, pharmacist-editable policy entry."""

    __tablename__ = "ops_policies"
    __table_args__ = (UniqueConstraint("pharmacy_id", "kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(160))
    content: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    requires_legal_review: Mapped[bool] = mapped_column(default=True)
    updated_by: Mapped[str] = mapped_column(String(120), default="Pharmacist")
    updated_at: Mapped[datetime] = mapped_column(default=_now, onupdate=_now)


class OpsAudit(Base):
    """Append-only operational audit entry."""

    __tablename__ = "ops_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), index=True)
    actor: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(100), index=True)
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(60), default=None)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=_now)


class AgentConversation(Base):
    """Saved pharmacy assistant conversation, scoped to one pharmacy."""

    __tablename__ = "ops_agent_conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), index=True)
    title: Mapped[str] = mapped_column(String(160), default="New conversation")
    page: Mapped[str | None] = mapped_column(String(80), default=None)
    messages: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    updated_at: Mapped[datetime] = mapped_column(default=_now, onupdate=_now)
