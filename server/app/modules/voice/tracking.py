"""Short-lived delivery location sharing for the Sahayak demo."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.config.database import Base, get_db
from app.modules.orders.model import Order, OrderStatus
from app.modules.voice.model import VoiceCallSession

router = APIRouter(prefix="/api/tracking", tags=["tracking"])


class DeliveryShare(Base):
    __tablename__ = "delivery_shares"

    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    token_hash: Mapped[str] = mapped_column(unique=True, index=True)
    expires_at: Mapped[datetime]
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    updated_at: Mapped[datetime | None]


class CaptainLinkIn(BaseModel):
    pharmacy_id: int


class CaptainPositionIn(BaseModel):
    token: str = Field(min_length=40, max_length=80)
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class CustomerTrackingIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=80)


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def current_position(db: Session, order: Order | None) -> dict | None:
    if order is None or order.status != OrderStatus.OUT_FOR_DELIVERY:
        return None
    share = db.get(DeliveryShare, order.id)
    if not share or share.expires_at <= now() or not share.updated_at:
        return None
    if share.updated_at < now() - timedelta(minutes=3):
        return None
    return {"latitude": share.latitude, "longitude": share.longitude,
            "updated_at": share.updated_at.replace(tzinfo=timezone.utc)}


@router.post("/orders/{order_id}/captain-link")
def issue_link(order_id: int, body: CaptainLinkIn, response: Response, db: Session = Depends(get_db)):
    # This follows the existing demo pharmacy selector. Production requires real identity and authorization.
    order = db.get(Order, order_id)
    if not order or order.pharmacy_id != body.pharmacy_id:
        raise HTTPException(404, "Order not found.")
    if order.status != OrderStatus.OUT_FOR_DELIVERY:
        raise HTTPException(409, "Dispatch the order before sharing its location.")
    token = token_urlsafe(32)
    share = db.get(DeliveryShare, order_id) or DeliveryShare(order_id=order_id)
    share.token_hash = digest(token)
    share.expires_at = now() + timedelta(hours=4)
    share.latitude = share.longitude = share.updated_at = None
    db.add(share)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"token": token}


@router.post("/captain-position")
def report_position(body: CaptainPositionIn, db: Session = Depends(get_db)):
    share = db.scalar(select(DeliveryShare).where(DeliveryShare.token_hash == digest(body.token)))
    order = db.get(Order, share.order_id) if share else None
    if not share or share.expires_at <= now() or not order or order.status != OrderStatus.OUT_FOR_DELIVERY:
        raise HTTPException(404, "This delivery link has expired.")
    share.latitude, share.longitude = body.latitude, body.longitude
    share.updated_at = now()
    db.commit()
    return {"ok": True}


@router.post("/orders/{order_id}/customer-position")
def read_position(order_id: int, body: CustomerTrackingIn, response: Response, db: Session = Depends(get_db)):
    session = db.scalar(select(VoiceCallSession).where(VoiceCallSession.session_id == body.session_id))
    order = db.get(Order, order_id)
    if not session or not order or session.elder_id != order.elder_id:
        raise HTTPException(404, "Order not found.")
    response.headers["Cache-Control"] = "no-store"
    return {"position": current_position(db, order), "status": order.status.value}
