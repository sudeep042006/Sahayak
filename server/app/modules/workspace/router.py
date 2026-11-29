from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.config.database import get_db
from app.modules.users.controller import get_elder_or_404, get_pharmacy_or_404
from app.modules.catalog.controller import get_medicine_or_404
from app.modules.catalog.model import PharmacyMedicinePrice
from app.modules.orders.model import Order, OrderStatus
from .controller import change_medicine, personal_medicine, set_stock
from .model import HealthEntry, Routine, Stock, Purchase, Receipt
from .schema import ProfileIn, NoteIn, MedicineChange, RoutineIn, PurchaseIn, StockIn, LocationIn

router = APIRouter(prefix="/api/workspace", tags=["workspace"])


@router.get("/customer/{eid}")
def customer(eid: int, db: Session = Depends(get_db)):
    get_elder_or_404(db, eid)
    return {"entries": list(db.scalars(select(HealthEntry).where(HealthEntry.elder_id == eid).order_by(HealthEntry.id.desc()))),
            "routines": list(db.scalars(select(Routine).where(Routine.elder_id == eid).order_by(Routine.at))),
            "receipts": list(db.scalars(select(Receipt).join(Order).where(Order.elder_id == eid)))}


@router.post("/customer/{eid}/profile")
def profile(eid: int, body: ProfileIn, db: Session = Depends(get_db)):
    elder = get_elder_or_404(db, eid)
    elder.name, elder.address, elder.phone = body.name, body.address, body.phone
    db.commit()
    return {"saved": True}


@router.post("/customer/{eid}/notes")
def notes(eid: int, body: NoteIn, db: Session = Depends(get_db)):
    get_elder_or_404(db, eid)
    db.add(HealthEntry(elder_id=eid, **body.model_dump()))
    db.commit()
    return {"saved": True}


@router.post("/customer/{eid}/medicines")
def medicines(eid: int, body: MedicineChange, db: Session = Depends(get_db)):
    get_elder_or_404(db, eid)
    return change_medicine(db, eid, body)


@router.post("/customer/{eid}/routines")
def routines(eid: int, body: RoutineIn, db: Session = Depends(get_db)):
    if not personal_medicine(db, eid, body.code):
        raise HTTPException(404, "Add the medicine to your box first.")
    row = db.scalar(select(Routine).where(Routine.elder_id == eid, Routine.code == body.code, Routine.at == body.at))
    if row:
        row.quantity = body.quantity
    else:
        db.add(Routine(elder_id=eid, **body.model_dump()))
    db.commit()
    return {"saved": True}


@router.get("/pharmacy/{pid}")
def pharmacy(pid: int, db: Session = Depends(get_db)):
    get_pharmacy_or_404(db, pid)
    return {"stock": list(db.scalars(select(Stock).where(Stock.pharmacy_id == pid))),
            "purchases": list(db.scalars(select(Purchase).where(Purchase.pharmacy_id == pid).order_by(Purchase.id.desc()))),
            "receipts": list(db.scalars(select(Receipt).join(Order).where(Order.pharmacy_id == pid)))}


@router.post("/pharmacy/{pid}/location")
def location(pid: int, body: LocationIn, db: Session = Depends(get_db)):
    shop = get_pharmacy_or_404(db, pid)
    shop.address, shop.distance_km = body.address, body.distance_km
    db.commit()
    return {"saved": True}


@router.post("/pharmacy/{pid}/stock")
def stock(pid: int, body: StockIn, db: Session = Depends(get_db)):
    get_pharmacy_or_404(db, pid)
    set_stock(db, pid, body)
    db.commit()
    return {"saved": True}


@router.post("/pharmacy/{pid}/purchases")
def purchases(pid: int, body: PurchaseIn, db: Session = Depends(get_db)):
    get_pharmacy_or_404(db, pid)
    get_medicine_or_404(db, body.code)
    db.add(Purchase(pharmacy_id=pid, code=body.code, packs=body.packs, supplier=body.supplier,
                    status="Approved" if body.auto_approve else "Pending"))
    db.commit()
    return {"saved": True}


