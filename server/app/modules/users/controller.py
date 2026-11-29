"""Business logic for users, trusted pharmacies, family consent, and usual lists."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.users.model import Elder, Pharmacy, UsualMedicine
from app.modules.users.schema import QuickRegisterIn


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
        db.add(PharmacyRegistration(pharmacy_id=pharmacy.id,email=payload.email,registration_number=payload.registration_number,operating_hours=payload.operating_hours))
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
