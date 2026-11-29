"""Pydantic schemas for elders, family members, pharmacies, and usual medicines."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PharmacyOut(BaseModel):
    """Trusted local pharmacy representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    license_number: str
    pharmacist_name: str
    city: str
    address: str
    phone: str
    distance_km: float
    is_verified: bool
    created_at: datetime


class FamilyMemberOut(BaseModel):
    """Consent-linked family member representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    elder_id: int
    name: str
    relationship_label: str
    phone: str
    consent_verified: bool
    can_approve_changes: bool


class UsualMedicineOut(BaseModel):
    """Elder's verified regular medicine and home pillbox inventory."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    elder_id: int
    medicine_code: str
    medicine_name: str
    default_quantity: int
    unit_label: str
    schedule: str
    price_inr: float
    remaining_tablets: int
    total_tablets: int
    last_purchased_days_ago: int
    verified_by_pharmacist: bool


class ElderOut(BaseModel):
    """Elder profile with trusted pharmacy, family, and usual medicines."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    age: int
    city: str
    address: str
    phone: str
    preferred_language: str
    trusted_pharmacy_id: int
    trusted_pharmacy: PharmacyOut
    family_members: list[FamilyMemberOut]
    usual_medicines: list[UsualMedicineOut]


class QuickRegisterIn(BaseModel):
    """Passwordless quick-onboarding registration for new elder or pharmacy profile."""

    role: str = Field(..., pattern="^(USER|PHARMACY)$")
    name: str = Field(..., min_length=2, max_length=150)
    city: str = Field(default="Nagpur", min_length=2, max_length=100)
    phone: str = Field(default="+91-98000-00000", min_length=6, max_length=30)
    age: int = Field(default=68, ge=18, le=120)
    preferred_language: str = Field(default="en-IN")
    license_number: str | None = None
    pharmacist_name: str | None = None
    address: str | None = Field(default=None, max_length=300)
    email: str | None = Field(default=None, max_length=200)
    registration_number: str | None = Field(default=None,max_length=100)
    operating_hours: str | None = Field(default=None,max_length=100)


class ElderUpdateIn(BaseModel):
    """Update fields for an elder profile via PUT/PATCH."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    address: str | None = Field(default=None, min_length=2, max_length=300)
    phone: str | None = Field(default=None, min_length=6, max_length=30)
    preferred_language: str | None = Field(default=None, max_length=16)


class UsualMedicinePatchIn(BaseModel):
    """Update available tablets or log dose taken on a usual medicine."""

    remaining_tablets: int | None = Field(default=None, ge=0, le=999)
    taken_quantity: int | None = Field(default=None, ge=1, le=99)
    add_quantity: int | None = Field(default=None, ge=1, le=999)
    default_quantity: int | None = Field(default=None, ge=1, le=20)
