"""Pydantic schemas for medicine catalog, schedule policies, and multi-pharmacy quotes."""

from pydantic import BaseModel, ConfigDict


class SchedulePolicyOut(BaseModel):
    """Rule definition loaded dynamically from drug_schedules.json."""

    schedule: str
    blocked: bool
    requires_prescription: bool
    pharmacist_verification_required: bool
    display_label: str
    message_en: str
    message_mr: str
    message_hi: str


class ScheduleEvaluationOut(BaseModel):
    """Result of evaluating a medicine against its loaded drug schedule rule."""

    medicine_code: str
    medicine_name: str
    schedule: str
    allowed: bool
    blocked: bool
    requires_prescription: bool
    pharmacist_verification_required: bool
    reason: str


class MedicineOut(BaseModel):
    """Public medicine catalog entry with active policy flags."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    generic_name: str
    category: str
    schedule: str
    unit_label: str
    price_inr: float
    aliases: list[str]
    in_stock: bool
    requires_prescription: bool
    is_blocked: bool
    policy_message: str


class PharmacyPriceLineOut(BaseModel):
    """Per-item quote at a specific pharmacy."""

    medicine_code: str
    medicine_name: str
    quantity: int
    unit_price_inr: float
    line_total_inr: float


class PharmacyQuoteOut(BaseModel):
    """Total basket quote at a nearby licensed pharmacy."""

    pharmacy_id: int
    pharmacy_name: str
    pharmacist_name: str
    license_number: str
    address: str
    phone: str
    distance_km: float
    total_inr: float
    is_lowest: bool
    items: list[PharmacyPriceLineOut]


class PharmacyComparisonOut(BaseModel):
    """Aggregated price range and sorted quotes across nearby pharmacies."""

    min_price_inr: float
    max_price_inr: float
    lowest_pharmacy_id: int
    lowest_pharmacy_name: str
    quotes: list[PharmacyQuoteOut]
