from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.modules.catalog.controller import get_medicine_or_404
from app.modules.catalog.model import PharmacyMedicinePrice
from app.modules.users.model import UsualMedicine
from .model import HealthEntry, Routine, Stock
from .schema import MedicineChange, StockIn


def personal_medicine(db, elder_id, code):
    return db.scalar(select(UsualMedicine).where(UsualMedicine.elder_id == elder_id, UsualMedicine.medicine_code == code).with_for_update())


def change_medicine(db: Session, elder_id: int, body: MedicineChange):
    med = get_medicine_or_404(db, body.code)
    item = personal_medicine(db, elder_id, med.code)
    if body.action == "Add":
        if item:
            item.remaining_tablets += body.quantity
            item.total_tablets = max(item.total_tablets, item.remaining_tablets)
        else:
            db.add(UsualMedicine(elder_id=elder_id, medicine_code=med.code, medicine_name=med.name,
                remaining_tablets=body.quantity, total_tablets=body.quantity, price_inr=med.price_inr,
                schedule=med.schedule, verified_by_pharmacist=False, unit_label=med.unit_label))
    elif not item:
        raise HTTPException(404, "This medicine is not in the medicine box.")
    elif body.action == "Taken":
        changed = db.execute(update(UsualMedicine).where(UsualMedicine.id == item.id,
            UsualMedicine.remaining_tablets >= body.quantity).values(remaining_tablets=UsualMedicine.remaining_tablets-body.quantity))
        if not changed.rowcount:
            raise HTTPException(409, "There are fewer units left than the quantity entered.")
    else:
        for routine in db.scalars(select(Routine).where(Routine.elder_id == elder_id, Routine.code == med.code)):
            db.delete(routine)
        db.delete(item)
    db.add(HealthEntry(elder_id=elder_id, kind=body.action, description=f"{med.name} · {body.quantity}" if body.action != "Remove" else med.name))
    db.commit()
    return {"saved": True}


def set_stock(db, pharmacy_id, body: StockIn):
    med = get_medicine_or_404(db, body.code)
    stock = db.scalar(select(Stock).where(Stock.pharmacy_id == pharmacy_id, Stock.code == med.code))
    if stock is None:
        stock = Stock(pharmacy_id=pharmacy_id, code=med.code)
        db.add(stock)
    stock.packs = body.packs
    price = db.scalar(select(PharmacyMedicinePrice).where(PharmacyMedicinePrice.pharmacy_id == pharmacy_id,
        PharmacyMedicinePrice.medicine_code == med.code))
    if price is None:
        price = PharmacyMedicinePrice(pharmacy_id=pharmacy_id, medicine_code=med.code)
        db.add(price)
    price.price_inr, price.in_stock = body.price, body.packs > 0
    return stock
