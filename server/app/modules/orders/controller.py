"""Order workflow controller enforcing state machine, safety rules, and audit logging."""

from datetime import datetime, timezone
import json
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.catalog import controller as catalog_controller
from app.modules.catalog.model import MedicineCatalog
from app.modules.orders.model import (
    AuditLog,
    Order,
    OrderItem,
    OrderStatus,
    OrderSubstitution,
    PaymentMethod,
)
from app.modules.orders.schema import (
    OrderActionActorIn,
    OrderConfirmIn,
    OrderCreateDraftIn,
    OrderDraftPatchIn,
    OrderItemIn,
    OrderAcceptIn,
    OrderRejectIn,
    PharmacistReviewIn,
    SubstitutionDecisionIn,
    SubstitutionProposeIn,
)
from app.modules.users import controller as users_controller

ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.DRAFT: {OrderStatus.PLACED, OrderStatus.REJECTED},
    OrderStatus.PLACED: {OrderStatus.UNDER_REVIEW, OrderStatus.REJECTED},
    OrderStatus.UNDER_REVIEW: {
        OrderStatus.CHANGES_PROPOSED,
        OrderStatus.ACCEPTED,
        OrderStatus.REJECTED,
    },
    OrderStatus.CHANGES_PROPOSED: {OrderStatus.APPROVED, OrderStatus.REJECTED},
    OrderStatus.APPROVED: {OrderStatus.ACCEPTED, OrderStatus.REJECTED},
    OrderStatus.ACCEPTED: {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.REJECTED},
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.REJECTED: set(),
}


def record_audit_log(
    db: Session,
    *,
    order_id: int | None,
    actor_type: str,
    actor_id: str,
    action: str,
    from_state: OrderStatus | str | None = None,
    to_state: OrderStatus | str | None = None,
    details: dict | None = None,
) -> AuditLog:
    """Append an immutable AuditLog entry."""
    entry = AuditLog(
        order_id=order_id,
        actor_type=actor_type,
        actor_id=str(actor_id),
        action=action,
        from_state=from_state.value if isinstance(from_state, OrderStatus) else from_state,
        to_state=to_state.value if isinstance(to_state, OrderStatus) else to_state,
        details=json.dumps(details or {}, ensure_ascii=False),
    )
    db.add(entry)
    return entry


def _load_order_with_relations(db: Session, order_id: int) -> Order:
    """Load an Order with fresh items, substitutions, and audit logs."""
    stmt = (
        select(Order)
        .where(Order.id == order_id)
        .options(
            selectinload(Order.items),
            selectinload(Order.substitutions),
            selectinload(Order.audit_logs),
        )
        .execution_options(populate_existing=True)
    )
    order = db.scalar(stmt)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order id={order_id} not found.",
        )
    return order


def list_orders(
    db: Session,
    elder_id: int | None = None,
    pharmacy_id: int | None = None,
    order_status: OrderStatus | None = None,
) -> list[Order]:
    """List orders optionally filtered by elder, pharmacy, or status."""
    stmt = (
        select(Order)
        .options(
            selectinload(Order.items),
            selectinload(Order.substitutions),
            selectinload(Order.audit_logs),
        )
        .order_by(Order.created_at.desc(), Order.id.desc())
    )
    if elder_id is not None:
        stmt = stmt.where(Order.elder_id == elder_id)
    if pharmacy_id is not None:
        stmt = stmt.where(Order.pharmacy_id == pharmacy_id)
    if order_status is not None:
        stmt = stmt.where(Order.status == order_status)
    return list(db.scalars(stmt).all())


def get_order_or_404(db: Session, order_id: int) -> Order:
    """Public getter for single order."""
    return _load_order_with_relations(db, order_id)


