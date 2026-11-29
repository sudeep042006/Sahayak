"""Catalog queries, data-driven drug schedule guardrails, and multi-pharmacy comparison."""

import json
import re
from functools import lru_cache
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import DRUG_SCHEDULES_PATH
from app.modules.catalog.model import MedicineCatalog, PharmacyMedicinePrice
from app.modules.catalog.schema import (
    MedicineOut,
    PharmacyComparisonOut,
    PharmacyPriceLineOut,
    PharmacyQuoteOut,
    ScheduleEvaluationOut,
    SchedulePolicyOut,
)
from app.modules.users.model import Pharmacy


@lru_cache(maxsize=1)
def load_schedule_config() -> dict[str, Any]:
    """Load schedules and catalog definitions from /server/data/drug_schedules.json."""
    with DRUG_SCHEDULES_PATH.open("r", encoding="utf-8") as fp:
        config = json.load(fp)
    with DRUG_SCHEDULES_PATH.with_name("demo_products.json").open(encoding="utf-8") as fp:
        products = json.load(fp)
    config["schedules"]["Review required"] = {
        "blocked": False, "requires_prescription": True, "pharmacist_verification_required": True,
        "display_label": "Demo product · pharmacist review required",
        "message_en": "Verify the product and local dispensing requirements before supply.",
        "message_hi": "दवा देने से पहले फार्मासिस्ट जांच करें।", "message_mr": "औषध देण्यापूर्वी फार्मासिस्टने पडताळणी करावी.",
    }
    for index, (ndc, name, generic, form) in enumerate(products):
        config["medicines"].append({"code": "NDC-" + ndc, "name": name, "generic_name": generic,
            "category": form, "schedule": "Review required", "unit_label": "demo pack",
            "price_inr": 32 + index * 17 % 469})
    return config


def get_all_schedule_policies() -> list[SchedulePolicyOut]:
    """Return every schedule rule defined in drug_schedules.json."""
    config = load_schedule_config()
    schedules = config.get("schedules", {})
    return [SchedulePolicyOut(schedule=name, **rule) for name, rule in schedules.items()]


def get_schedule_policy(schedule_name: str) -> dict[str, Any]:
    """Look up schedule rules strictly from drug_schedules.json without hardcoded branches."""
    config = load_schedule_config()
    schedules = config.get("schedules", {})
    if schedule_name not in schedules:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Schedule '{schedule_name}' is not configured in drug_schedules.json.",
        )
    return schedules[schedule_name]


def _pick_localized_message(policy: dict[str, Any], language: str) -> str:
    """Select localized schedule policy text for mr-IN, hi-IN, or en-IN."""
    lang_prefix = (language or "en").lower().split("-")[0]
    key = f"message_{lang_prefix}"
    return str(policy.get(key) or policy.get("message_en") or "")


def evaluate_medicine_policy(
    medicine: MedicineCatalog,
    language: str = "en-IN",
) -> ScheduleEvaluationOut:
    """Evaluate whether a medicine is allowed, blocked, or requires prescription."""
    policy = get_schedule_policy(medicine.schedule)
    blocked = bool(policy.get("blocked", False))
    requires_rx = bool(policy.get("requires_prescription", False))
    pharmacist_req = bool(policy.get("pharmacist_verification_required", False))
    reason = _pick_localized_message(policy, language)

    return ScheduleEvaluationOut(
        medicine_code=medicine.code,
        medicine_name=medicine.name,
        schedule=medicine.schedule,
        allowed=not blocked,
        blocked=blocked,
        requires_prescription=requires_rx,
        pharmacist_verification_required=pharmacist_req,
        reason=reason,
    )


def sync_catalog_from_json(db: Session) -> list[MedicineCatalog]:
    """Synchronize medicine_catalog table with /server/data/drug_schedules.json."""
    config = load_schedule_config()
    entries = config.get("medicines", [])
    synced: list[MedicineCatalog] = []

    for item in entries:
        policy = get_schedule_policy(item["schedule"])
        existing = db.scalar(
            select(MedicineCatalog).where(MedicineCatalog.code == item["code"])
        )
        aliases_str = json.dumps(item.get("aliases", []), ensure_ascii=False)
        blocked = bool(policy.get("blocked", False))
        requires_rx = bool(policy.get("requires_prescription", False))

        if existing is None:
            med = MedicineCatalog(
                code=item["code"],
                name=item["name"],
                generic_name=item["generic_name"],
                category=item["category"],
                schedule=item["schedule"],
                unit_label=item["unit_label"],
                price_inr=float(item["price_inr"]),
                aliases_json=aliases_str,
                in_stock=bool(item.get("in_stock", True)),
                requires_prescription=requires_rx,
                is_blocked=blocked,
            )
            db.add(med)
            synced.append(med)
        else:
            existing.name = item["name"]
            existing.generic_name = item["generic_name"]
            existing.category = item["category"]
            existing.schedule = item["schedule"]
            existing.unit_label = item["unit_label"]
            existing.price_inr = float(item["price_inr"])
            existing.aliases_json = aliases_str
            existing.in_stock = bool(item.get("in_stock", True))
            existing.requires_prescription = requires_rx
            existing.is_blocked = blocked
            synced.append(existing)

    db.commit()
    return synced


