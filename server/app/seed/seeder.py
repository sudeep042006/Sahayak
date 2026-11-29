"""Idempotent seeder populating 4 Nagpur pharmacies, varied prices, Sushila, and Rohan."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.catalog import controller as catalog_controller
from app.modules.catalog.model import PharmacyMedicinePrice
from app.modules.users.model import Elder, FamilyMember, Pharmacy, UsualMedicine

PHARMACIES_SEED = [
    {
        "name": "Shree Gajanan Medical & General Stores",
        "license_number": "MH-NGP-20-114892",
        "pharmacist_name": "R. Deshmukh",
        "city": "Nagpur",
        "address": "Dharampeth Main Road, Near Shankar Nagar Square, Nagpur 440010",
        "phone": "+91-712-2541892",
        "distance_km": 0.6,
        "multiplier": 1.00,
    },
    {
        "name": "Apollo Pharmacy Wardha Rd",
        "license_number": "MH-NGP-20-228410",
        "pharmacist_name": "A. Verma",
        "city": "Nagpur",
        "address": "Plot 14, Wardha Road, Opposite Haldiram Planet, Nagpur 440015",
        "phone": "+91-712-2248810",
        "distance_km": 1.4,
        "multiplier": 1.05,
    },
    {
        "name": "MedPlus Jamtha",
        "license_number": "MH-NGP-20-339104",
        "pharmacist_name": "S. Deshpande",
        "city": "Nagpur",
        "address": "Shop 8, Jamtha Square, Wardha Highway, Nagpur 441108",
        "phone": "+91-712-2984104",
        "distance_km": 2.1,
        "multiplier": 0.90,
    },
    {
        "name": "Wellness Forever",
        "license_number": "MH-NGP-20-441029",
        "pharmacist_name": "P. Joshi",
        "city": "Nagpur",
        "address": "Central Bazaar Road, Ramdaspeth, Nagpur 440010",
        "phone": "+91-712-2439029",
        "distance_km": 0.9,
        "multiplier": 1.08,
    },
]

# Explicit per-pharmacy prices for core comparison tablets (in INR)
EXPLICIT_PHARMACY_PRICES: dict[str, dict[str, float]] = {
    "MH-NGP-20-114892": {  # Shree Gajanan Medical (default trusted baseline)
        "MED-001": 220.0,  # Telma 40
        "MED-002": 145.0,  # Glycomet-GP 2
        "MED-003": 130.0,  # Shelcal 500
        "MED-004": 34.0,   # Dolo 650
        "MED-011": 195.0,  # Pan-D
        "MED-012": 205.0,  # Augmentin 625 Duo
    },
    "MH-NGP-20-228410": {  # Apollo Pharmacy Wardha Rd
        "MED-001": 232.0,
        "MED-002": 152.0,
        "MED-003": 138.0,
        "MED-004": 37.0,
        "MED-011": 204.0,
        "MED-012": 216.0,
    },
    "MH-NGP-20-339104": {  # MedPlus Jamtha (lowest cost)
        "MED-001": 198.0,
        "MED-002": 131.0,
        "MED-003": 116.0,
        "MED-004": 29.0,
        "MED-011": 175.0,
        "MED-012": 185.0,
    },
    "MH-NGP-20-441029": {  # Wellness Forever
        "MED-001": 238.0,
        "MED-002": 156.0,
        "MED-003": 140.0,
        "MED-004": 38.0,
        "MED-011": 210.0,
        "MED-012": 222.0,
    },
}

USUAL_PILLBOX_SEED = [
    ("MED-001", 4, 15, 14),   # Telma 40: 4 left
    ("MED-002", 2, 15, 14),   # Glycomet-GP 2: 2 left (Low Stock)
    ("MED-003", 12, 15, 14),  # Shelcal 500: 12 left
]


def seed_database(db: Session) -> dict[str, int]:
    """Populate initial prototype entities and 4 Nagpur pharmacies idempotently."""
    # 1. Sync 15 Indian medicines from /server/data/drug_schedules.json
    synced_meds = catalog_controller.sync_catalog_from_json(db)

    # 2. Seed 4 nearby Nagpur licensed pharmacies + varied prices
    seeded_pharmacies: list[Pharmacy] = []
    for p_data in PHARMACIES_SEED:
        pharmacy = db.scalar(
            select(Pharmacy).where(Pharmacy.license_number == p_data["license_number"])
        )
        if pharmacy is None:
            pharmacy = Pharmacy(
                name=p_data["name"],
                license_number=p_data["license_number"],
                pharmacist_name=p_data["pharmacist_name"],
                city=p_data["city"],
                address=p_data["address"],
                phone=p_data["phone"],
                distance_km=p_data["distance_km"],
                is_verified=True,
            )
            db.add(pharmacy)
            db.flush()
        seeded_pharmacies.append(pharmacy)

        explicit_map = EXPLICIT_PHARMACY_PRICES.get(p_data["license_number"], {})
        mult = float(p_data["multiplier"])
        for med in synced_meds:
            existing_price = db.scalar(
                select(PharmacyMedicinePrice).where(
                    PharmacyMedicinePrice.pharmacy_id == pharmacy.id,
                    PharmacyMedicinePrice.medicine_code == med.code,
                )
            )
            computed_price = explicit_map.get(med.code, round(med.price_inr * mult))
            if existing_price is None:
                db.add(
                    PharmacyMedicinePrice(
                        pharmacy_id=pharmacy.id,
                        medicine_code=med.code,
                        price_inr=float(computed_price),
                        in_stock=med.in_stock,
                    )
                )
            else:
                existing_price.price_inr = float(computed_price)

    primary_pharmacy = seeded_pharmacies[0]

    # 3. Elder profile: Sushila Kulkarni (Age 68, Nagpur)
    elder = db.scalar(select(Elder).where(Elder.name == "Sushila Kulkarni"))
    if elder is None:
        elder = Elder(
            name="Sushila Kulkarni",
            age=68,
            city="Nagpur",
            address="Flat 202, Sai Krupa Apartments, Ramdaspeth, Nagpur 440010",
            phone="+91-98230-44112",
            preferred_language="mr-IN",
            trusted_pharmacy_id=primary_pharmacy.id,
        )
        db.add(elder)
        db.flush()

    # 4. Consent-linked family caregiver: Rohan Kulkarni
    family = db.scalar(
        select(FamilyMember).where(
            FamilyMember.elder_id == elder.id,
            FamilyMember.name == "Rohan Kulkarni",
        )
    )
    if family is None:
        family = FamilyMember(
            elder_id=elder.id,
            name="Rohan Kulkarni",
            relationship_label="Son",
            phone="+91-98230-44119",
            consent_verified=True,
            can_approve_changes=True,
        )
        db.add(family)
        db.flush()

    # 5. Verified Usual Medicines + Home Pillbox counts
    existing_usual = {
        u.medicine_code: u
        for u in db.scalars(
            select(UsualMedicine).where(UsualMedicine.elder_id == elder.id)
        ).all()
    }
    for code, remaining, total_tabs, days_ago in USUAL_PILLBOX_SEED:
        med = catalog_controller.get_medicine_or_404(db, code)
        if code in existing_usual:
            u = existing_usual[code]
            u.remaining_tablets = remaining
            u.total_tablets = total_tabs
            u.last_purchased_days_ago = days_ago
            continue
        db.add(
            UsualMedicine(
                elder_id=elder.id,
                medicine_code=med.code,
                medicine_name=med.name,
                default_quantity=1,
                unit_label="1 strip",
                schedule=med.schedule,
                price_inr=med.price_inr,
                remaining_tablets=remaining,
                total_tablets=total_tabs,
                last_purchased_days_ago=days_ago,
                verified_by_pharmacist=True,
            )
        )

    # 6. Pre-seeded Clinical Demo Orders (idempotent by demo order_number)
    from app.modules.orders.model import (
        AuditLog,
        Order,
        OrderItem,
        OrderStatus,
        PaymentMethod,
    )

    orders_seeded = 0
    eta_mins = max(8, round(8 + float(primary_pharmacy.distance_km) * 5))
    dolo = catalog_controller.get_medicine_or_404(db, "MED-004")
    shelcal = catalog_controller.get_medicine_or_404(db, "MED-003")
    telma = catalog_controller.get_medicine_or_404(db, "MED-001")
    glycomet = catalog_controller.get_medicine_or_404(db, "MED-002")

    if db.scalar(select(Order).where(Order.order_number == "SAH-DEMO-OTC-101")) is None:
        otc_order = Order(
            order_number="SAH-DEMO-OTC-101",
            elder_id=elder.id,
            pharmacy_id=primary_pharmacy.id,
            status=OrderStatus.PLACED,
            payment_method=PaymentMethod.UPI_ON_DELIVERY,
            requires_prescription=False,
            prescription_verified=True,
            has_pending_changes=False,
            total_amount_inr=round(dolo.price_inr + shelcal.price_inr, 2),
            source_channel="APP_CATALOG",
            notes="Pre-listed Low-Sensitivity OTC Request (Fever & Calcium)",
            symptom_note="Mild body ache & daily calcium refill",
            delivery_captain="Captain Rajesh",
            delivery_address=elder.address,
            eta_minutes=eta_mins,
            doctor_verified=False,
        )
        db.add(otc_order)
        db.flush()
        for med in (dolo, shelcal):
            db.add(
                OrderItem(
                    order_id=otc_order.id,
                    medicine_code=med.code,
                    medicine_name=med.name,
                    schedule=med.schedule,
                    unit_label=med.unit_label,
                    quantity=1,
                    unit_price_inr=med.price_inr,
                    line_total_inr=med.price_inr,
                    requires_prescription=False,
                    is_usual=med.code == "MED-003",
                )
            )
        db.add(
            AuditLog(
                order_id=otc_order.id,
                actor_type="ELDER",
                actor_id=str(elder.id),
                action="ORDER_PLACED_PRE_SEEDED",
                from_state=OrderStatus.DRAFT.value,
                to_state=OrderStatus.PLACED.value,
                details='{"sensitivity":"LOW_OTC","note":"Ready for 1-click Fast-Track acceptance"}',
            )
        )
        orders_seeded += 1

    if db.scalar(select(Order).where(Order.order_number == "SAH-DEMO-RX-202")) is None:
        rx_order = Order(
            order_number="SAH-DEMO-RX-202",
            elder_id=elder.id,
            pharmacy_id=primary_pharmacy.id,
            status=OrderStatus.PLACED,
            payment_method=PaymentMethod.CASH_ON_DELIVERY,
            requires_prescription=True,
            prescription_verified=False,
            has_pending_changes=False,
            total_amount_inr=round(telma.price_inr + glycomet.price_inr, 2),
            source_channel="VOICE_CALL",
            notes="Pre-listed High-Sensitivity Schedule H Request — Doctor Verification Required",
            symptom_note="Monthly blood pressure & blood sugar maintenance",
            delivery_captain="Captain Rajesh",
            delivery_address=elder.address,
            eta_minutes=eta_mins,
            doctor_verified=False,
        )
        db.add(rx_order)
        db.flush()
        for med in (telma, glycomet):
            db.add(
                OrderItem(
                    order_id=rx_order.id,
                    medicine_code=med.code,
                    medicine_name=med.name,
                    schedule=med.schedule,
                    unit_label=med.unit_label,
                    quantity=1,
                    unit_price_inr=med.price_inr,
                    line_total_inr=med.price_inr,
                    requires_prescription=True,
                    is_usual=True,
                )
            )
        db.add(
            AuditLog(
                order_id=rx_order.id,
                actor_type="ELDER",
                actor_id=str(elder.id),
                action="ORDER_PLACED_PRE_SEEDED",
                from_state=OrderStatus.DRAFT.value,
                to_state=OrderStatus.PLACED.value,
                details='{"sensitivity":"HIGH_SCHEDULE_H","note":"Pharmacist must verify prescribing doctor"}',
            )
        )
        orders_seeded += 1

    db.commit()
    return {
        "medicines_seeded": len(synced_meds),
        "pharmacies_seeded": len(seeded_pharmacies),
        "pharmacy_id": primary_pharmacy.id,
        "elder_id": elder.id,
        "orders_seeded": orders_seeded,
    }