def get_latest_elder_order(db: Session, elder_id: int) -> Order | None:
    """Return the most recent order for an elder, if any."""
    stmt = (
        select(Order)
        .where(Order.elder_id == elder_id)
        .options(
            selectinload(Order.items),
            selectinload(Order.substitutions),
            selectinload(Order.audit_logs),
        )
        .order_by(Order.id.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def get_active_draft_order(db: Session, elder_id: int) -> Order | None:
    """Return elder's active DRAFT order, if present."""
    stmt = (
        select(Order)
        .where(Order.elder_id == elder_id, Order.status == OrderStatus.DRAFT)
        .options(
            selectinload(Order.items),
            selectinload(Order.substitutions),
            selectinload(Order.audit_logs),
        )
        .order_by(Order.id.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def _recalculate_order_totals(order: Order) -> None:
    """Recompute line totals, grand total, and prescription requirement flags."""
    total = 0.0
    requires_rx = False
    for item in order.items:
        item.line_total_inr = round(float(item.unit_price_inr) * int(item.quantity), 2)
        total += item.line_total_inr
        if item.requires_prescription:
            requires_rx = True
    order.total_amount_inr = round(total, 2)
    order.requires_prescription = requires_rx


def _transition_state(
    db: Session,
    order: Order,
    target: OrderStatus,
    *,
    actor_type: str,
    actor_id: str,
    action: str,
    details: dict | None = None,
) -> None:
    """Validate and apply a deterministic state transition with AuditLog emission."""
    current = order.status
    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid state transition: {current.value} -> {target.value}.",
        )
    order.status = target
    order.updated_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        order_id=order.id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        from_state=current,
        to_state=target,
        details=details,
    )


def _validate_and_build_order_item(
    db: Session,
    medicine: MedicineCatalog,
    quantity: int,
    is_usual: bool,
    language: str,
    actor_type: str,
    actor_id: str,
    order_id: int | None,
) -> OrderItem:
    """Evaluate drug schedule policy and build an OrderItem or raise 403 if blocked."""
    evaluation = catalog_controller.evaluate_medicine_policy(medicine, language=language)
    if evaluation.blocked:
        record_audit_log(
            db,
            order_id=order_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action="SCHEDULE_X_BLOCKED",
            from_state=None,
            to_state=None,
            details={
                "medicine_code": medicine.code,
                "medicine_name": medicine.name,
                "schedule": medicine.schedule,
                "reason": evaluation.reason,
            },
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Blocked ({evaluation.schedule}): {medicine.name} — {evaluation.reason}",
        )

    return OrderItem(
        medicine_code=medicine.code,
        medicine_name=medicine.name,
        schedule=medicine.schedule,
        unit_label=medicine.unit_label,
        quantity=quantity,
        unit_price_inr=medicine.price_inr,
        line_total_inr=round(medicine.price_inr * quantity, 2),
        requires_prescription=evaluation.requires_prescription,
        is_usual=is_usual,
    )


def _generate_order_number() -> str:
    """Generate unique human-readable Sahayak order reference."""
    suffix = uuid.uuid4().hex[:6].upper()
    return f"SAH-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{suffix}"


def create_draft_order(
    db: Session,
    payload: OrderCreateDraftIn,
    *,
    source_channel: str = "UI",
    actor_type: str = "ELDER",
    actor_id: str | None = None,
) -> Order:
    """Create a DRAFT order after enforcing drug schedule rules on every item."""
    elder = users_controller.get_elder_or_404(db, payload.elder_id)
    effective_actor_id = actor_id or str(elder.id)

    order = Order(
        order_number=_generate_order_number(),
        elder_id=elder.id,
        pharmacy_id=elder.trusted_pharmacy_id,
        status=OrderStatus.DRAFT,
        payment_method=payload.payment_method,
        source_channel=source_channel,
        notes=payload.notes,
    )
    db.add(order)
    db.flush()

    for item_in in payload.items:
        med = catalog_controller.get_medicine_or_404(db, item_in.medicine_identifier)
        order_item = _validate_and_build_order_item(
            db,
            med,
            quantity=item_in.quantity,
            is_usual=item_in.is_usual,
            language=elder.preferred_language,
            actor_type=actor_type,
            actor_id=effective_actor_id,
            order_id=None,
        )
        order.items.append(order_item)

    _recalculate_order_totals(order)
    record_audit_log(
        db,
        order_id=order.id,
        actor_type=actor_type,
        actor_id=effective_actor_id,
        action="ORDER_DRAFT_CREATED",
        from_state=None,
        to_state=OrderStatus.DRAFT,
        details={
            "source_channel": source_channel,
            "item_count": len(order.items),
            "requires_prescription": order.requires_prescription,
            "total_amount_inr": order.total_amount_inr,
        },
    )
    db.commit()
    return _load_order_with_relations(db, order.id)


def patch_draft_order(db: Session, order_id: int, payload: OrderDraftPatchIn) -> Order:
    """Update draft payment method, address, or notes prior to confirmation."""
    order = _load_order_with_relations(db, order_id)
    if order.status != OrderStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only DRAFT orders can be modified before placement.",
        )
    if payload.payment_method is not None:
        order.payment_method = payload.payment_method
    if payload.notes is not None:
        order.notes = payload.notes.strip()
    if payload.delivery_address is not None:
        order.delivery_address = payload.delivery_address.strip()
    record_audit_log(
        db,
        order_id=order.id,
        actor_type="ELDER",
        actor_id=str(order.elder_id),
        action="ORDER_DRAFT_UPDATED",
        from_state=OrderStatus.DRAFT,
        to_state=OrderStatus.DRAFT,
        details=payload.model_dump(exclude_none=True, mode="json"),
    )
    db.commit()
    return _load_order_with_relations(db, order.id)


def upsert_voice_draft_order(
    db: Session,
    *,
    elder_id: int,
    medicines_with_qty: list[tuple[MedicineCatalog, int, bool]],
    language: str,
    replace_items: bool = False,
    notes: str | None = None,
) -> Order:
    """Create or update a DRAFT order from voice NLU (NEVER places an order)."""
    elder = users_controller.get_elder_or_404(db, elder_id)
    draft = get_active_draft_order(db, elder_id)
    is_new = draft is None

    if draft is None:
        draft = Order(
            order_number=_generate_order_number(),
            elder_id=elder.id,
            pharmacy_id=elder.trusted_pharmacy_id,
            status=OrderStatus.DRAFT,
            payment_method=PaymentMethod.CASH_ON_DELIVERY,
            source_channel="VOICE",
            notes=notes,
        )
        db.add(draft)
        db.flush()
    else:
        draft.source_channel = "VOICE"
        if notes:
            draft.notes = notes
        if replace_items:
            draft.items.clear()
            db.flush()

    existing_by_code = {item.medicine_code: item for item in draft.items}
    added_names: list[str] = []

    for med, qty, is_usual in medicines_with_qty:
        if med.code in existing_by_code:
            existing_item = existing_by_code[med.code]
            existing_item.is_usual = existing_item.is_usual or is_usual
            continue
        order_item = _validate_and_build_order_item(
            db,
            med,
            quantity=qty,
            is_usual=is_usual,
            language=language,
            actor_type="VOICE_ADAPTER",
            actor_id=str(elder.id),
            order_id=draft.id,
        )
        draft.items.append(order_item)
        existing_by_code[med.code] = order_item
        added_names.append(med.name)

    _recalculate_order_totals(draft)
    draft.updated_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        order_id=draft.id,
        actor_type="VOICE_ADAPTER",
        actor_id=str(elder.id),
        action="ORDER_DRAFT_CREATED" if is_new else "ORDER_DRAFT_UPDATED",
        from_state=None if is_new else OrderStatus.DRAFT,
        to_state=OrderStatus.DRAFT,
        details={
            "added_medicines": added_names,
            "total_amount_inr": draft.total_amount_inr,
            "requires_prescription": draft.requires_prescription,
        },
    )
    db.commit()
    return _load_order_with_relations(db, draft.id)