def to_medicine_out(med: MedicineCatalog, language: str = "en-IN") -> MedicineOut:
    """Convert ORM MedicineCatalog row to serialized schema with live policy text."""
    policy = get_schedule_policy(med.schedule)
    aliases = json.loads(med.aliases_json or "[]")
    return MedicineOut(
        id=med.id,
        code=med.code,
        name=med.name,
        generic_name=med.generic_name,
        category=med.category,
        schedule=med.schedule,
        unit_label=med.unit_label,
        price_inr=med.price_inr,
        aliases=aliases,
        in_stock=med.in_stock,
        requires_prescription=bool(policy.get("requires_prescription", False)),
        is_blocked=bool(policy.get("blocked", False)),
        policy_message=_pick_localized_message(policy, language),
    )


GENERIC_SYNONYMS: dict[str, tuple[str, ...]] = {
    "paracetamol": ("paracetamol", "acetaminophen"),
    "acetaminophen": ("acetaminophen", "paracetamol"),
}


def _expand_query_terms(query: str) -> list[str]:
    """Expand common Indian/US generic synonyms such as paracetamol <-> acetaminophen."""
    q_norm = query.strip().lower()
    if not q_norm:
        return []
    terms = [q_norm]
    for token in re.findall(r"[a-z0-9]+", q_norm):
        for syn in GENERIC_SYNONYMS.get(token, ()):
            if syn not in terms:
                terms.append(syn)
    return terms


def list_medicines(
    db: Session,
    query: str | None = None,
    include_blocked: bool = True,
    language: str = "en-IN",
) -> list[MedicineOut]:
    """List or search medicines from catalog, prioritizing Indian primary formulations."""
    stmt = select(MedicineCatalog).order_by(MedicineCatalog.code.asc())
    rows = list(db.scalars(stmt).all())

    scored: list[tuple[int, MedicineCatalog]] = []
    q_norm = (query or "").strip().lower()
    expanded_terms = _expand_query_terms(q_norm)
    for row in rows:
        policy = get_schedule_policy(row.schedule)
        if not include_blocked and bool(policy.get("blocked", False)):
            continue
        if q_norm:
            aliases = json.loads(row.aliases_json or "[]")
            haystack = " ".join([row.name, row.generic_name, row.category, row.code, *aliases]).lower()
            matched_primary = q_norm in haystack
            matched_synonym = any(term in haystack for term in expanded_terms)
            if not (matched_primary or matched_synonym):
                continue
            rank = 0 if row.code.startswith("MED-") else 2
            if row.name.lower().startswith(q_norm) or matched_primary:
                rank -= 1
            scored.append((rank, row))
        else:
            scored.append((0 if row.code.startswith("MED-") else 1, row))

    if q_norm:
        scored.sort(key=lambda pair: (pair[0], pair[1].code))

    return [to_medicine_out(row, language=language) for _, row in scored]


def get_medicine_or_404(db: Session, identifier: str) -> MedicineCatalog:
    """Lookup medicine by code, case-insensitive name/alias, or generic ingredient."""
    ident = identifier.strip()
    by_code = db.scalar(select(MedicineCatalog).where(MedicineCatalog.code == ident))
    if by_code is not None:
        return by_code

    ident_lower = ident.lower()
    expanded = _expand_query_terms(ident_lower)
    all_meds = list(db.scalars(select(MedicineCatalog).order_by(MedicineCatalog.code.asc())).all())
    # Prioritize Indian primary formulations (MED-*) ahead of bulk NDC demo products
    ordered_meds = sorted(all_meds, key=lambda m: (0 if m.code.startswith("MED-") else 1, m.code))
    for med in ordered_meds:
        aliases = [a.lower() for a in json.loads(med.aliases_json or "[]")]
        if med.name.lower() == ident_lower or ident_lower in aliases:
            return med
    for med in ordered_meds:
        generic_lower = (med.generic_name or "").lower()
        if any(term in generic_lower for term in expanded):
            return med

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Medicine '{identifier}' not found in catalog.",
    )


