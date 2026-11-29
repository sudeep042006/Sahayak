"""HTTP routes for medicine catalog, schedule policies, and multi-pharmacy price comparison."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.modules.catalog import controller
from app.modules.catalog.schema import MedicineOut, PharmacyComparisonOut, SchedulePolicyOut

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


@router.get("/medicines", response_model=list[MedicineOut])
def list_medicines(
    q: str | None = Query(default=None, description="Search query by name, generic, or alias"),
    include_blocked: bool = Query(default=True, description="Include blocked Schedule X items"),
    language: str = Query(default="en-IN", description="Language code for policy guidance"),
    db: Session = Depends(get_db),
) -> list[MedicineOut]:
    """List or search medicines with live schedule classification."""
    return controller.list_medicines(db, query=q, include_blocked=include_blocked, language=language)


@router.get("/schedules", response_model=list[SchedulePolicyOut])
def get_schedules() -> list[SchedulePolicyOut]:
    """Return drug schedule rules loaded from /server/data/drug_schedules.json."""
    return controller.get_all_schedule_policies()


@router.get("/compare", response_model=PharmacyComparisonOut)
def compare_prices(
    codes: str = Query(..., description="Comma-separated medicine codes, e.g. MED-001,MED-004"),
    db: Session = Depends(get_db),
) -> PharmacyComparisonOut:
    """Compare basket pricing across all nearby licensed Nagpur pharmacies."""
    pairs = [(c.strip(), 1) for c in codes.split(",") if c.strip()]
    return controller.compare_pharmacy_prices(db, pairs)


@router.get("/medicines/{identifier}", response_model=MedicineOut)
def get_medicine(
    identifier: str,
    language: str = Query(default="en-IN"),
    db: Session = Depends(get_db),
) -> MedicineOut:
    """Get a single medicine by code or name."""
    med = controller.get_medicine_or_404(db, identifier)
    return controller.to_medicine_out(med, language=language)