def remove_items_from_draft(
    db: Session,
    order_id: int,
    *,
    identifiers: list[str] | None = None,
    clear_all: bool = False,
) -> tuple[Order, list[str]]:
    """Remove matching items (or all items) from a DRAFT order safely."""
    draft = _load_order_with_relations(db, order_id)
    if draft.status != OrderStatus.DRAFT:
        raise HTTPException(status_code=409, detail="Only DRAFT orders can be modified.")
    removed_names: list[str] = []
    if clear_all:
        removed_names = [item.medicine_name for item in draft.items]
        draft.items.clear()
    else:
        needles = [str(i).strip().lower() for i in (identifiers or []) if str(i).strip()]
        kept = []
        for item in draft.items:
            if any(
                n == item.medicine_code.lower()
                or n in item.medicine_name.lower()
                for n in needles
            ):
                removed_names.append(item.medicine_name)
            else:
                kept.append(item)
        draft.items[:] = kept
    db.flush()
    _recalculate_order_totals(draft)
    draft.updated_at = datetime.now(timezone.utc)
    if removed_names:
        record_audit_log(
            db,
            order_id=draft.id,
            actor_type="VOICE_ADAPTER",
            actor_id=str(draft.elder_id),
            action="ORDER_DRAFT_ITEM_REMOVED",
            from_state=OrderStatus.DRAFT,
            to_state=OrderStatus.DRAFT,
            details={"removed": removed_names, "total_amount_inr": draft.total_amount_inr},
        )
    db.commit()
    return _load_order_with_relations(db, draft.id), removed_names