def match_medicines_in_text(db: Session, text: str) -> list[MedicineCatalog]:
    """Extract ordered, deduplicated medicines mentioned by brand, alias, or generic name."""
    normalized_text = re.sub(r"\s+", " ", text.lower()).strip()
    if not normalized_text:
        return []

    all_meds = list(db.scalars(select(MedicineCatalog).order_by(MedicineCatalog.code.asc())).all())
    ordered_meds = sorted(all_meds, key=lambda m: (0 if m.code.startswith("MED-") else 1, m.code))

    candidates: list[tuple[str, int, MedicineCatalog]] = []
    for med in ordered_meds:
        priority = 0 if med.code.startswith("MED-") else 1
        candidates.append((med.name.lower(), priority, med))
        for alias in json.loads(med.aliases_json or "[]"):
            candidates.append((alias.lower(), priority, med))
        if med.code.startswith("MED-"):
            for generic_part in re.split(r"[+,/]", (med.generic_name or "").lower()):
                part_clean = generic_part.strip()
                first_word = part_clean.split()[0] if part_clean else ""
                if len(part_clean) >= 4:
                    candidates.append((part_clean, priority, med))
                if len(first_word) >= 5:
                    candidates.append((first_word, priority, med))
                    for syn in GENERIC_SYNONYMS.get(first_word, ()):
                        candidates.append((syn, priority, med))

    candidates.sort(key=lambda item: (-len(item[0]), item[1], item[2].code))

    found_positions: list[tuple[int, MedicineCatalog]] = []
    seen_codes: set[str] = set()
    occupied_spans: list[tuple[int, int]] = []

    for term, _prio, med in candidates:
        if med.code in seen_codes:
            continue
        pattern = r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])"
        match = re.search(pattern, normalized_text)
        if not match:
            continue
        start, end = match.span()
        if any(not (end <= s or start >= e) for s, e in occupied_spans):
            continue
        occupied_spans.append((start, end))
        seen_codes.add(med.code)
        found_positions.append((start, med))

    found_positions.sort(key=lambda item: item[0])
    return [med for _, med in found_positions]


def get_medicine_keyterms(db: Session) -> list[str]:
    """Return up to 50 medicine names/aliases for Sarvam saaras:v4 keyterm prompting."""
    meds = list(db.scalars(select(MedicineCatalog).order_by(MedicineCatalog.code.asc())).all())
    terms: list[str] = []
    seen: set[str] = set()
    for med in meds:
        for candidate in [med.name, *json.loads(med.aliases_json or "[]")]:
            cleaned = candidate.strip()
            if cleaned and cleaned.lower() not in seen and len(cleaned) <= 64:
                seen.add(cleaned.lower())
                terms.append(cleaned)
            if len(terms) >= 50:
                return terms
    return terms


def get_pharmacy_unit_price(
    db: Session, pharmacy_id: int, medicine: MedicineCatalog
) -> float:
    """Return a pharmacy's price for a medicine, falling back to catalog base price."""
    row = db.scalar(
        select(PharmacyMedicinePrice).where(
            PharmacyMedicinePrice.pharmacy_id == pharmacy_id,
            PharmacyMedicinePrice.medicine_code == medicine.code,
        )
    )
    return float(row.price_inr) if row is not None else float(medicine.price_inr)


def compare_pharmacy_prices(
    db: Session, items_with_qty: list[tuple[str, int]]
) -> PharmacyComparisonOut:
    """Compare basket cost across all seeded nearby pharmacies and select lowest-cost store."""
    if not items_with_qty:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one medicine is required to compare pharmacy prices.",
        )

    pharmacies = list(db.scalars(select(Pharmacy).order_by(Pharmacy.id.asc())).all())
    if not pharmacies:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No pharmacies registered in database.",
        )

    meds_resolved = [
        (get_medicine_or_404(db, code), qty)
        for code, qty in items_with_qty
    ]
    all_price_rows = list(db.scalars(select(PharmacyMedicinePrice)).all())
    price_map = {(r.pharmacy_id, r.medicine_code): float(r.price_inr) for r in all_price_rows if r.in_stock}

    quotes: list[PharmacyQuoteOut] = []
    for pharm in pharmacies:
        if pharm.distance_km > 5 or any((pharm.id, m.code) not in price_map for m, _ in meds_resolved):
            continue
        line_items: list[PharmacyPriceLineOut] = []
        total = 0.0
        for med, qty in meds_resolved:
            unit_price = price_map.get((pharm.id, med.code), float(med.price_inr))
            line_total = round(unit_price * qty, 2)
            total += line_total
            line_items.append(
                PharmacyPriceLineOut(
                    medicine_code=med.code,
                    medicine_name=med.name,
                    quantity=qty,
                    unit_price_inr=unit_price,
                    line_total_inr=line_total,
                )
            )
        quotes.append(
            PharmacyQuoteOut(
                pharmacy_id=pharm.id,
                pharmacy_name=pharm.name,
                pharmacist_name=pharm.pharmacist_name,
                license_number=pharm.license_number,
                address=pharm.address,
                phone=pharm.phone,
                distance_km=pharm.distance_km,
                total_inr=round(total, 2),
                is_lowest=False,
                items=line_items,
            )
        )

    if not quotes:
        raise HTTPException(404, "No nearby pharmacy has the full basket in stock.")
    quotes.sort(key=lambda q: (q.total_inr, q.distance_km, q.pharmacy_id))
    min_price = quotes[0].total_inr
    max_price = max(q.total_inr for q in quotes)
    quotes[0].is_lowest = True

    return PharmacyComparisonOut(
        min_price_inr=min_price,
        max_price_inr=max_price,
        lowest_pharmacy_id=quotes[0].pharmacy_id,
        lowest_pharmacy_name=quotes[0].pharmacy_name,
        quotes=quotes,
    )
