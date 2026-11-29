from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.config.database import get_db
from app.modules.users.controller import get_elder_or_404, get_pharmacy_or_404
from app.modules.catalog.controller import get_medicine_or_404
from app.modules.catalog.model import PharmacyMedicinePrice
from app.modules.orders.model import Order, OrderStatus
from app.modules.realtime import hub
from .controller import change_medicine, log_medicine_intake, personal_medicine, set_stock
from .model import HealthEntry, Routine, Stock, Purchase, Receipt
from .schema import ProfileIn, NoteIn, IntakeBatchIn, MedicineChange, RoutineIn, PurchaseIn, StockIn, LocationIn

router = APIRouter(prefix="/api/workspace", tags=["workspace"])


@router.get("/customer/{eid}")
def customer(eid: int, db: Session = Depends(get_db)):
    get_elder_or_404(db, eid)
    return {"entries": list(db.scalars(select(HealthEntry).where(HealthEntry.elder_id == eid).order_by(HealthEntry.id.desc()))),
            "routines": list(db.scalars(select(Routine).where(Routine.elder_id == eid).order_by(Routine.at))),
            "receipts": list(db.scalars(select(Receipt).join(Order).where(Order.elder_id == eid)))}


@router.post("/customer/{eid}/profile")
@router.put("/customer/{eid}/profile")
@router.patch("/customer/{eid}/profile")
async def profile(eid: int, body: ProfileIn, db: Session = Depends(get_db)):
    elder = get_elder_or_404(db, eid)
    elder.name, elder.address, elder.phone = body.name, body.address, body.phone
    db.commit()
    await hub.publish("profile.updated", {"elder_id": eid, "name": elder.name}, elder_id=eid)
    return {"saved": True}


@router.post("/customer/{eid}/notes")
def notes(eid: int, body: NoteIn, db: Session = Depends(get_db)):
    get_elder_or_404(db, eid)
    db.add(HealthEntry(elder_id=eid, **body.model_dump()))
    db.commit()
    return {"saved": True}


@router.post("/customer/{eid}/medicines")
@router.put("/customer/{eid}/medicines")
@router.patch("/customer/{eid}/medicines")
async def medicines(eid: int, body: MedicineChange, db: Session = Depends(get_db)):
    get_elder_or_404(db, eid)
    res = change_medicine(db, eid, body)
    await hub.publish("box.updated", {"elder_id": eid, "code": body.code, "action": body.action}, elder_id=eid)
    return res


@router.post("/customer/{eid}/intake")
@router.put("/customer/{eid}/intake")
async def medicine_intake(eid: int, body: IntakeBatchIn, db: Session = Depends(get_db)):
    """Record daily medicine intake across specified or all active box medicines and decrement remaining stock."""
    get_elder_or_404(db, eid)
    result = log_medicine_intake(
        db,
        eid,
        medicine_codes=body.medicine_codes,
        quantity=body.quantity,
        note=body.note or "Daily dose taken",
    )
    db.commit()
    await hub.publish("box.updated", {"elder_id": eid, "updated": result["updated"]}, elder_id=eid)
    return result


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


@router.delete("/customer/{eid}/routines/{rid}")
def delete_routine(eid: int, rid: int, db: Session = Depends(get_db)):
    row = db.get(Routine, rid)
    if not row or row.elder_id != eid:
        raise HTTPException(404, "Reminder not found.")
    db.delete(row)
    db.commit()
    return {"deleted": True}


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
