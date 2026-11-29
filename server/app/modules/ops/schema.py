"""Request and response contracts for the pharmacy operations API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SupplierIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    contact_person: str | None = None
    phone: str | None = None
    email: str | None = None
    city: str | None = None
    lead_days: int = Field(default=3, ge=0, le=365)
    payment_terms: str | None = None
    notes: str | None = None


class SupplierOut(ORMModel):
    id: int
    pharmacy_id: int
    name: str
    contact_person: str | None
    phone: str | None
    email: str | None
    city: str | None
    lead_days: int
    payment_terms: str | None
    notes: str | None
    created_at: datetime


class BatchIn(BaseModel):
    medicine_code: str = Field(min_length=2)
    batch_number: str = Field(min_length=1, max_length=60)
    manufacturing_date: str | None = None
    expiry_date: str = Field(min_length=4, max_length=20)
    available_qty: int = Field(default=0, ge=0)
    reserved_qty: int = Field(default=0, ge=0)
    unit_cost: float = Field(default=0, ge=0)
    supplier_id: int | None = None


class BatchOut(ORMModel):
    id: int
    pharmacy_id: int
    medicine_code: str
    batch_number: str
    manufacturing_date: str | None
    expiry_date: str
    available_qty: int
    reserved_qty: int
    unit_cost: float
    supplier_id: int | None
    source: str
    created_at: datetime


class AdjustmentIn(BaseModel):
    delta: int
    reason: str = Field(min_length=3, max_length=200)
    actor: str = "Pharmacist"


class AdjustmentOut(ORMModel):
    id: int
    pharmacy_id: int
    medicine_code: str
    batch_id: int | None
    delta: int
    reason: str
    actor: str
    created_at: datetime


class PurchaseOrderIn(BaseModel):
    kind: str = Field(default="PURCHASE", pattern="^(PURCHASE|PREORDER)$")
    supplier_id: int | None = None
    supplier_name: str = Field(min_length=2)
    items: list[dict] = Field(default_factory=list)
    expected_date: str | None = None
    notes: str | None = None


class PurchaseOrderStatusIn(BaseModel):
    status: str = Field(min_length=2, max_length=40)
    note: str | None = None
    actor: str = "Pharmacist"


class PurchaseOrderOut(ORMModel):
    id: int
    pharmacy_id: int
    reference: str
    kind: str
    status: str
    supplier_id: int | None
    supplier_name: str
    items: list[dict]
    expected_date: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ReceiveIn(BaseModel):
    actor: str = "Pharmacist"
    batches: list[dict] = Field(default_factory=list)


class PrescriptionIn(BaseModel):
    elder_id: int | None = None
    order_id: int | None = None
    document_name: str = Field(min_length=1, max_length=180)
    extracted: dict = Field(default_factory=dict)
    uncertain_fields: list[str] = Field(default_factory=list)
    share_with_pharmacy: bool = False


class PrescriptionReviewIn(BaseModel):
    status: str = Field(pattern="^(VERIFIED|REJECTED|NEEDS_CLARIFICATION)$")
    reviewer: str = "Pharmacist"
    review_notes: str | None = None
    extracted: dict | None = None


class PrescriptionOut(ORMModel):
    id: int
    pharmacy_id: int
    elder_id: int | None
    order_id: int | None
    reference: str
    document_name: str
    status: str
    extracted: dict
    uncertain_fields: list[str]
    reviewer: str | None
    review_notes: str | None
    reviewed_at: datetime | None
    shared_with_pharmacy: bool
    created_at: datetime


class PolicyIn(BaseModel):
    kind: str = Field(min_length=2, max_length=40)
    title: str = Field(min_length=2, max_length=160)
    content: str = Field(min_length=2)
    requires_legal_review: bool = True
    updated_by: str = "Pharmacist"


class PolicyOut(ORMModel):
    id: int
    pharmacy_id: int
    kind: str
    title: str
    content: str
    version: int
    requires_legal_review: bool
    updated_by: str
    updated_at: datetime


class AuditOut(ORMModel):
    id: int
    pharmacy_id: int
    actor: str
    action: str
    entity: str
    entity_id: str | None
    details: dict
    created_at: datetime


class ConversationIn(BaseModel):
    title: str = "New conversation"
    page: str | None = None
    messages: list[dict] = Field(default_factory=list)


class ConversationOut(ORMModel):
    id: int
    pharmacy_id: int
    title: str
    page: str | None
    messages: list[dict]
    created_at: datetime
    updated_at: datetime


class AgentMessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    page: str | None = None
    language: str = "en-IN"


class AgentMutation(BaseModel):
    """A proposed change that the UI must show and confirm before execution."""

    id: str
    title: str
    description: str
    method: str
    path: str
    body: dict
    details: list[str] = Field(default_factory=list)


class AgentReplyOut(BaseModel):
    reply: str
    intent: str
    page: str | None = None
    facts: dict = Field(default_factory=dict)
    mutation: AgentMutation | None = None
    suggestions: list[str] = Field(default_factory=list)
