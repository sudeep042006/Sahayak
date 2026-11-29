"""HTTP routes for elders, family members, trusted pharmacies, and instant onboarding."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.modules.users import controller
from app.modules.users.schema import (
    ElderOut,
    ElderUpdateIn,
    PharmacyOut,
    QuickRegisterIn,
    UsualMedicineOut,
    UsualMedicinePatchIn,
)

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/elders", response_model=list[ElderOut])
def get_elders(db: Session = Depends(get_db)) -> list[ElderOut]:
    """List all elder profiles."""
    return controller.list_elders(db)


@router.get("/elders/{elder_id}", response_model=ElderOut)
def get_elder(elder_id: int, db: Session = Depends(get_db)) -> ElderOut:
    """Get a single elder profile with trusted pharmacy and family consent info."""
    return controller.get_elder_or_404(db, elder_id)


@router.get("/elders/{elder_id}/usual-medicines", response_model=list[UsualMedicineOut])
def get_usual_medicines(elder_id: int, db: Session = Depends(get_db)) -> list[UsualMedicineOut]:
    """Get verified chronic regular medicines and home pillbox counts for an elder."""
    return controller.get_elder_usual_medicines(db, elder_id)


@router.get("/pharmacies", response_model=list[PharmacyOut])
def get_pharmacies(db: Session = Depends(get_db)) -> list[PharmacyOut]:
    """List registered local pharmacies."""
    return controller.list_pharmacies(db)


@router.post("/register")
def quick_register(payload: QuickRegisterIn, db: Session = Depends(get_db)) -> dict[str, object]:
    """Passwordless quick registration for User/Elder or Pharmacy portal."""
    return controller.quick_register_profile(db, payload)


@router.put("/elders/{elder_id}", response_model=ElderOut)
@router.patch("/elders/{elder_id}", response_model=ElderOut)
def update_elder(
    elder_id: int, payload: ElderUpdateIn, db: Session = Depends(get_db)
) -> ElderOut:
    """Update elder contact/address/language profile fields."""
    return controller.update_elder_profile(db, elder_id, payload)


@router.patch("/elders/{elder_id}/usual-medicines/{medicine_code}", response_model=UsualMedicineOut)
@router.put("/elders/{elder_id}/usual-medicines/{medicine_code}", response_model=UsualMedicineOut)
def patch_usual_medicine(
    elder_id: int,
    medicine_code: str,
    payload: UsualMedicinePatchIn,
    db: Session = Depends(get_db),
) -> UsualMedicineOut:
    """Update or decrement remaining tablets for a customer's tracked home medicine."""
    return controller.update_usual_medicine_stock(db, elder_id, medicine_code, payload)
