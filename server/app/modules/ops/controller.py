"""Business logic for pharmacy operations: inventory, batches, procurement, Rx and audit."""

import re
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.catalog.model import MedicineCatalog, PharmacyMedicinePrice
from app.modules.orders.model import Order, OrderStatus
from app.modules.orders.schema import OrderOut
from app.modules.users.model import Elder, Pharmacy
from app.modules.workspace.model import Stock
from .model import (
    AgentConversation,
    Batch,
    OpsAudit,
    Policy,
    Prescription,
    PurchaseOrder,
    StockAdjustment,
    Supplier,
)
from .schema import (
    AdjustmentIn,
    AuditOut,
    BatchIn,
    BatchOut,
    ConversationIn,
    PolicyIn,
    PrescriptionIn,
    PrescriptionOut,
    PrescriptionReviewIn,
    PurchaseOrderIn,
    PurchaseOrderOut,
    PurchaseOrderStatusIn,
    ReceiveIn,
    SupplierIn,
)

ALLOWED_TRANSITIONS = {
    "REQUESTED": {"SUPPLIER_INQUIRY", "APPROVED", "CANCELLED"},
    "SUPPLIER_INQUIRY": {"AVAILABILITY_CONFIRMED", "CANCELLED"},
    "AVAILABILITY_CONFIRMED": {"AWAITING_CUSTOMER_APPROVAL", "APPROVED", "CANCELLED"},
    "AWAITING_CUSTOMER_APPROVAL": {"PROCUREMENT_INITIATED", "CANCELLED"},
    "APPROVED": {"INCOMING", "CANCELLED"},
    "INCOMING": {"STOCK_RECEIVED", "CANCELLED"},
    "PROCUREMENT_INITIATED": {"STOCK_RECEIVED", "CANCELLED"},
    "STOCK_RECEIVED": {"READY_FOR_FULFILMENT"},
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def audit(db: Session, pharmacy_id: int, actor: str, action: str, entity: str, entity_id=None, details=None) -> None:
    db.add(
        OpsAudit(
            pharmacy_id=pharmacy_id,
            actor=actor,
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id is not None else None,
            details=details or {},
        )
    )


def verify_pharmacy(db: Session, pharmacy_id: int) -> Pharmacy:
    pharmacy = db.get(Pharmacy, pharmacy_id)
    if pharmacy is None:
        raise HTTPException(404, "Pharmacy not found.")
    return pharmacy


def _days_until(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return (date.fromisoformat(value[:10]) - date.today()).days
    except ValueError:
        return None


def _sync_stock(db: Session, pharmacy_id: int, medicine_code: str) -> None:
    total = int(
        db.scalar(
            select(func.coalesce(func.sum(Batch.available_qty), 0)).where(
                Batch.pharmacy_id == pharmacy_id, Batch.medicine_code == medicine_code
            )
        )
        or 0
    )
    row = db.scalar(select(Stock).where(Stock.pharmacy_id == pharmacy_id, Stock.code == medicine_code))
    if row is None:
        db.add(Stock(pharmacy_id=pharmacy_id, code=medicine_code, packs=total))
    else:
        row.packs = total


# ---------------------------------------------------------------------------
# Aggregates
# ---------------------------------------------------------------------------


def _serialized(schema, rows) -> list[dict]:
    """Convert ORM rows to JSON-ready records for untyped aggregate responses."""
    return [schema.model_validate(row).model_dump(mode="json") for row in rows]


def overview(db: Session, pharmacy_id: int) -> dict:
    verify_pharmacy(db, pharmacy_id)
    orders = list(
        db.scalars(select(Order).where(Order.pharmacy_id == pharmacy_id).order_by(Order.created_at.desc()))
    )
    batches = list(db.scalars(select(Batch).where(Batch.pharmacy_id == pharmacy_id)))
    purchases = list(
        db.scalars(
            select(PurchaseOrder)
            .where(PurchaseOrder.pharmacy_id == pharmacy_id)
            .order_by(PurchaseOrder.created_at.desc())
        )
    )
    prescriptions = list(
        db.scalars(
            select(Prescription)
            .where(Prescription.pharmacy_id == pharmacy_id)
            .order_by(Prescription.created_at.desc())
        )
    )
    today = date.today().isoformat()
    low = [b for b in batches if b.available_qty <= 8]
    expiring = [b for b in batches if (_days_until(b.expiry_date) or 999) <= 30]
    revenue = sum(
        o.total_amount_inr
        for o in orders
        if o.status in {OrderStatus.DELIVERED, OrderStatus.OUT_FOR_DELIVERY, OrderStatus.ACCEPTED}
        and o.created_at.date().isoformat() == today
    )
    return {
        "generated_at": _now().isoformat(),
        "kpi": {
            "new_orders": sum(1 for o in orders if o.status == OrderStatus.PLACED),
            "pending_rx": sum(
                1
                for o in orders
                if o.requires_prescription
                and not o.prescription_verified
                and o.status in {OrderStatus.PLACED, OrderStatus.UNDER_REVIEW, OrderStatus.APPROVED}
            ),
            "awaiting_confirmation": sum(1 for o in orders if o.status == OrderStatus.CHANGES_PROPOSED),
            "ready_for_dispatch": sum(1 for o in orders if o.status == OrderStatus.ACCEPTED),
            "out_for_delivery": sum(1 for o in orders if o.status == OrderStatus.OUT_FOR_DELIVERY),
            "today_revenue_inr": round(revenue, 2),
            "low_stock": len(low),
            "expiring_batches": len(expiring),
            "pending_procurement": sum(
                1 for p in purchases if p.status not in {"RECEIVED", "READY_FOR_FULFILMENT", "CANCELLED"}
            ),
        },
        "recent_orders": _serialized(OrderOut, orders[:8]),
        "rx_queue": _serialized(PrescriptionOut, prescriptions[:8]),
        "inventory_alerts": _serialized(BatchOut, low[:8] + expiring[:8]),
        "pending_procurement": _serialized(PurchaseOrderOut, purchases[:8]),
        "activity": _serialized(
            AuditOut,
            db.scalars(
                select(OpsAudit)
                .where(OpsAudit.pharmacy_id == pharmacy_id)
                .order_by(OpsAudit.created_at.desc())
                .limit(12)
            ),
        ),
        "sales_by_day": [
            {
                "date": (date.today() - timedelta(days=offset)).isoformat(),
                "amount_inr": round(
                    sum(
                        o.total_amount_inr
                        for o in orders
                        if o.created_at.date().isoformat() == (date.today() - timedelta(days=offset)).isoformat()
                    ),
                    2,
                ),
            }
            for offset in range(6, -1, -1)
        ],
    }


def customers(db: Session, pharmacy_id: int) -> list[dict]:
    verify_pharmacy(db, pharmacy_id)
    rows = db.execute(
        select(Elder, Order)
        .join(Order, Order.elder_id == Elder.id)
        .where(Order.pharmacy_id == pharmacy_id)
        .order_by(Order.created_at.desc())
    ).all()
    seen: set[int] = set()
    result: list[dict] = []
    for elder, order in rows:
        if elder.id in seen:
            continue
        seen.add(elder.id)
        result.append(
            {
                "id": elder.id,
                "name": elder.name,
                "phone": elder.phone,
                "address": elder.address,
                "preferred_language": elder.preferred_language,
                "last_order_number": order.order_number,
                "last_order_status": order.status.value,
            }
        )
    return result


# ---------------------------------------------------------------------------
# Suppliers
# ---------------------------------------------------------------------------


def list_suppliers(db: Session, pharmacy_id: int) -> list[Supplier]:
    verify_pharmacy(db, pharmacy_id)
    return list(db.scalars(select(Supplier).where(Supplier.pharmacy_id == pharmacy_id).order_by(Supplier.name)))


def create_supplier(db: Session, pharmacy_id: int, body: SupplierIn, actor: str) -> Supplier:
    verify_pharmacy(db, pharmacy_id)
    supplier = Supplier(pharmacy_id=pharmacy_id, **body.model_dump())
    db.add(supplier)
    audit(db, pharmacy_id, actor, "SUPPLIER_CREATED", "supplier", None, {"name": body.name})
    db.commit()
    db.refresh(supplier)
    return supplier


def update_supplier(db: Session, supplier_id: int, body: SupplierIn, actor: str) -> Supplier:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(404, "Supplier not found.")
    for key, value in body.model_dump().items():
        setattr(supplier, key, value)
    audit(db, supplier.pharmacy_id, actor, "SUPPLIER_UPDATED", "supplier", supplier_id)
    db.commit()
    return supplier


# ---------------------------------------------------------------------------
# Batches and stock
# ---------------------------------------------------------------------------


def list_batches(db: Session, pharmacy_id: int, medicine_code: str | None, expiring_days: int | None) -> list[Batch]:
    verify_pharmacy(db, pharmacy_id)
    stmt = select(Batch).where(Batch.pharmacy_id == pharmacy_id)
    if medicine_code:
        stmt = stmt.where(Batch.medicine_code == medicine_code)
    rows = list(db.scalars(stmt.order_by(Batch.expiry_date, Batch.id)))
    if expiring_days is not None:
        rows = [row for row in rows if (_days_until(row.expiry_date) or 999) <= expiring_days]
    return rows


def create_batch(db: Session, pharmacy_id: int, body: BatchIn, actor: str) -> Batch:
    verify_pharmacy(db, pharmacy_id)
    exists = db.scalar(
        select(Batch).where(
            Batch.pharmacy_id == pharmacy_id,
            Batch.medicine_code == body.medicine_code,
            Batch.batch_number == body.batch_number,
        )
    )
    if exists:
        raise HTTPException(409, "This batch number already exists for the medicine.")
    batch = Batch(pharmacy_id=pharmacy_id, source="PHARMACIST_ENTRY", **body.model_dump())
    db.add(batch)
    db.flush()
    db.add(
        StockAdjustment(
            pharmacy_id=pharmacy_id,
            medicine_code=body.medicine_code,
            batch_id=batch.id,
            delta=body.available_qty,
            reason="Opening batch entry",
            actor=actor,
        )
    )
    _sync_stock(db, pharmacy_id, body.medicine_code)
    audit(db, pharmacy_id, actor, "BATCH_CREATED", "batch", batch.id, body.model_dump())
    db.commit()
    db.refresh(batch)
    return batch


def update_batch(db: Session, batch_id: int, body: BatchIn, actor: str) -> Batch:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise HTTPException(404, "Batch not found.")
    old = batch.available_qty
    for key, value in body.model_dump().items():
        setattr(batch, key, value)
    if batch.available_qty < 0 or batch.reserved_qty < 0:
        raise HTTPException(400, "Stock quantities cannot be negative.")
    if batch.available_qty != old:
        db.add(
            StockAdjustment(
                pharmacy_id=batch.pharmacy_id,
                medicine_code=batch.medicine_code,
                batch_id=batch.id,
                delta=batch.available_qty - old,
                reason="Batch quantity edit",
                actor=actor,
            )
        )
    _sync_stock(db, batch.pharmacy_id, batch.medicine_code)
    audit(db, batch.pharmacy_id, actor, "BATCH_UPDATED", "batch", batch_id)
    db.commit()
    return batch


def adjust_batch(db: Session, batch_id: int, body: AdjustmentIn) -> Batch:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise HTTPException(404, "Batch not found.")
    if body.delta == 0:
        raise HTTPException(400, "Adjustment must be a non-zero number of packs.")
    if batch.available_qty + body.delta < 0:
        raise HTTPException(409, "Adjustment would make available stock negative.")
    batch.available_qty += body.delta
    db.add(
        StockAdjustment(
            pharmacy_id=batch.pharmacy_id,
            medicine_code=batch.medicine_code,
            batch_id=batch.id,
            delta=body.delta,
            reason=body.reason,
            actor=body.actor,
        )
    )
    _sync_stock(db, batch.pharmacy_id, batch.medicine_code)
    audit(db, batch.pharmacy_id, body.actor, "STOCK_ADJUSTED", "batch", batch_id, {"delta": body.delta})
    db.commit()
    db.refresh(batch)
    return batch


def stock_history(db: Session, pharmacy_id: int, medicine_code: str | None) -> list[StockAdjustment]:
    verify_pharmacy(db, pharmacy_id)
    stmt = select(StockAdjustment).where(StockAdjustment.pharmacy_id == pharmacy_id)
    if medicine_code:
        stmt = stmt.where(StockAdjustment.medicine_code == medicine_code)
    return list(db.scalars(stmt.order_by(StockAdjustment.created_at.desc()).limit(200)))


def fefo(db: Session, pharmacy_id: int, medicine_code: str, quantity: int) -> dict:
    verify_pharmacy(db, pharmacy_id)
    today = date.today().isoformat()
    rows = list(
        db.scalars(
            select(Batch).where(
                Batch.pharmacy_id == pharmacy_id,
                Batch.medicine_code == medicine_code,
                Batch.available_qty > 0,
            ).order_by(Batch.expiry_date, Batch.id)
        )
    )
    remaining = quantity
    picks: list[dict] = []
    for row in rows:
        if remaining <= 0:
            break
        if row.expiry_date[:10] < today:
            continue
        take = min(row.available_qty, remaining)
        picks.append(
            {
                "batch_id": row.id,
                "batch_number": row.batch_number,
                "expiry_date": row.expiry_date,
                "quantity": take,
            }
        )
        remaining -= take
    return {
        "medicine_code": medicine_code,
        "requested": quantity,
        "allocated": quantity - remaining,
        "shortfall": remaining,
        "method": "FEFO (earliest expiry first; expired batches excluded)",
        "picks": picks,
    }


# ---------------------------------------------------------------------------
# Purchase orders / pre-orders
# ---------------------------------------------------------------------------


def list_purchase_orders(db: Session, pharmacy_id: int, kind: str | None) -> list[PurchaseOrder]:
    verify_pharmacy(db, pharmacy_id)
    stmt = select(PurchaseOrder).where(PurchaseOrder.pharmacy_id == pharmacy_id)
    if kind:
        stmt = stmt.where(PurchaseOrder.kind == kind)
    return list(db.scalars(stmt.order_by(PurchaseOrder.created_at.desc())))


def create_purchase_order(db: Session, pharmacy_id: int, body: PurchaseOrderIn, actor: str) -> PurchaseOrder:
    verify_pharmacy(db, pharmacy_id)
    if body.supplier_id and db.get(Supplier, body.supplier_id) is None:
        raise HTTPException(404, "Supplier not found.")
    count = int(db.scalar(select(PurchaseOrder.id).where(PurchaseOrder.pharmacy_id == pharmacy_id).order_by(PurchaseOrder.id.desc()).limit(1)) or 0)
    reference = f"{'PRE' if body.kind == 'PREORDER' else 'PO'}-{pharmacy_id:02d}-{count + 1:04d}"
    order = PurchaseOrder(
        pharmacy_id=pharmacy_id,
        reference=reference,
        status="REQUESTED",
        created_at=_now(),
        **body.model_dump(),
    )
    db.add(order)
    audit(db, pharmacy_id, actor, "PURCHASE_ORDER_CREATED", "purchase_order", reference, body.model_dump())
    db.commit()
    db.refresh(order)
    return order


def transition_purchase_order(db: Session, order_id: int, body: PurchaseOrderStatusIn) -> PurchaseOrder:
    order = db.get(PurchaseOrder, order_id)
    if order is None:
        raise HTTPException(404, "Purchase order not found.")
    if body.status not in ALLOWED_TRANSITIONS.get(order.status, set()):
        raise HTTPException(409, f"Cannot move from {order.status} to {body.status}.")
    order.status = body.status
    order.updated_at = _now()
    if body.note:
        order.notes = f"{order.notes or ''}\n{body.actor}: {body.note}".strip()
    audit(db, order.pharmacy_id, body.actor, "PURCHASE_ORDER_STATUS", "purchase_order", order_id, {"status": body.status})
    db.commit()
    return order


def receive_purchase_order(db: Session, order_id: int, body: ReceiveIn) -> PurchaseOrder:
    order = db.get(PurchaseOrder, order_id)
    if order is None:
        raise HTTPException(404, "Purchase order not found.")
    if order.status not in {"INCOMING", "STOCK_RECEIVED", "PROCUREMENT_INITIATED", "APPROVED"}:
        raise HTTPException(409, "This purchase order is not ready for goods receipt.")
    for spec in body.batches:
        code = str(spec.get("medicine_code") or "").strip()
        batch_number = str(spec.get("batch_number") or "").strip()
        expiry = str(spec.get("expiry_date") or "").strip()
        qty = int(spec.get("available_qty") or 0)
        if not code or not batch_number or not expiry or qty < 0:
            raise HTTPException(400, "Each batch needs a medicine, batch number, expiry and non-negative quantity.")
        existing = db.scalar(
            select(Batch).where(
                Batch.pharmacy_id == order.pharmacy_id,
                Batch.medicine_code == code,
                Batch.batch_number == batch_number,
            )
        )
        if existing:
            existing.available_qty += qty
            batch_id = existing.id
        else:
            batch = Batch(
                pharmacy_id=order.pharmacy_id,
                medicine_code=code,
                batch_number=batch_number,
                manufacturing_date=spec.get("manufacturing_date"),
                expiry_date=expiry,
                available_qty=qty,
                reserved_qty=0,
                unit_cost=float(spec.get("unit_cost") or 0),
                supplier_id=order.supplier_id,
                source="PURCHASE_ORDER",
            )
            db.add(batch)
            db.flush()
            batch_id = batch.id
        db.add(
            StockAdjustment(
                pharmacy_id=order.pharmacy_id,
                medicine_code=code,
                batch_id=batch_id,
                delta=qty,
                reason=f"Goods receipt {order.reference}",
                actor=body.actor,
            )
        )
        _sync_stock(db, order.pharmacy_id, code)
    order.status = "STOCK_RECEIVED"
    order.updated_at = _now()
    audit(db, order.pharmacy_id, body.actor, "GOODS_RECEIVED", "purchase_order", order.id, {"batches": body.batches})
    db.commit()
    return order


# ---------------------------------------------------------------------------
# Prescriptions
# ---------------------------------------------------------------------------


def list_prescriptions(db: Session, pharmacy_id: int, status: str | None) -> list[Prescription]:
    verify_pharmacy(db, pharmacy_id)
    stmt = select(Prescription).where(Prescription.pharmacy_id == pharmacy_id)
    if status:
        stmt = stmt.where(Prescription.status == status)
    return list(db.scalars(stmt.order_by(Prescription.created_at.desc())))


def create_prescription(db: Session, pharmacy_id: int, body: PrescriptionIn) -> Prescription:
    verify_pharmacy(db, pharmacy_id)
    count = int(
        db.scalar(
            select(Prescription.id)
            .where(Prescription.pharmacy_id == pharmacy_id)
            .order_by(Prescription.id.desc())
            .limit(1)
        )
        or 0
    )
    rx = Prescription(
        pharmacy_id=pharmacy_id,
        reference=f"RX-{pharmacy_id:02d}-{count + 1:04d}",
        status="PENDING",
        created_at=_now(),
        **body.model_dump(),
    )
    db.add(rx)
    audit(db, pharmacy_id, "Customer upload", "PRESCRIPTION_UPLOADED", "prescription", rx.reference)
    db.commit()
    db.refresh(rx)
    return rx


def review_prescription(db: Session, rx_id: int, body: PrescriptionReviewIn) -> Prescription:
    rx = db.get(Prescription, rx_id)
    if rx is None:
        raise HTTPException(404, "Prescription not found.")
    if rx.status != "PENDING":
        raise HTTPException(409, "This prescription has already been reviewed.")
    rx.status = body.status
    rx.reviewer = body.reviewer
    rx.review_notes = body.review_notes
    rx.reviewed_at = _now()
    if body.extracted is not None:
        rx.extracted = body.extracted
    audit(
        db,
        rx.pharmacy_id,
        body.reviewer,
        "PRESCRIPTION_REVIEWED",
        "prescription",
        rx_id,
        {"status": body.status},
    )
    db.commit()
    return rx


# ---------------------------------------------------------------------------
# Policies, audit, assistant conversations
# ---------------------------------------------------------------------------


def list_policies(db: Session, pharmacy_id: int) -> list[Policy]:
    verify_pharmacy(db, pharmacy_id)
    return list(db.scalars(select(Policy).where(Policy.pharmacy_id == pharmacy_id).order_by(Policy.kind)))


def upsert_policy(db: Session, pharmacy_id: int, body: PolicyIn, actor: str) -> Policy:
    verify_pharmacy(db, pharmacy_id)
    row = db.scalar(select(Policy).where(Policy.pharmacy_id == pharmacy_id, Policy.kind == body.kind))
    if row is None:
        row = Policy(pharmacy_id=pharmacy_id, version=1, **body.model_dump())
        db.add(row)
    else:
        row.title = body.title
        row.content = body.content
        row.requires_legal_review = body.requires_legal_review
        row.updated_by = body.updated_by or actor
        row.version += 1
    audit(db, pharmacy_id, actor, "POLICY_SAVED", "policy", body.kind, {"version": row.version})
    db.commit()
    db.refresh(row)
    return row


def list_audit(db: Session, pharmacy_id: int, limit: int) -> list[OpsAudit]:
    verify_pharmacy(db, pharmacy_id)
    return list(
        db.scalars(
            select(OpsAudit)
            .where(OpsAudit.pharmacy_id == pharmacy_id)
            .order_by(OpsAudit.created_at.desc())
            .limit(min(limit, 500))
        )
    )


def list_conversations(db: Session, pharmacy_id: int) -> list[AgentConversation]:
    verify_pharmacy(db, pharmacy_id)
    return list(
        db.scalars(
            select(AgentConversation)
            .where(AgentConversation.pharmacy_id == pharmacy_id)
            .order_by(AgentConversation.updated_at.desc())
        )
    )


def save_conversation(db: Session, pharmacy_id: int, conversation_id: int | None, body: ConversationIn) -> AgentConversation:
    verify_pharmacy(db, pharmacy_id)
    row = db.get(AgentConversation, conversation_id) if conversation_id else None
    if row and row.pharmacy_id != pharmacy_id:
        raise HTTPException(403, "Conversation belongs to another pharmacy.")
    if row is None:
        row = AgentConversation(pharmacy_id=pharmacy_id, **body.model_dump())
        db.add(row)
    else:
        row.title = body.title
        row.page = body.page
        row.messages = body.messages
        row.updated_at = _now()
    db.commit()
    db.refresh(row)
    return row


# ---------------------------------------------------------------------------
# Deterministic pharmacy assistant
# ---------------------------------------------------------------------------


AGENT_SUGGESTIONS = [
    "How many orders are waiting?",
    "Show low stock batches",
    "Which batches expire in 30 days?",
    "Pending prescriptions",
    "Add 10 packs of MED-001 to stock",
    "Raise a purchase order for MED-002 with Shree Pharma Distributors",
]


def _agent_mutation(mutation_id: str, title: str, description: str, method: str, path: str, body: dict, details: list[str]) -> dict:
    return {
        "id": mutation_id,
        "title": title,
        "description": description,
        "method": method,
        "path": path,
        "body": body,
        "details": details,
    }


def agent_reply(db: Session, pharmacy_id: int, message: str, page: str | None, language: str = "en-IN") -> dict:
    """Answer from live records and return (never execute) any proposed mutation."""
    verify_pharmacy(db, pharmacy_id)
    text = " ".join(str(message or "").strip().lower().split())
    if not text:
        raise HTTPException(400, "Ask a question or enter a command.")

    if re.search(r"\b(emergency|chest pain|can't breathe|unconscious|आपतकालीन|आपात)\b", text):
        return {
            "reply": "For urgent symptoms, call local emergency services or go to the nearest emergency department. Sahayak does not diagnose conditions or give medication advice.",
            "intent": "SAFETY", "page": page, "facts": {}, "mutation": None,
            "suggestions": ["Review pending orders", "Show low stock batches"],
        }

    batches = list(db.scalars(select(Batch).where(Batch.pharmacy_id == pharmacy_id)))
    orders = list(db.scalars(select(Order).where(Order.pharmacy_id == pharmacy_id)))
    prescriptions = list(db.scalars(select(Prescription).where(Prescription.pharmacy_id == pharmacy_id)))
    order_states = [order.status.value if hasattr(order.status, "value") else str(order.status) for order in orders]

    def summary() -> str:
        new = order_states.count("PLACED")
        review = order_states.count("UNDER_REVIEW")
        accepted = order_states.count("ACCEPTED")
        pending_rx = sum(1 for rx in prescriptions if rx.status == "PENDING")
        low = sum(1 for batch in batches if batch.available_qty <= 8)
        return (
            f"You have {new} new order(s), {review} under review, {accepted} accepted, "
            f"{pending_rx} prescription(s) awaiting verification and {low} batch(es) at or below eight packs. "
            "All figures come from the live demo database."
        )

    code_match = re.search(r"\b(med-\d{3})\b", text)
    number_match = re.search(r"\b(\d{1,3})\b", text)
    if re.search(r"\b(add|increase|receive|top up|जोड़|वाढवा)\b", text) and code_match:
        code = code_match.group(1).upper()
        batch = next(
            (item for item in batches if item.medicine_code.upper() == code and _days_until(item.expiry_date) > 0),
            None,
        )
        quantity = int(number_match.group(1)) if number_match else 1
        if batch is None:
            return {
                "reply": f"No active batch was found for {code}. Add a batch on the Inventory page before adjusting stock.",
                "intent": "STOCK_LOOKUP", "page": "inventory", "facts": {"code": code},
                "mutation": None, "suggestions": ["Show low stock batches"],
            }
        return {
            "reply": f"I found batch {batch.batch_number} for {code}. Confirm this stock adjustment before it is recorded.",
            "intent": "ADJUST_STOCK", "page": "inventory",
            "facts": {"batch_id": batch.id, "code": code, "quantity": quantity, "current": batch.available_qty},
            "mutation": _agent_mutation(
                f"stock-{batch.id}-{quantity}", "Adjust recorded stock",
                f"Increase available stock for {code}, batch {batch.batch_number}, by {quantity} packs.",
                "POST", f"/api/ops/batches/{batch.id}/adjust",
                {"delta": quantity, "reason": "Pharmacist assistant adjustment", "actor": "Assistant (confirmed by pharmacist)"},
                [f"Medicine: {code}", f"Batch: {batch.batch_number}", f"Current available: {batch.available_qty} packs", f"Change: +{quantity} packs"],
            ),
            "suggestions": [],
        }

    if re.search(r"\b(reduce|decrease|remove|deduct|कमी|वजा)\b", text) and code_match:
        code = code_match.group(1).upper()
        batch = next((item for item in batches if item.medicine_code.upper() == code), None)
        quantity = int(number_match.group(1)) if number_match else 1
        if batch is None:
            return {"reply": f"No batch was found for {code}.", "intent": "STOCK_LOOKUP", "page": "inventory", "facts": {"code": code}, "mutation": None, "suggestions": []}
        if quantity > batch.available_qty:
            return {"reply": f"Only {batch.available_qty} packs are available in {batch.batch_number}; I cannot reduce {quantity}.", "intent": "STOCK_BLOCKED", "page": "inventory", "facts": {"code": code}, "mutation": None, "suggestions": []}
        return {
            "reply": f"Confirm a reduction of {quantity} packs from batch {batch.batch_number}.",
            "intent": "ADJUST_STOCK", "page": "inventory",
            "facts": {"batch_id": batch.id, "code": code, "quantity": quantity, "current": batch.available_qty},
            "mutation": _agent_mutation(
                f"stock-{batch.id}-{quantity}", "Adjust recorded stock",
                f"Reduce available stock for {code}, batch {batch.batch_number}, by {quantity} packs.",
                "POST", f"/api/ops/batches/{batch.id}/adjust",
                {"delta": -quantity, "reason": "Pharmacist assistant adjustment", "actor": "Assistant (confirmed by pharmacist)"},
                [f"Medicine: {code}", f"Batch: {batch.batch_number}", f"Current available: {batch.available_qty} packs", f"Change: -{quantity} packs"],
            ),
            "suggestions": [],
        }

    if re.search(r"\b(purchase order|pre-?order|po|raise|indent)\b", text) and code_match:
        supplier = next(
            (item for item in db.scalars(select(Supplier).where(Supplier.pharmacy_id == pharmacy_id)) if item.name.lower() in text),
            None,
        )
        if supplier is None:
            supplier = db.scalar(select(Supplier).where(Supplier.pharmacy_id == pharmacy_id).order_by(Supplier.name))
        code = code_match.group(1).upper()
        quantity = int(number_match.group(1)) if number_match else 1
        kind = "PREORDER" if "pre-order" in text or "preorder" in text else "PURCHASE"
        if supplier is None:
            return {"reply": "Add a supplier before raising a purchase order.", "intent": "SUPPLIER_REQUIRED", "page": "suppliers", "facts": {}, "mutation": None, "suggestions": []}
        return {
            "reply": f"I prepared a {kind.lower()} draft for {code} from {supplier.name}. Confirm before it is recorded.",
            "intent": "CREATE_PURCHASE_ORDER", "page": "pre-orders" if kind == "PREORDER" else "procurement",
            "facts": {"code": code, "quantity": quantity, "supplier": supplier.name},
            "mutation": _agent_mutation(
                f"po-{code}-{quantity}", "Create purchase order",
                f"Record a {kind.lower()} for {quantity} pack(s) of {code} with {supplier.name}.",
                "POST", f"/api/ops/pharmacies/{pharmacy_id}/purchase-orders",
                {"kind": kind, "supplier_id": supplier.id, "supplier_name": supplier.name,
                 "items": [{"medicine_code": code, "quantity": quantity}],
                 "notes": "Prepared by pharmacist assistant; confirmed in UI."},
                [f"Supplier: {supplier.name}", f"Medicine: {code}", f"Quantity: {quantity} pack(s)", f"Type: {kind}"],
            ),
            "suggestions": [],
        }

    if re.search(r"\b(verify|approve|accept|reject|clarify)\b", text) and re.search(r"rx-?\d+", text):
        raw = re.search(r"rx-?\d+", text).group(0)
        rx = next(
            (item for item in prescriptions
             if item.reference.lower().replace("-", "") == raw.replace("-", "")
             or item.reference.lower().endswith(raw.replace("rx", "").lstrip("-"))),
            None,
        )
        if rx is None:
            return {"reply": "I could not find that prescription reference.", "intent": "RX_LOOKUP", "page": "prescriptions", "facts": {}, "mutation": None, "suggestions": []}
        status = "REJECTED" if "reject" in text else "NEEDS_CLARIFICATION" if "clarif" in text else "VERIFIED"
        return {
            "reply": f"Confirm the {status.lower().replace('_', ' ')} decision for {rx.reference}.",
            "intent": "REVIEW_PRESCRIPTION", "page": "prescriptions",
            "facts": {"reference": rx.reference, "patient": rx.extracted.get("patient") or "unknown"},
            "mutation": _agent_mutation(
                f"rx-{rx.id}-{status}", "Review prescription",
                f"Mark {rx.reference} as {status.lower().replace('_', ' ')}.",
                "POST", f"/api/ops/prescriptions/{rx.id}/review",
                {"status": status, "reviewer": "Assistant (confirmed by pharmacist)", "review_notes": "Reviewed through pharmacy assistant; verified in UI."},
                [f"Reference: {rx.reference}", f"Patient: {rx.extracted.get('patient') or 'unknown'}", f"Decision: {status}"],
            ),
            "suggestions": [],
        }

    if "low stock" in text or "कम स्टॉक" in text or "कमी स्टॉक" in text:
        low = [item for item in batches if item.available_qty <= 8]
        return {
            "reply": f"{len(low)} batch(es) are at or below eight packs. The Inventory page has the full list with batch numbers and expiries.",
            "intent": "LOW_STOCK", "page": "inventory",
            "facts": {"batches": [{"id": item.id, "code": item.medicine_code, "batch": item.batch_number, "qty": item.available_qty} for item in low[:10]]},
            "mutation": None, "suggestions": ["Add 10 packs of MED-001 to stock", "Raise a purchase order for MED-002 with Shree Pharma Distributors"],
        }

    if re.search(r"expir", text) or "एक्सपायर" in text:
        match = re.search(r"\b(\d{1,3})\s*day", text)
        days = int(match.group(1)) if match else 30
        expiring = [item for item in batches if (_days_until(item.expiry_date) or 999) <= days]
        return {
            "reply": f"{len(expiring)} batch(es) expire within {days} days. Expired batches are excluded from FEFO picks.",
            "intent": "EXPIRY", "page": "inventory",
            "facts": {"batches": [{"id": item.id, "code": item.medicine_code, "batch": item.batch_number, "expiry": item.expiry_date} for item in expiring[:10]]},
            "mutation": None, "suggestions": ["Show low stock batches"],
        }

    if re.search(r"\b(prescription|rx|नुसखा|प्रिस्क्रिप्शन)\b", text):
        pending = [item for item in prescriptions if item.status == "PENDING"]
        return {
            "reply": f"{len(pending)} prescription(s) are awaiting review. Open the Prescription desk to inspect extracted fields and uncertainty flags.",
            "intent": "PRESCRIPTIONS", "page": "prescriptions",
            "facts": {"pending": [{"reference": item.reference, "patient": item.extracted.get("patient")} for item in pending[:10]]},
            "mutation": None, "suggestions": ["Verify prescription RX-01-0001"],
        }

    if re.search(r"\b(order|dispatch|delivery|ऑर्डर)\b", text):
        counts = {state: order_states.count(state) for state in sorted(set(order_states))}
        readable = ", ".join(f"{state.replace('_', ' ').title()} {count}" for state, count in counts.items())
        return {
            "reply": f"Order states in this pharmacy: {readable or 'none recorded'}. Open Orders to act on a specific ticket.",
            "intent": "ORDERS", "page": "orders", "facts": {"counts": counts}, "mutation": None,
            "suggestions": ["How many orders are waiting?", "Pending prescriptions"],
        }

    if re.search(r"\b(supplier|विक्रेता)\b", text):
        suppliers = list(db.scalars(select(Supplier).where(Supplier.pharmacy_id == pharmacy_id).order_by(Supplier.name)))
        return {
            "reply": f"{len(suppliers)} supplier(s) are recorded. Rates and lead times are synthetic demo values.",
            "intent": "SUPPLIERS", "page": "suppliers",
            "facts": {"suppliers": [{"id": item.id, "name": item.name, "lead_days": item.lead_days} for item in suppliers]},
            "mutation": None, "suggestions": [summary()],
        }

    if re.search(r"\b(policy|policies|नीति)\b", text):
        policies = list(db.scalars(select(Policy).where(Policy.pharmacy_id == pharmacy_id).order_by(Policy.kind)))
        return {
            "reply": f"{len(policies)} local policy entries are recorded. Each version and legal-review flag is shown on the Policies page.",
            "intent": "POLICIES", "page": "policies",
            "facts": {"policies": [{"kind": item.kind, "version": item.version, "title": item.title} for item in policies]},
            "mutation": None, "suggestions": ["How many orders are waiting?"],
        }

    return {
        "reply": summary(),
        "intent": "SUMMARY", "page": page or "dashboard",
        "facts": {}, "mutation": None, "suggestions": AGENT_SUGGESTIONS[:4],
    }


# ---------------------------------------------------------------------------
# Idempotent demo seeding (labelled as synthetic in the UI)
# ---------------------------------------------------------------------------


def seed_ops(db: Session) -> None:
    """Seed clearly synthetic operational records once, preserving user edits."""
    from app.config.database import SessionLocal  # local import avoids circular startup import

    pharmacies = list(db.scalars(select(Pharmacy).order_by(Pharmacy.id)))
    codes = list(db.scalars(select(MedicineCatalog.code).order_by(MedicineCatalog.id).limit(8)))
    if not pharmacies or not codes:
        return
    for pharmacy in pharmacies:
        if not db.scalar(select(Supplier.id).where(Supplier.pharmacy_id == pharmacy.id).limit(1)):
            for index, name in enumerate(
                ["Shree Pharma Distributors", "Nagpur Medical Depot", "Vidarbha Healthcare Supply"]
            ):
                db.add(
                    Supplier(
                        pharmacy_id=pharmacy.id,
                        name=name,
                        contact_person=["A. Joshi", "M. Kulkarni", "S. Rao"][index],
                        phone=f"+91-98{100 + index}-000{index}",
                        city="Nagpur",
                        lead_days=[2, 4, 3][index],
                        payment_terms=["15 days", "Cash on delivery", "30 days"][index],
                        notes="Seeded demo supplier — rates and lead times are synthetic.",
                    )
                )
        db.flush()
        suppliers = list(db.scalars(select(Supplier).where(Supplier.pharmacy_id == pharmacy.id)))
        for index, code in enumerate(codes):
            for batch_index, (offset, qty) in enumerate([(210, 18), (45, 12)]):
                batch_number = f"DEMO-{code[-3:]}-{index + 1}-{batch_index + 1}"
                if db.scalar(
                    select(Batch.id).where(
                        Batch.pharmacy_id == pharmacy.id,
                        Batch.medicine_code == code,
                        Batch.batch_number == batch_number,
                    )
                ):
                    continue
                db.add(
                    Batch(
                        pharmacy_id=pharmacy.id,
                        medicine_code=code,
                        batch_number=batch_number,
                        manufacturing_date=(date.today() - timedelta(days=400 - offset)).isoformat(),
                        expiry_date=(date.today() + timedelta(days=offset)).isoformat(),
                        available_qty=qty if batch_index == 0 else max(0, qty - 6),
                        reserved_qty=2 if batch_index == 0 else 0,
                        unit_cost=90 + index * 7.5,
                        supplier_id=suppliers[index % len(suppliers)].id if suppliers else None,
                        source="DEMO_SEED",
                    )
                )
        db.flush()
        for code in codes[: len(codes) // 2]:
            _sync_stock(db, pharmacy.id, code)
        if not db.scalar(select(Policy.id).where(Policy.pharmacy_id == pharmacy.id).limit(1)):
            for kind, title, content in [
                ("DISPENSING", "Dispensing checks", "Verify the prescription and patient identity before dispensing."),
                ("RESTRICTED_MEDS", "Restricted medicines", "Schedule X medicines are blocked in the assistant. Other scheduled drugs need pharmacist verification."),
                ("CANCELLATION", "Cancellation", "An order can be cancelled before it is accepted for dispensing."),
                ("RETURN", "Returns", "Return requests are reviewed by the pharmacist; legal requirements need review."),
                ("DELIVERY", "Local delivery", "Delivery is handled by the pharmacy's own representative. Payments are collected on delivery."),
                ("PRIVACY", "Privacy", "Use only the minimum patient information needed for dispensing and delivery."),
            ]:
                db.add(
                    Policy(
                        pharmacy_id=pharmacy.id,
                        kind=kind,
                        title=title,
                        content=content + " Prototype policy — confirm with legal counsel before production use.",
                        requires_legal_review=True,
                    )
                )
        if not db.scalar(select(Prescription.id).where(Prescription.pharmacy_id == pharmacy.id).limit(1)):
            elder = db.scalar(select(Elder).order_by(Elder.id).limit(1))
            db.add(
                Prescription(
                    pharmacy_id=pharmacy.id,
                    elder_id=elder.id if elder else None,
                    reference=f"RX-{pharmacy.id:02d}-0001",
                    document_name="demo-prescription.pdf",
                    status="PENDING",
                    extracted={
                        "patient": elder.name if elder else "Demo patient",
                        "doctor": "Dr. A. Mehta (unclear)",
                        "medicines": [{"name": "Telma 40", "strength": "40 mg", "quantity": "15 tablets"}],
                        "date": date.today().isoformat(),
                    },
                    uncertain_fields=["doctor", "strength"],
                )
            )
    db.commit()
