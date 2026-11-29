"""Business logic for users, trusted pharmacies, family consent, and usual lists."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.users.model import Elder, Pharmacy, UsualMedicine
from app.modules.users.schema import ElderUpdateIn, QuickRegisterIn, UsualMedicinePatchIn


def list_elders(db: Session) -> list[Elder]:
    """Return all registered elders with related pharmacy, family, and usual meds."""
    stmt = (
        select(Elder)
        .options(
            selectinload(Elder.trusted_pharmacy),
            selectinload(Elder.family_members),
            selectinload(Elder.usual_medicines),
        )
        .order_by(Elder.id.asc())
    )
    return list(db.scalars(stmt).all())


def get_elder_or_404(db: Session, elder_id: int) -> Elder:
    """Fetch a single elder profile or raise 404."""
    stmt = (
        select(Elder)
        .where(Elder.id == elder_id)
        .options(
            selectinload(Elder.trusted_pharmacy),
            selectinload(Elder.family_members),
            selectinload(Elder.usual_medicines),
        )
    )
    elder = db.scalar(stmt)
    if elder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Elder with id={elder_id} not found.",
        )
    return elder


def get_elder_usual_medicines(db: Session, elder_id: int) -> list[UsualMedicine]:
    """Return the verified regular medicines for an elder."""
    get_elder_or_404(db, elder_id)
    stmt = (
        select(UsualMedicine)
        .where(UsualMedicine.elder_id == elder_id)
        .order_by(UsualMedicine.id.asc())
    )
    return list(db.scalars(stmt).all())


def list_pharmacies(db: Session) -> list[Pharmacy]:
    """Return all licensed pharmacies."""
    stmt = select(Pharmacy).order_by(Pharmacy.id.asc())
    return list(db.scalars(stmt).all())


def get_pharmacy_or_404(db: Session, pharmacy_id: int) -> Pharmacy:
    """Fetch a pharmacy by ID or raise 404."""
    pharmacy = db.scalar(select(Pharmacy).where(Pharmacy.id == pharmacy_id))
    if pharmacy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pharmacy with id={pharmacy_id} not found.",
        )
    return pharmacy


def quick_register_profile(db: Session, payload: QuickRegisterIn) -> dict[str, object]:
    """Create a passwordless elder or pharmacy entry for instant portal onboarding."""
    if payload.role == "PHARMACY":
        lic = (payload.license_number or f"MH-NGP-20-{uuid.uuid4().hex[:6].upper()}").strip()
        existing = db.scalar(select(Pharmacy).where(Pharmacy.license_number == lic))
        if existing:
            return {"role": "PHARMACY", "pharmacy": existing}
        pharmacy = Pharmacy(
            name=payload.name.strip(),
            license_number=lic,
            pharmacist_name=(payload.pharmacist_name or "Duty Pharmacist").strip(),
            city=payload.city.strip(),
            address=payload.address or f"{payload.city.strip()} Central Road",
            phone=payload.phone.strip(),
            distance_km=1.4,
            is_verified=True,
        )
        db.add(pharmacy)
        db.flush()
        from .model import PharmacyRegistration
        from app.modules.catalog.model import MedicineCatalog, PharmacyMedicinePrice
        from app.modules.workspace.model import Stock

        db.add(PharmacyRegistration(pharmacy_id=pharmacy.id,email=payload.email,registration_number=payload.registration_number,operating_hours=payload.operating_hours))
        catalog_rows = list(db.scalars(select(MedicineCatalog).order_by(MedicineCatalog.code.asc())).all())
        for idx, med in enumerate(catalog_rows):
            db.add(Stock(pharmacy_id=pharmacy.id, code=med.code, packs=18 + (idx % 40)))
            db.add(
                PharmacyMedicinePrice(
                    pharmacy_id=pharmacy.id,
                    medicine_code=med.code,
                    price_inr=float(med.price_inr),
                    in_stock=med.in_stock,
                )
            )
        db.commit()
        db.refresh(pharmacy)
        return {"role": "PHARMACY", "pharmacy_id": pharmacy.id, "name": pharmacy.name}

    default_pharmacy = db.scalar(select(Pharmacy).order_by(Pharmacy.id.asc()).limit(1))
    if default_pharmacy is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No pharmacy available for elder onboarding.",
        )
    elder = Elder(
        name=payload.name.strip(),
        age=payload.age,
        city=payload.city.strip(),
        address=payload.address or payload.city.strip(),
        phone=payload.phone.strip(),
        preferred_language=payload.preferred_language,
        trusted_pharmacy_id=default_pharmacy.id,
    )
    db.add(elder)
    db.commit()
    return {"role": "USER", "elder_id": elder.id, "name": elder.name}


def verify_family_or_elder_actor(db: Session, elder: Elder, actor_type: str, actor_id: str) -> None:
    """Validate that an action is performed by the elder or a consent-linked family member."""
    normalized_type = actor_type.upper().strip()
    if normalized_type == "ELDER":
        return
    if normalized_type == "FAMILY":
        authorized_family = any(
            fm.consent_verified and fm.can_approve_changes
            and (str(fm.id) == str(actor_id) or fm.name.lower() == str(actor_id).lower())
            for fm in elder.family_members
        )
        if not authorized_family and not elder.family_members:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No consent-verified family caregiver linked to this elder.",
            )
        if elder.family_members and not authorized_family:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Family actor '{actor_id}' is not consent-authorized for elder '{elder.name}'.",
            )
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Actor type '{actor_type}' is not allowed to confirm or approve patient actions.",
    )


def update_elder_profile(db: Session, elder_id: int, payload: ElderUpdateIn) -> Elder:
    """Update elder profile attributes (PUT / PATCH)."""
    elder = get_elder_or_404(db, elder_id)
    if payload.name is not None:
        elder.name = payload.name.strip()
    if payload.address is not None:
        elder.address = payload.address.strip()
    if payload.phone is not None:
        elder.phone = payload.phone.strip()
    if payload.preferred_language is not None:
        elder.preferred_language = payload.preferred_language.strip()
    db.commit()
    return get_elder_or_404(db, elder_id)


def update_usual_medicine_stock(
    db: Session, elder_id: int, medicine_code: str, payload: UsualMedicinePatchIn
) -> UsualMedicine:
    """Adjust remaining tablets or record dose taken for a tracked customer medicine."""
    get_elder_or_404(db, elder_id)
    row = db.scalar(
        select(UsualMedicine).where(
            UsualMedicine.elder_id == elder_id,
            UsualMedicine.medicine_code == medicine_code.strip(),
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Medicine '{medicine_code}' is not in elder's home medicine box.",
        )

    if payload.taken_quantity is not None:
        if row.remaining_tablets < payload.taken_quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only {row.remaining_tablets} tablets of {row.medicine_name} remain.",
            )
        row.remaining_tablets -= payload.taken_quantity
    elif payload.add_quantity is not None:
        row.remaining_tablets += payload.add_quantity
        row.total_tablets = max(row.total_tablets, row.remaining_tablets)
    elif payload.remaining_tablets is not None:
        row.remaining_tablets = payload.remaining_tablets
        row.total_tablets = max(row.total_tablets, row.remaining_tablets)

    if payload.default_quantity is not None:
        row.default_quantity = payload.default_quantity

    db.commit()
    db.refresh(row)
    return row