def add_item_to_draft(
    db: Session,
    order_id: int,
    item_in: OrderItemIn,
    *,
    actor_type: str = "ELDER",
    actor_id: str | None = None,
) -> Order:
    """Add an item to an existing DRAFT order, blocking restricted schedules."""
    order = _load_order_with_relations(db, order_id)
    if order.status != OrderStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Items can only be added while order is in DRAFT (current: {order.status.value}).",
        )
    elder = users_controller.get_elder_or_404(db, order.elder_id)
    med = catalog_controller.get_medicine_or_404(db, item_in.medicine_identifier)
    eff_actor_id = actor_id or str(elder.id)

    existing = next((i for i in order.items if i.medicine_code == med.code), None)
    if existing is not None:
        existing.quantity += item_in.quantity
    else:
        order_item = _validate_and_build_order_item(
            db,
            med,
            quantity=item_in.quantity,
            is_usual=item_in.is_usual,
            language=elder.preferred_language,
            actor_type=actor_type,
            actor_id=eff_actor_id,
            order_id=order.id,
        )
        order.items.append(order_item)

    _recalculate_order_totals(order)
    order.updated_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        order_id=order.id,
        actor_type=actor_type,
        actor_id=eff_actor_id,
        action="DRAFT_ITEM_ADDED",
        from_state=OrderStatus.DRAFT,
        to_state=OrderStatus.DRAFT,
        details={"medicine_code": med.code, "medicine_name": med.name, "quantity": item_in.quantity},
    )
    db.commit()
    return _load_order_with_relations(db, order.id)


def confirm_order(db: Session, order_id: int, payload: OrderConfirmIn) -> Order:
    """Explicit UI confirmation transitioning DRAFT -> PLACED (never allowed via voice)."""
    order = _load_order_with_relations(db, order_id)
    elder = users_controller.get_elder_or_404(db, order.elder_id)

    if not payload.confirmed_via_ui or payload.actor_type.upper().strip() == "VOICE_ADAPTER":
        record_audit_log(
            db,
            order_id=order.id,
            actor_type=payload.actor_type,
            actor_id=payload.actor_id,
            action="VOICE_CONFIRM_BLOCKED",
            from_state=order.status,
            to_state=order.status,
            details={"reason": "Voice cannot place an order; explicit UI confirm required."},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Voice cannot place an order. Explicit on-screen button confirmation is required.",
        )

    users_controller.verify_family_or_elder_actor(db, elder, payload.actor_type, payload.actor_id)

    if not order.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot confirm an empty draft order.",
        )

    if payload.payment_method is not None:
        order.payment_method = payload.payment_method

    _transition_state(
        db,
        order,
        OrderStatus.PLACED,
        actor_type=payload.actor_type.upper(),
        actor_id=payload.actor_id,
        action="ORDER_PLACED",
        details={
            "payment_method": order.payment_method.value,
            "total_amount_inr": order.total_amount_inr,
            "requires_prescription": order.requires_prescription,
        },
    )
    db.commit()
    return _load_order_with_relations(db, order.id)


