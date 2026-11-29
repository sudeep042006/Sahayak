"""HTTP routes for orders, explicit UI confirmation, pharmacist review, and audit logs."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.modules.orders import controller
from app.modules.orders.model import OrderStatus
from app.modules.orders.schema import (
    AuditLogOut,
    OrderAcceptIn,
    OrderActionActorIn,
    OrderConfirmIn,
    OrderCreateDraftIn,
    OrderDraftPatchIn,
    OrderItemIn,
    OrderOut,
    OrderRejectIn,
    PharmacistReviewIn,
    SubstitutionDecisionIn,
    SubstitutionProposeIn,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.get("", response_model=list[OrderOut])
def list_orders(
    elder_id: int | None = Query(default=None),
    pharmacy_id: int | None = Query(default=None),
    status: OrderStatus | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[OrderOut]:
    """List orders with optional filters."""
    return controller.list_orders(db, elder_id=elder_id, pharmacy_id=pharmacy_id, order_status=status)


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, db: Session = Depends(get_db)) -> OrderOut:
    """Retrieve a single order with items, substitutions, and audit logs."""
    return controller.get_order_or_404(db, order_id)


@router.post("/draft", response_model=OrderOut)
def create_draft(payload: OrderCreateDraftIn, db: Session = Depends(get_db)) -> OrderOut:
    """Create a DRAFT order from UI."""
    return controller.create_draft_order(db, payload)


@router.patch("/{order_id}", response_model=OrderOut)
@router.put("/{order_id}", response_model=OrderOut)
def patch_draft(
    order_id: int, payload: OrderDraftPatchIn, db: Session = Depends(get_db)
) -> OrderOut:
    """Update DRAFT order fields before confirmation."""
    return controller.patch_draft_order(db, order_id, payload)


@router.post("/{order_id}/items", response_model=OrderOut)
def add_draft_item(
    order_id: int, payload: OrderItemIn, db: Session = Depends(get_db)
) -> OrderOut:
    """Add an item to an existing DRAFT order (enforces drug schedule rules)."""
    return controller.add_item_to_draft(db, order_id, payload)


@router.post("/{order_id}/confirm", response_model=OrderOut)
def confirm_order(
    order_id: int, payload: OrderConfirmIn, db: Session = Depends(get_db)
) -> OrderOut:
    """Explicit on-screen confirmation transitioning DRAFT -> PLACED."""
    return controller.confirm_order(db, order_id, payload)


@router.post("/{order_id}/review", response_model=OrderOut)
def start_review(
    order_id: int, payload: PharmacistReviewIn, db: Session = Depends(get_db)
) -> OrderOut:
    """Pharmacist starts reviewing a placed order (PLACED -> UNDER_REVIEW)."""
    return controller.start_pharmacist_review(db, order_id, payload)


@router.post("/{order_id}/propose-change", response_model=OrderOut)
def propose_change(
    order_id: int, payload: SubstitutionProposeIn, db: Session = Depends(get_db)
) -> OrderOut:
    """Pharmacist proposes a medicine substitution (UNDER_REVIEW -> CHANGES_PROPOSED)."""
    return controller.propose_substitution(db, order_id, payload)


@router.post("/{order_id}/approve-change", response_model=OrderOut)
def approve_change(
    order_id: int, payload: SubstitutionDecisionIn, db: Session = Depends(get_db)
) -> OrderOut:
    """Elder or consent-linked family approves/declines proposed substitution."""
    return controller.approve_or_reject_change(db, order_id, payload)


@router.post("/{order_id}/accept", response_model=OrderOut)
def accept_order(
    order_id: int, payload: OrderAcceptIn, db: Session = Depends(get_db)
) -> OrderOut:
    """Pharmacist accepts order after review and substitution approvals."""
    return controller.accept_order(db, order_id, payload)


@router.post("/{order_id}/dispatch", response_model=OrderOut)
def dispatch_order(
    order_id: int, payload: OrderActionActorIn, db: Session = Depends(get_db)
) -> OrderOut:
    """Pharmacist marks accepted order as OUT_FOR_DELIVERY."""
    return controller.dispatch_order(db, order_id, payload)


@router.post("/{order_id}/deliver", response_model=OrderOut)
def deliver_order(
    order_id: int, payload: OrderActionActorIn, db: Session = Depends(get_db)
) -> OrderOut:
    """Mark order DELIVERED upon Cash or UPI collection on delivery."""
    return controller.deliver_order(db, order_id, payload)


@router.post("/{order_id}/reject", response_model=OrderOut)
def reject_order(
    order_id: int, payload: OrderRejectIn, db: Session = Depends(get_db)
) -> OrderOut:
    """Reject order with recorded reason."""
    return controller.reject_order(db, order_id, payload)


@router.get("/{order_id}/audit", response_model=list[AuditLogOut])
def get_order_audit(order_id: int, db: Session = Depends(get_db)) -> list[AuditLogOut]:
    """Get immutable audit trail for an order."""
    return controller.get_order_audit_logs(db, order_id)

