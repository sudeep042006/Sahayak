"""HTTP routes for the pharmacy operations workspaces."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.modules.realtime import hub
from . import controller
from .schema import (
    AdjustmentIn,
    AdjustmentOut,
    AgentMessageIn,
    AgentReplyOut,
    AuditOut,
    BatchIn,
    BatchOut,
    ConversationIn,
    ConversationOut,
    PolicyIn,
    PolicyOut,
    PrescriptionIn,
    PrescriptionOut,
    PrescriptionReviewIn,
    PurchaseOrderIn,
    PurchaseOrderOut,
    PurchaseOrderStatusIn,
    ReceiveIn,
    SupplierIn,
    SupplierOut,
)

router = APIRouter(prefix="/api/ops", tags=["pharmacy-operations"])


@router.get("/pharmacies/{pid}/overview")
async def overview(pid: int, db: Session = Depends(get_db)) -> dict:
    return controller.overview(db, pid)


@router.get("/pharmacies/{pid}/customers")
async def customers(pid: int, db: Session = Depends(get_db)) -> list[dict]:
    return controller.customers(db, pid)


@router.post("/pharmacies/{pid}/agent", response_model=AgentReplyOut)
async def agent(pid: int, body: AgentMessageIn, db: Session = Depends(get_db)) -> dict:
    """Read live records and propose, but never execute, a mutation."""
    return controller.agent_reply(db, pid, body.message, body.page, body.language)


@router.get("/pharmacies/{pid}/suppliers", response_model=list[SupplierOut])
async def suppliers(pid: int, db: Session = Depends(get_db)):
    return controller.list_suppliers(db, pid)


@router.post("/pharmacies/{pid}/suppliers", response_model=SupplierOut)
async def create_supplier(pid: int, body: SupplierIn, db: Session = Depends(get_db)):
    result = controller.create_supplier(db, pid, body, "Pharmacist")
    await hub.publish("supplier.created", {"id": result.id, "name": result.name}, pharmacy_id=pid)
    return result


@router.patch("/suppliers/{sid}", response_model=SupplierOut)
async def update_supplier(sid: int, body: SupplierIn, db: Session = Depends(get_db)):
    result = controller.update_supplier(db, sid, body, "Pharmacist")
    await hub.publish("supplier.updated", {"id": result.id}, pharmacy_id=result.pharmacy_id)
    return result


@router.get("/pharmacies/{pid}/batches", response_model=list[BatchOut])
async def batches(
    pid: int,
    medicine_code: str | None = Query(default=None),
    expiring_days: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return controller.list_batches(db, pid, medicine_code, expiring_days)


@router.post("/pharmacies/{pid}/batches", response_model=BatchOut)
async def create_batch(pid: int, body: BatchIn, db: Session = Depends(get_db)):
    result = controller.create_batch(db, pid, body, "Pharmacist")
    await hub.publish("inventory.batch_created", {"id": result.id}, pharmacy_id=pid)
    return result


@router.patch("/batches/{bid}", response_model=BatchOut)
async def update_batch(bid: int, body: BatchIn, db: Session = Depends(get_db)):
    result = controller.update_batch(db, bid, body, "Pharmacist")
    await hub.publish("inventory.updated", {"id": result.id}, pharmacy_id=result.pharmacy_id)
    return result


@router.post("/batches/{bid}/adjust", response_model=BatchOut)
async def adjust_batch(bid: int, body: AdjustmentIn, db: Session = Depends(get_db)):
    result = controller.adjust_batch(db, bid, body)
    await hub.publish(
        "inventory.adjusted",
        {"id": result.id, "delta": body.delta},
        pharmacy_id=result.pharmacy_id,
    )
    return result


@router.get("/pharmacies/{pid}/stock-history", response_model=list[AdjustmentOut])
async def stock_history(
    pid: int, medicine_code: str | None = Query(default=None), db: Session = Depends(get_db)
):
    return controller.stock_history(db, pid, medicine_code)


@router.get("/pharmacies/{pid}/fefo")
async def fefo(pid: int, code: str, quantity: int = 1, db: Session = Depends(get_db)) -> dict:
    return controller.fefo(db, pid, code, quantity)


@router.get("/pharmacies/{pid}/purchase-orders", response_model=list[PurchaseOrderOut])
async def purchase_orders(
    pid: int, kind: str | None = Query(default=None), db: Session = Depends(get_db)
):
    return controller.list_purchase_orders(db, pid, kind)


@router.post("/pharmacies/{pid}/purchase-orders", response_model=PurchaseOrderOut)
async def create_purchase_order(pid: int, body: PurchaseOrderIn, db: Session = Depends(get_db)):
    result = controller.create_purchase_order(db, pid, body, "Pharmacist")
    await hub.publish("procurement.created", {"id": result.id, "reference": result.reference}, pharmacy_id=pid)
    return result


@router.post("/purchase-orders/{oid}/status", response_model=PurchaseOrderOut)
async def purchase_order_status(oid: int, body: PurchaseOrderStatusIn, db: Session = Depends(get_db)):
    result = controller.transition_purchase_order(db, oid, body)
    await hub.publish("procurement.status", {"id": result.id, "status": result.status}, pharmacy_id=result.pharmacy_id)
    return result


@router.post("/purchase-orders/{oid}/receive", response_model=PurchaseOrderOut)
async def receive_purchase_order(oid: int, body: ReceiveIn, db: Session = Depends(get_db)):
    result = controller.receive_purchase_order(db, oid, body)
    await hub.publish("procurement.received", {"id": result.id}, pharmacy_id=result.pharmacy_id)
    await hub.publish("inventory.updated", {"source": "goods_received"}, pharmacy_id=result.pharmacy_id)
    return result


@router.get("/pharmacies/{pid}/prescriptions", response_model=list[PrescriptionOut])
async def prescriptions(
    pid: int, status: str | None = Query(default=None), db: Session = Depends(get_db)
):
    return controller.list_prescriptions(db, pid, status)


@router.post("/pharmacies/{pid}/prescriptions", response_model=PrescriptionOut)
async def create_prescription(pid: int, body: PrescriptionIn, db: Session = Depends(get_db)):
    result = controller.create_prescription(db, pid, body)
    await hub.publish("prescription.uploaded", {"id": result.id, "reference": result.reference}, pharmacy_id=pid)
    return result


@router.post("/prescriptions/{rid}/review", response_model=PrescriptionOut)
async def review_prescription(rid: int, body: PrescriptionReviewIn, db: Session = Depends(get_db)):
    result = controller.review_prescription(db, rid, body)
    await hub.publish(
        "prescription.reviewed",
        {"id": result.id, "status": result.status},
        pharmacy_id=result.pharmacy_id,
        elder_id=result.elder_id,
    )
    return result


@router.get("/pharmacies/{pid}/policies", response_model=list[PolicyOut])
async def policies(pid: int, db: Session = Depends(get_db)):
    return controller.list_policies(db, pid)


@router.post("/pharmacies/{pid}/policies", response_model=PolicyOut)
async def save_policy(pid: int, body: PolicyIn, db: Session = Depends(get_db)):
    result = controller.upsert_policy(db, pid, body, body.updated_by or "Pharmacist")
    await hub.publish("policy.updated", {"id": result.id, "version": result.version}, pharmacy_id=pid)
    return result


@router.get("/pharmacies/{pid}/audit", response_model=list[AuditOut])
async def audit(pid: int, limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)) -> list:
    return controller.list_audit(db, pid, limit)


@router.get("/pharmacies/{pid}/agent-conversations", response_model=list[ConversationOut])
async def conversations(pid: int, db: Session = Depends(get_db)):
    return controller.list_conversations(db, pid)


@router.post("/pharmacies/{pid}/agent-conversations", response_model=ConversationOut)
async def save_conversation(
    pid: int,
    body: ConversationIn,
    conversation_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    result = controller.save_conversation(db, pid, conversation_id, body)
    await hub.publish(
        "agent.conversation_saved",
        {"id": result.id},
        pharmacy_id=pid,
        conversation_id=result.id,
    )
    return result