def compute_eta_minutes(db: Session, pharmacy_id: int) -> int:
    """Estimate realistic doorstep delivery ETA in minutes from pharmacy distance."""
    pharmacy = users_controller.get_pharmacy_or_404(db, pharmacy_id)
    return max(8, round(8 + float(pharmacy.distance_km) * 5))


def start_pharmacist_review(
    db: Session, order_id: int, payload: PharmacistReviewIn
) -> Order:
    """Pharmacist begins reviewing a PLACED order (PLACED -> UNDER_REVIEW)."""
    order = _load_order_with_relations(db, order_id)
    order.prescription_verified = payload.prescription_verified
    if payload.prescribing_doctor_name:
        order.prescribing_doctor_name = payload.prescribing_doctor_name.strip()
    if payload.doctor_reg_number:
        order.doctor_reg_number = payload.doctor_reg_number.strip()
    if payload.doctor_verified:
        order.doctor_verified = True
    _transition_state(
        db,
        order,
        OrderStatus.UNDER_REVIEW,
        actor_type="PHARMACIST",
        actor_id=payload.pharmacist_name,
        action="ORDER_UNDER_REVIEW",
        details={
            "prescription_verified": payload.prescription_verified,
            "prescribing_doctor_name": order.prescribing_doctor_name,
            "doctor_reg_number": order.doctor_reg_number,
        },
    )
    db.commit()
    return _load_order_with_relations(db, order.id)


def propose_substitution(
    db: Session, order_id: int, payload: SubstitutionProposeIn
) -> Order:
    """Pharmacist proposes a medicine substitution (UNDER_REVIEW -> CHANGES_PROPOSED)."""
    order = _load_order_with_relations(db, order_id)
    if order.status != OrderStatus.UNDER_REVIEW:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Substitutions can only be proposed during UNDER_REVIEW (current: {order.status.value}).",
        )

    orig_item = next(
        (i for i in order.items if i.medicine_code == payload.original_medicine_code),
        None,
    )
    if orig_item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Original item '{payload.original_medicine_code}' not in order {order.order_number}.",
        )

    elder = users_controller.get_elder_or_404(db, order.elder_id)

    # Check if the substitution matches any catalog medicine (or mentions a blocked Schedule X drug)
    matched_in_text = catalog_controller.match_medicines_in_text(
        db, f"{payload.proposed_medicine_identifier} {payload.proposed_medicine_name or ''}"
    )
    for mentioned_med in matched_in_text:
        mentioned_eval = catalog_controller.evaluate_medicine_policy(
            mentioned_med, language=elder.preferred_language
        )
        if mentioned_eval.blocked:
            record_audit_log(
                db,
                order_id=order.id,
                actor_type="PHARMACIST",
                actor_id=payload.pharmacist_name,
                action="SCHEDULE_X_SUBSTITUTION_BLOCKED",
                from_state=order.status,
                to_state=order.status,
                details={
                    "proposed_medicine": mentioned_med.name,
                    "schedule": mentioned_med.schedule,
                },
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Blocked ({mentioned_eval.schedule}): {mentioned_med.name} cannot be proposed as a substitution.",
            )

    try:
        proposed_med = catalog_controller.get_medicine_or_404(
            db, payload.proposed_medicine_identifier
        )
        proposed_code = proposed_med.code
        proposed_name = payload.proposed_medicine_name or proposed_med.name
        proposed_schedule = proposed_med.schedule
        proposed_price = (
            payload.proposed_unit_price_inr
            if payload.proposed_unit_price_inr is not None
            else proposed_med.price_inr
        )
    except HTTPException as exc:
        if exc.status_code != status.HTTP_404_NOT_FOUND:
            raise
        # Support pharmacist-proposed generic equivalents (e.g. "Telmisartan 40mg Generic")
        if "generic" not in payload.proposed_medicine_identifier.lower() and not payload.proposed_medicine_name:
            raise
        proposed_code = f"GEN-{orig_item.medicine_code}"
        proposed_name = payload.proposed_medicine_name or payload.proposed_medicine_identifier.strip()
        proposed_schedule = orig_item.schedule
        proposed_price = (
            payload.proposed_unit_price_inr
            if payload.proposed_unit_price_inr is not None
            else round(orig_item.unit_price_inr * 0.45, 2)
        )

    substitution = OrderSubstitution(
        order_id=order.id,
        original_medicine_code=orig_item.medicine_code,
        original_medicine_name=orig_item.medicine_name,
        proposed_medicine_code=proposed_code,
        proposed_medicine_name=proposed_name,
        proposed_schedule=proposed_schedule,
        proposed_unit_price_inr=proposed_price,
        proposed_quantity=payload.proposed_quantity,
        reason=payload.reason,
        proposed_by_pharmacist=payload.pharmacist_name,
        status="PENDING",
    )
    order.substitutions.append(substitution)
    order.has_pending_changes = True

    _transition_state(
        db,
        order,
        OrderStatus.CHANGES_PROPOSED,
        actor_type="PHARMACIST",
        actor_id=payload.pharmacist_name,
        action="SUBSTITUTION_PROPOSED",
        details={
            "original": orig_item.medicine_name,
            "proposed": proposed_name,
            "reason": payload.reason,
        },
    )
    db.commit()
    return _load_order_with_relations(db, order.id)


