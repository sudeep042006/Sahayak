"""SQLAlchemy ORM models for elders, consent-linked family, pharmacies, and usual medicines."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config.database import Base


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Pharmacy(Base):
    """Trusted local licensed pharmacy serving elderly patients."""

    __tablename__ = "pharmacies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    license_number: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    pharmacist_name: Mapped[str] = mapped_column(String(150), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    address: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    distance_km: Mapped[float] = mapped_column(Float, nullable=False, default=1.2)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    elders: Mapped[list["Elder"]] = relationship("Elder", back_populates="trusted_pharmacy")


class Elder(Base):
    """Elderly patient (65+) linked to a trusted neighborhood pharmacy."""

    __tablename__ = "elders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    address: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    preferred_language: Mapped[str] = mapped_column(String(16), nullable=False, default="mr-IN")
    trusted_pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    trusted_pharmacy: Mapped[Pharmacy] = relationship("Pharmacy", back_populates="elders")
    family_members: Mapped[list["FamilyMember"]] = relationship(
        "FamilyMember", back_populates="elder", cascade="all, delete-orphan"
    )
    usual_medicines: Mapped[list["UsualMedicine"]] = relationship(
        "UsualMedicine", back_populates="elder", cascade="all, delete-orphan"
    )


class FamilyMember(Base):
    """Consent-linked family caregiver able to view status and approve changes."""

    __tablename__ = "family_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(ForeignKey("elders.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    relationship_label: Mapped[str] = mapped_column(String(60), nullable=False, default="Son")
    phone: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    consent_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_approve_changes: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    elder: Mapped[Elder] = relationship("Elder", back_populates="family_members")


class UsualMedicine(Base):
    """Verified regular medicine on an elder's chronic refill list & home pillbox."""

    __tablename__ = "usual_medicines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(ForeignKey("elders.id"), nullable=False, index=True)
    medicine_code: Mapped[str] = mapped_column(String(50), nullable=False)
    medicine_name: Mapped[str] = mapped_column(String(150), nullable=False)
    default_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_label: Mapped[str] = mapped_column(String(80), nullable=False, default="1 strip")
    schedule: Mapped[str] = mapped_column(String(32), nullable=False)
    price_inr: Mapped[float] = mapped_column(Float, nullable=False)
    remaining_tablets: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    total_tablets: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    last_purchased_days_ago: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    verified_by_pharmacist: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    elder: Mapped[Elder] = relationship("Elder", back_populates="usual_medicines")


class PharmacyRegistration(Base):
    __tablename__ = "pharmacy_registrations"
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"),primary_key=True)
    email: Mapped[str | None]
    registration_number: Mapped[str | None]
    operating_hours: Mapped[str | None]
