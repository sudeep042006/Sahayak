from datetime import datetime, timezone
from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.config.database import Base


class HealthEntry(Base):
    __tablename__ = "health_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    elder_id: Mapped[int] = mapped_column(ForeignKey("elders.id"), index=True)
    kind: Mapped[str]
    description: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class Routine(Base):
    __tablename__ = "medicine_routines"
    __table_args__ = (UniqueConstraint("elder_id", "code", "at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    elder_id: Mapped[int] = mapped_column(ForeignKey("elders.id"), index=True)
    code: Mapped[str]
    at: Mapped[str]
    quantity: Mapped[int]


class Stock(Base):
    __tablename__ = "stock_levels"
    __table_args__ = (UniqueConstraint("pharmacy_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), index=True)
    code: Mapped[str]
    packs: Mapped[int]


class Purchase(Base):
    __tablename__ = "purchase_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), index=True)
    code: Mapped[str]
    packs: Mapped[int]
    status: Mapped[str] = mapped_column(default="Pending")
    supplier: Mapped[str]


class Receipt(Base):
    __tablename__ = "payment_receipts"
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    amount: Mapped[float]
    method: Mapped[str]
    collected_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class PendingBoxChange(Base):
    __tablename__ = "pending_box_changes"
    session_id: Mapped[str] = mapped_column(primary_key=True)
    code: Mapped[str]
    action: Mapped[str]
    quantity: Mapped[int]


class SearchContext(Base):
    __tablename__ = "voice_search_context"
    session_id: Mapped[str] = mapped_column(primary_key=True)
    medicine_code: Mapped[str]
    pharmacy_id: Mapped[int]