def approve_or_reject_change(
    db: Session, order_id: int, payload: SubstitutionDecisionIn
) -> Order:
    """Elder or consent-linked family approves/rejects proposed substitution."""
    order = _load_order_with_relations(db, order_id)
    if order.status != OrderStatus.CHANGES_PROPOSED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"No pending changes awaiting approval (current status: {order.status.value}).",
        )

    elder = users_controller.get_elder_or_404(db, order.elder_id)
    users_controller.verify_family_or_elder_actor(db, elder, payload.actor_type, payload.actor_id)

    pending_subs = [s for s in order.substitutions if s.status == "PENDING"]
    if not pending_subs:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order has no pending substitution records.",
        )

    now = datetime.now(timezone.utc)
    if payload.approved:
        for sub in pending_subs:
            target_item = next(
                (i for i in order.items if i.medicine_code == sub.original_medicine_code),
                None,
            )
            if sub.proposed_medicine_code.startswith("GEN-"):
                policy = catalog_controller.get_schedule_policy(sub.proposed_schedule)
                if target_item is not None:
                    target_item.medicine_code = sub.proposed_medicine_code
                    target_item.medicine_name = sub.proposed_medicine_name
                    target_item.schedule = sub.proposed_schedule
                    target_item.quantity = sub.proposed_quantity
                    target_item.unit_price_inr = sub.proposed_unit_price_inr
                    target_item.requires_prescription = bool(
                        policy.get("requires_prescription", False)
                    )
            else:
                proposed_med = catalog_controller.get_medicine_or_404(db, sub.proposed_medicine_code)
                eval_out = catalog_controller.evaluate_medicine_policy(
                    proposed_med, language=elder.preferred_language
                )
                if target_item is not None:
                    target_item.medicine_code = proposed_med.code
                    target_item.medicine_name = proposed_med.name
                    target_item.schedule = proposed_med.schedule
                    target_item.unit_label = proposed_med.unit_label
                    target_item.quantity = sub.proposed_quantity
                    target_item.unit_price_inr = proposed_med.price_inr
                    target_item.requires_prescription = eval_out.requires_prescription

            sub.status = "APPROVED"
            sub.approved_by_actor_type = payload.actor_type.upper()
            sub.approved_by_actor_id = payload.actor_id
            sub.resolved_at = now

        _recalculate_order_totals(order)
        order.has_pending_changes = False
        _transition_state(
            db,
            order,
            OrderStatus.APPROVED,
            actor_type=payload.actor_type.upper(),
            actor_id=payload.actor_id,
            action="SUBSTITUTION_APPROVED",
            details={
                "note": payload.note,
                "updated_total_inr": order.total_amount_inr,
            },
        )
    else:
        for sub in pending_subs:
            sub.status = "REJECTED"
            sub.approved_by_actor_type = payload.actor_type.upper()
            sub.approved_by_actor_id = payload.actor_id
            sub.resolved_at = now
        order.has_pending_changes = False
        order.rejection_reason = payload.note or "Proposed substitution declined by elder/family."
        _transition_state(
            db,
            order,
            OrderStatus.REJECTED,
            actor_type=payload.actor_type.upper(),
            actor_id=payload.actor_id,
            action="SUBSTITUTION_REJECTED",
            details={"reason": order.rejection_reason},
        )

    db.commit()
    return _load_order_with_relations(db, order.id)