@router.post("/pharmacy/{pid}/purchases/{number}/advance")
def advance(pid: int, number: int, expected: str = Query(pattern="^(Pending|Approved)$"), db: Session = Depends(get_db)):
    row = db.get(Purchase, number)
    if not row or row.pharmacy_id != pid:
        raise HTTPException(404, "Purchase not found.")
    changed = db.execute(update(Purchase).where(Purchase.id == number, Purchase.status == expected).values(
        status="Received" if expected == "Approved" else "Approved"))
    if not changed.rowcount:
        raise HTTPException(409, "This purchase has already changed.")
    if expected == "Approved":
        stock = db.scalar(select(Stock).where(Stock.pharmacy_id == pid, Stock.code == row.code).with_for_update())
        price = db.scalar(select(PharmacyMedicinePrice).where(PharmacyMedicinePrice.pharmacy_id == pid, PharmacyMedicinePrice.medicine_code == row.code))
        med = get_medicine_or_404(db, row.code)
        set_stock(db, pid, StockIn(code=row.code, packs=(stock.packs if stock else 0) + row.packs, price=price.price_inr if price else med.price_inr))
    db.commit()
    return {"saved": True}


@router.post("/pharmacy/{pid}/payments/{oid}")
def collect(pid: int, oid: int, db: Session = Depends(get_db)):
    order = db.get(Order, oid)
    if not order or order.pharmacy_id != pid or order.status != OrderStatus.DELIVERED:
        raise HTTPException(409, "Only delivered orders can be marked paid.")
    if not db.get(Receipt, oid):
        db.add(Receipt(order_id=oid, amount=order.total_amount_inr, method=order.payment_method.value))
        db.commit()
    return {"saved": True}


class AssistantQuery(BaseModel):
    question: str = Field(min_length=1,max_length=800)
    page: str = Field(default="Overview",max_length=64)


@router.post("/pharmacy/{pid}/assistant")
async def assistant(pid: int, body: AssistantQuery, db: Session = Depends(get_db)):
    """Retrieve a scoped operational view. Procurement proposals require review."""
    from app.config.settings import settings
    from app.modules.voice.controller import _effective_openrouter_key
    import httpx
    import json
    get_pharmacy_or_404(db,pid)
    question = body.question.casefold()
    if any(word in question for word in ("purchase","procure","reorder")):
        tool = "prepare_reorder"
    elif any(word in question for word in ("stock","inventory")):
        tool = "low_stock"
    elif any(word in question for word in ("order","prescription","pending")):
        tool = "order_queue"
    elif any(word in question for word in ("payment","sales","revenue")):
        tool = "sales"
    else:
        tool = None
        key = _effective_openrouter_key()
        if key:
            try:
                async with httpx.AsyncClient(timeout=5) as client:
                    response = await client.post(settings.OPENROUTER_BASE_URL.rstrip("/")+"/chat/completions",
                        headers={"Authorization": "Bearer "+key},json={"model":settings.OPENROUTER_MODEL,"temperature":0,"max_tokens":15,
                        "messages":[{"role":"system","content":"Select exactly one read-only tool: low_stock, prepare_reorder, order_queue, sales, help. Return only its name."},
                        {"role":"user","content":json.dumps({"page":body.page,"question":body.question})}]})
                    if response.is_success:
                        tool=response.json()["choices"][0]["message"]["content"].strip()
            except (httpx.HTTPError, KeyError, IndexError, ValueError, AttributeError):
                pass
    if tool in ("low_stock","prepare_reorder"):
        from app.modules.catalog.model import MedicineCatalog
        rows = db.execute(select(Stock,MedicineCatalog.name).join(MedicineCatalog,MedicineCatalog.code==Stock.code)
            .where(Stock.pharmacy_id==pid, Stock.packs<20).order_by(Stock.packs,Stock.code).limit(12))
        return {"view":"Procurement" if tool=="prepare_reorder" else "Stock","message":"Stock below the demo reorder level of 20 packs.",
                "items":[{"label":name,"detail":f"{stock.packs} packs on hand","code":stock.code,"suggested":40-stock.packs} for stock,name in rows]}
    if tool=="order_queue":
        rows = db.scalars(select(Order).where(Order.pharmacy_id==pid,Order.status.in_([OrderStatus.PLACED,OrderStatus.UNDER_REVIEW])).order_by(Order.id.desc()).limit(12))
        return {"view":"Orders","message":"Orders awaiting pharmacy review.","items":[{"label":o.order_number,"detail":o.status.value} for o in rows]}
    if tool=="sales":
        rows=list(db.scalars(select(Receipt).join(Order).where(Order.pharmacy_id==pid)))
        return {"view":"Payments","message":f"{len(rows)} collections recorded.","items":[{"label":"Total collected","detail":f"₹{sum(r.amount for r in rows):.2f}"}]}
    return {"view":None,"message":"Ask about low stock, a reorder proposal, pending orders or collected payments.","items":[]}
