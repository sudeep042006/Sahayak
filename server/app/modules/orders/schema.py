"""Pydantic schemas for orders, substitutions, and immutable audit logs."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.orders.model import OrderStatus, PaymentMethod


class OrderItemIn(BaseModel):
    """Input line item for creating or adding to a draft order."""

    medicine_identifier: str = Field(..., description="Medicine code (MED-001) or exact name/alias")
    quantity: int = Field(default=1, ge=1, le=20)
    is_usual: bool = False


class OrderCreateDraftIn(BaseModel):
    """Payload to create or update a DRAFT order via UI."""

    elder_id: int
    items: list[OrderItemIn] = Field(default_factory=list)
    payment_method: PaymentMethod = PaymentMethod.CASH_ON_DELIVERY
    notes: str | None = None


class OrderDraftPatchIn(BaseModel):
    """Update draft metadata (payment method, address, notes) before confirming."""

    payment_method: PaymentMethod | None = None
    notes: str | None = None
    delivery_address: str | None = None


class OrderConfirmIn(BaseModel):
    """Explicit on-screen confirmation payload required to move DRAFT -> PLACED."""

    actor_type: str = Field(default="ELDER", description="ELDER or FAMILY")
    actor_id: str = Field(default="1")
    payment_method: PaymentMethod | None = None
    confirmed_via_ui: bool = Field(
        default=False,
        description="Must be true (explicit on-screen button click); voice cannot place orders.",
    )


class PharmacistReviewIn(BaseModel):
    """Pharmacist begins reviewing a placed order."""

    pharmacist_name: str = "R. Deshmukh"
    prescription_verified: bool = True
    prescribing_doctor_name: str | None = None
    doctor_reg_number: str | None = None
    doctor_verified: bool = False


class SubstitutionProposeIn(BaseModel):
    """Pharmacist proposes replacing an item with another catalog item or generic equivalent."""

    original_medicine_code: str
    proposed_medicine_identifier: str
    proposed_medicine_name: str | None = None
    proposed_unit_price_inr: float | None = Field(default=None, gt=0)
    proposed_quantity: int = Field(default=1, ge=1, le=20)
    reason: str = Field(..., min_length=3)
    pharmacist_name: str = "R. Deshmukh"


class SubstitutionDecisionIn(BaseModel):
    """Elder or consent-linked family member approves or rejects a substitution."""

    actor_type: str = Field(default="ELDER", description="ELDER or FAMILY")
    actor_id: str = Field(default="1")
    approved: bool = True
    note: str | None = None


class OrderAcceptIn(BaseModel):
    """Pharmacist accepts an order after review (and doctor verification for Schedule H/H1)."""

    pharmacist_name: str = "R. Deshmukh"
    prescription_verified: bool = True
    prescribing_doctor_name: str | None = None
    doctor_reg_number: str | None = None
    doctor_verified: bool = False
    require_doctor_details: bool = False


class OrderRejectIn(BaseModel):
    """Reject order with clear reason."""

    actor_type: str = "PHARMACIST"
    actor_id: str = "R. Deshmukh"
    reason: str = Field(..., min_length=3)


class OrderActionActorIn(BaseModel):
    """Generic pharmacist/delivery action payload."""

    pharmacist_name: str = "R. Deshmukh"


class OrderItemOut(BaseModel):
    """Serialized order line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    medicine_code: str
    medicine_name: str
    schedule: str
    unit_label: str
    quantity: int
    unit_price_inr: float
    line_total_inr: float
    requires_prescription: bool
    is_usual: bool


class OrderSubstitutionOut(BaseModel):
    """Serialized pharmacist substitution proposal."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    original_medicine_code: str
    original_medicine_name: str
    proposed_medicine_code: str
    proposed_medicine_name: str
    proposed_schedule: str
    proposed_unit_price_inr: float
    proposed_quantity: int
    reason: str
    proposed_by_pharmacist: str
    status: str
    approved_by_actor_type: str | None
    approved_by_actor_id: str | None
    created_at: datetime
    resolved_at: datetime | None


class AuditLogOut(BaseModel):
    """Serialized immutable audit log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int | None
    actor_type: str
    actor_id: str
    action: str
    from_state: str | None
    to_state: str | None
    details: str
    created_at: datetime


class OrderOut(BaseModel):
    """Full order view including items, substitutions, and audit logs."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    elder_id: int
    pharmacy_id: int
    status: OrderStatus
    payment_method: PaymentMethod
    requires_prescription: bool
    prescription_verified: bool
    has_pending_changes: bool
    total_amount_inr: float
    source_channel: str
    notes: str | None
    symptom_note: str | None = None
    delivery_captain: str | None = None
    delivery_address: str | None = None
    eta_minutes: int | None = None
    prescribing_doctor_name: str | None = None
    doctor_reg_number: str | None = None
    doctor_verified: bool = False
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemOut]
    substitutions: list[OrderSubstitutionOut]
    audit_logs: list[AuditLogOut]