def accept_order(db: Session, order_id: int, payload: OrderAcceptIn) -> Order:
    """Pharmacist accepts order only after review and any pending substitution approvals."""
    order = _load_order_with_relations(db, order_id)

    has_unresolved_sub = order.has_pending_changes or any(
        s.status == "PENDING" for s in order.substitutions
    )
    if order.status == OrderStatus.CHANGES_PROPOSED or has_unresolved_sub:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pharmacist substitutions require elder/family approval via POST /api/orders/{id}/approve-change before acceptance.",
        )

    if order.requires_prescription and not payload.prescription_verified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Schedule H/H1 prescription verification is required before accepting this order.",
        )

    if payload.prescribing_doctor_name:
        order.prescribing_doctor_name = payload.prescribing_doctor_name.strip()
    if payload.doctor_reg_number:
        order.doctor_reg_number = payload.doctor_reg_number.strip()
    if payload.doctor_verified:
        order.doctor_verified = True

    if order.requires_prescription and payload.require_doctor_details:
        if not order.prescribing_doctor_name or not order.doctor_reg_number or not order.doctor_verified:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="High-sensitivity Schedule H/H1 order requires prescribing doctor's name, registration number, and pharmacist confirmation.",
            )

    order.prescription_verified = payload.prescription_verified
    if not order.eta_minutes:
        order.eta_minutes = compute_eta_minutes(db, order.pharmacy_id)
    if order.status == OrderStatus.PLACED:
        _transition_state(
            db,
            order,
            OrderStatus.UNDER_REVIEW,
            actor_type="PHARMACIST",
            actor_id=payload.pharmacist_name,
            action="PHARMACIST_REVIEW_STARTED",
            details={"prescription_verified": payload.prescription_verified, "fast_track": True},
        )
    _transition_state(
        db,
        order,
        OrderStatus.ACCEPTED,
        actor_type="PHARMACIST",
        actor_id=payload.pharmacist_name,
        action="ORDER_ACCEPTED",
        details={
            "prescription_verified": payload.prescription_verified,
            "doctor_verified": order.doctor_verified,
            "prescribing_doctor_name": order.prescribing_doctor_name,
            "doctor_reg_number": order.doctor_reg_number,
        },
    )
    db.commit()
    return _load_order_with_relations(db, order.id)


def dispatch_order(db: Session, order_id: int, payload: OrderActionActorIn) -> Order:
    """Pharmacist dispatches accepted order (ACCEPTED -> OUT_FOR_DELIVERY)."""
    order = _load_order_with_relations(db, order_id)
    from sqlalchemy import update
    from app.modules.workspace.model import Stock
    from app.modules.catalog.model import PharmacyMedicinePrice

    if order.status != OrderStatus.ACCEPTED:
        raise HTTPException(409, "Only accepted orders can be dispatched.")
    for item in order.items:
        level = db.scalar(select(Stock).where(Stock.pharmacy_id == order.pharmacy_id, Stock.code == item.medicine_code))
        if level is None:
            raise HTTPException(409, "Stock must be recorded before dispatch.")
        taken = db.execute(update(Stock).where(Stock.id == level.id, Stock.packs >= item.quantity)
            .values(packs=Stock.packs - item.quantity))
        if not taken.rowcount:
            raise HTTPException(409, f"Insufficient stock for {item.medicine_name}.")
        if level.packs == 0:
            db.execute(update(PharmacyMedicinePrice).where(PharmacyMedicinePrice.pharmacy_id == order.pharmacy_id,
                PharmacyMedicinePrice.medicine_code == item.medicine_code).values(in_stock=False))
    if not order.delivery_captain:
        order.delivery_captain = "Captain Rajesh"
    if not order.eta_minutes:
        order.eta_minutes = compute_eta_minutes(db, order.pharmacy_id)
    _transition_state(
        db,
        order,
        OrderStatus.OUT_FOR_DELIVERY,
        actor_type="PHARMACIST",
        actor_id=payload.pharmacist_name,
        action="OUT_FOR_DELIVERY",
        details={
            "payment_method": order.payment_method.value,
            "delivery_captain": order.delivery_captain,
            "eta_minutes": order.eta_minutes,
        },
    )
    db.commit()
    return _load_order_with_relations(db, order.id)


