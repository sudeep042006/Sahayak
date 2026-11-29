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


def log_medicine_intake(
    db: Session,
    elder_id: int,
    *,
    medicine_codes: list[str] | None = None,
    quantity: int = 1,
    note: str | None = None,
) -> dict:
    """Record daily medicine intake and decrement customer's available UsualMedicine tablets."""
    rows = list(
        db.scalars(
            select(UsualMedicine)
            .where(UsualMedicine.elder_id == elder_id)
            .order_by(UsualMedicine.id.asc())
            .with_for_update()
        ).all()
    )
    if not rows:
        return {"updated": [], "skipped": [], "depleted": [], "all_usual": []}

    target_rows = rows
    if medicine_codes:
        code_set = {c.strip() for c in medicine_codes if c}
        matched_rows = [r for r in rows if r.medicine_code in code_set]
        if matched_rows:
            target_rows = matched_rows

    updated: list[dict] = []
    depleted: list[dict] = []
    qty = max(1, min(int(quantity or 1), 10))

    for row in target_rows:
        if row.remaining_tablets <= 0:
            depleted.append(
                {
                    "medicine_code": row.medicine_code,
                    "medicine_name": row.medicine_name,
                    "remaining_tablets": 0,
                }
            )
            continue
        taken = min(row.remaining_tablets, qty)
        row.remaining_tablets -= taken
        db.add(
            HealthEntry(
                elder_id=elder_id,
                kind="Taken",
                description=f"{row.medicine_name} · {taken}" + (f" ({note})" if note else ""),
            )
        )
        updated.append(
            {
                "medicine_code": row.medicine_code,
                "medicine_name": row.medicine_name,
                "taken": taken,
                "remaining_tablets": row.remaining_tablets,
            }
        )

    db.commit()
    all_usual = [
        {
            "medicine_code": r.medicine_code,
            "medicine_name": r.medicine_name,
            "remaining_tablets": r.remaining_tablets,
            "total_tablets": r.total_tablets,
        }
        for r in rows
    ]
    return {"updated": updated, "depleted": depleted, "all_usual": all_usual}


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
