"""SQLAlchemy models for Indian medicine catalog and multi-pharmacy pricing."""

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.config.database import Base


class MedicineCatalog(Base):
    """Medicine catalog row synchronized from /server/data/drug_schedules.json."""

    __tablename__ = "medicine_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    generic_name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    schedule: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    unit_label: Mapped[str] = mapped_column(String(80), nullable=False)
    price_inr: Mapped[float] = mapped_column(Float, nullable=False)
    aliases_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requires_prescription: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class PharmacyMedicinePrice(Base):
    """Per-pharmacy unit price for each medicine across nearby Nagpur stores."""

    __tablename__ = "pharmacy_medicine_prices"
    __table_args__ = (
        UniqueConstraint("pharmacy_id", "medicine_code", name="uq_pharmacy_medicine"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), nullable=False, index=True)
    medicine_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    price_inr: Mapped[float] = mapped_column(Float, nullable=False)
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