def lock_verified_call_order(
    db: Session,
    *,
    order_id: int,
    pharmacy_id: int,
    delivery_address: str,
    delivery_captain: str = "Captain Rajesh",
    symptom_note: str | None = None,
) -> Order:
    """Lock order after verified 5-state voice call location confirmation."""
    order = _load_order_with_relations(db, order_id)
    if not order.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot lock an empty order.",
        )

    order.pharmacy_id = pharmacy_id
    for item in order.items:
        med = catalog_controller.get_medicine_or_404(db, item.medicine_code)
        eval_out = catalog_controller.evaluate_medicine_policy(med)
        if eval_out.blocked:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Blocked ({eval_out.schedule}): {med.name} cannot be ordered.",
            )
        item.unit_price_inr = catalog_controller.get_pharmacy_unit_price(db, pharmacy_id, med)
        item.requires_prescription = eval_out.requires_prescription

    _recalculate_order_totals(order)
    order.delivery_captain = delivery_captain
    order.delivery_address = delivery_address
    order.eta_minutes = compute_eta_minutes(db, pharmacy_id)
    if symptom_note:
        order.symptom_note = symptom_note
    order.source_channel = "VOICE_CALL_VERIFIED"

    if order.status == OrderStatus.DRAFT:
        _transition_state(
            db,
            order,
            OrderStatus.PLACED,
            actor_type="ELDER",
            actor_id=str(order.elder_id),
            action="ORDER_LOCKED_BY_VERIFIED_CALL",
            details={
                "pharmacy_id": pharmacy_id,
                "delivery_captain": delivery_captain,
                "eta_minutes": order.eta_minutes,
                "delivery_address": delivery_address,
                "total_amount_inr": order.total_amount_inr,
                "requires_prescription": order.requires_prescription,
            },
        )
    db.commit()
    return _load_order_with_relations(db, order.id)


def deliver_order(db: Session, order_id: int, payload: OrderActionActorIn) -> Order:
    """Mark order delivered upon Cash or UPI collection at doorstep."""
    order = _load_order_with_relations(db, order_id)
    _transition_state(
        db,
        order,
        OrderStatus.DELIVERED,
        actor_type="PHARMACIST",
        actor_id=payload.pharmacist_name,
        action="DELIVERED",
        details={
            "payment_method": order.payment_method.value,
            "collected_amount_inr": order.total_amount_inr,
        },
    )
    db.commit()
    return _load_order_with_relations(db, order.id)


def reject_order(db: Session, order_id: int, payload: OrderRejectIn) -> Order:
    """Reject an order with recorded reason."""
    order = _load_order_with_relations(db, order_id)
    order.rejection_reason = payload.reason
    order.has_pending_changes = False
    _transition_state(
        db,
        order,
        OrderStatus.REJECTED,
        actor_type=payload.actor_type.upper(),
        actor_id=payload.actor_id,
        action="ORDER_REJECTED",
        details={"reason": payload.reason},
    )
    db.commit()
    return _load_order_with_relations(db, order.id)


def get_order_audit_logs(db: Session, order_id: int) -> list[AuditLog]:
    """Return immutable chronological audit trail for an order."""
    _load_order_with_relations(db, order_id)
    stmt = (
        select(AuditLog)
        .where(AuditLog.order_id == order_id)
        .order_by(AuditLog.id.asc())
    )
    return list(db.scalars(stmt).all())
