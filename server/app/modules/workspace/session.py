"""Demo sessions. Identity selection is intentionally passwordless."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.config.database import Base, get_db
from app.modules.orders.model import Order
from app.modules.users.model import Elder, Pharmacy

router = APIRouter(prefix="/api/session", tags=["demo sessions"])
COOKIE = "sahayak_demo"


class DemoSession(Base):
    __tablename__ = "demo_sessions"
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    role: Mapped[str]
    profile_id: Mapped[int]
    expires: Mapped[datetime]


class Login(BaseModel):
    role: Literal["USER", "PHARMACY"]
    profile_id: int = Field(gt=0)


def current(request, db):
    raw = request.cookies.get(COOKIE, "")
    session = db.get(DemoSession, sha256(raw.encode()).hexdigest()) if raw else None
    if session and session.expires > datetime.now(timezone.utc).replace(tzinfo=None):
        return session
    return None


def public_session(row):
    return {"role": row.role, "profile_id": row.profile_id, "expires": row.expires.isoformat()+"Z"} if row else None


@router.get("/options")
def options(role: Literal["USER", "PHARMACY"], db: Session = Depends(get_db)):
    table = Elder if role == "USER" else Pharmacy
    return [{"id": i, "name": n} for i,n in db.execute(select(table.id,table.name).order_by(table.id))]


@router.get("")
def get_session(request: Request, db: Session = Depends(get_db)):
    return public_session(current(request, db))


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    if current(request, db):
        raise HTTPException(409, "Sign out before starting another session.")
    if not db.get(Elder if body.role=="USER" else Pharmacy,body.profile_id):
        raise HTTPException(404, "Profile not found.")
    raw = token_urlsafe(36)
    row = DemoSession(token_hash=sha256(raw.encode()).hexdigest(),role=body.role,profile_id=body.profile_id,
                      expires=datetime.now(timezone.utc).replace(tzinfo=None)+timedelta(hours=8))
    db.add(row)
    db.commit()
    response.set_cookie(COOKIE,raw,httponly=True,samesite="strict",secure=request.url.scheme=="https",max_age=28800)
    return public_session(row)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    row = current(request, db)
    if row:
        db.delete(row)
        db.commit()
    response.delete_cookie(COOKIE)
    return {"signed_out": True}


async def guard(request: Request, db: Session = Depends(get_db)):
    path = request.url.path.rstrip("/")
    row = current(request,db)
    if path == "/api/tracking/captain-position":
        return
    if path == "/api/users/register" and not row:
        return
    if not row:
        raise HTTPException(401, "Please sign in to your demo workspace.")
    customer = row.role == "USER"
    profile = row.profile_id
    parts = path.split("/")[2:]
    def require(condition):
        if not condition:
            raise HTTPException(403, "This resource is outside your workspace.")
    if parts[0]=="ops":
        require(not customer)
        if parts[1]=="pharmacies":
            require(parts[2]==str(profile))
        else:
            from app.modules.ops.model import Supplier, Batch, PurchaseOrder, Prescription
            model={"suppliers":Supplier,"batches":Batch,"purchase-orders":PurchaseOrder,"prescriptions":Prescription}.get(parts[1])
            resource=db.get(model,int(parts[2])) if model and parts[2].isdigit() else None
            require(resource and resource.pharmacy_id==profile)
        return
    if parts[0] == "catalog":
        return
    if parts[0] == "workspace":
        require(len(parts)>2 and parts[1]==("customer" if customer else "pharmacy") and parts[2]==str(profile))
        return
    if parts[0] == "voice":
        require(customer)
        if request.method == "POST":
            body = await request.json() if "json" in request.headers.get("content-type","") else await request.form()
            require(str(body.get("elder_id",1))==str(profile))
        return
    if parts[0] == "users":
        if parts[1]=="elders" and len(parts)>2:
            require(customer and parts[2]==str(profile))
        else:
            require(parts[1]=="pharmacies" and request.method=="GET")
        return
    if parts[0]=="orders" and len(parts)==1:
        require(request.query_params.get("elder_id" if customer else "pharmacy_id")==str(profile))
        return
    if parts[0]=="orders" and parts[1]=="draft":
        require(customer and str((await request.json()).get("elder_id"))==str(profile))
        return
    if parts[0] in ("orders","tracking"):
        key = parts[1] if parts[0]=="orders" else parts[2]
        order = db.get(Order,int(key)) if key.isdigit() else None
        require(order and (order.elder_id if customer else order.pharmacy_id)==profile)
        if request.method in ("POST", "PUT", "PATCH"):
            if request.method in ("PUT", "PATCH") and parts[0] == "orders" and len(parts) == 2:
                require(customer)
            else:
                require((parts[-1] in ("items","confirm","approve-change","customer-position"))==customer)
        return
    require(False)


@router.get("/roster")
def roster(request: Request, db: Session = Depends(get_db)):
    row = current(request, db)
    if not row:
        raise HTTPException(401, "Please sign in.")
    if row.role=="USER":
        from app.modules.users.schema import ElderOut
        return [ElderOut.model_validate(db.get(Elder,row.profile_id))]
    return [{"id": i,"name": n} for i,n in db.execute(select(Elder.id,Elder.name).join(Order,Order.elder_id==Elder.id)
            .where(Order.pharmacy_id==row.profile_id).distinct())]


class ConversationLabel(Base):
    __tablename__ = "conversation_labels"
    session_id: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str]
    archived: Mapped[bool] = mapped_column(default=False)


class HistoryAction(BaseModel):
    action: Literal["rename","archive","restore","delete"]
    title: str = Field(default="",max_length=80)


def patient(request, db):
    row = current(request,db)
    if not row or row.role!="USER":
        raise HTTPException(403,"Customer session required.")
    return row.profile_id


@router.get("/conversations")
def conversations(request: Request, db: Session = Depends(get_db)):
    from app.modules.voice.model import VoiceCallSession, VoiceTurnLog
    eid = patient(request,db)
    sessions = db.scalars(select(VoiceCallSession).where(VoiceCallSession.elder_id==eid).order_by(VoiceCallSession.updated_at.desc()).limit(100))
    entries = []
    for s in sessions:
        turns = db.scalars(select(VoiceTurnLog).where(VoiceTurnLog.session_id==s.session_id,VoiceTurnLog.elder_id==eid).order_by(VoiceTurnLog.id)).all()
        if not turns:
            continue
        label = db.get(ConversationLabel,s.session_id)
        entries.append({"id":s.session_id,"title":label.title if label else turns[0].transcript[:60],
            "archived":bool(label and label.archived),"time":turns[-1].created_at.isoformat(),"language":turns[-1].language})
    return entries


@router.api_route("/conversations/{sid}",methods=["GET","POST"])
def conversation(sid: str, request: Request, body: HistoryAction | None = None, db: Session = Depends(get_db)):
    from app.modules.voice.model import VoiceCallSession, VoiceTurnLog
    from app.modules.workspace.model import PendingBoxChange, SearchContext
    from sqlalchemy import delete
    eid = patient(request,db)
    session = db.scalar(select(VoiceCallSession).where(VoiceCallSession.session_id==sid,VoiceCallSession.elder_id==eid))
    if not session:
        raise HTTPException(404,"Conversation not found.")
    turns = select(VoiceTurnLog).where(VoiceTurnLog.session_id==sid,VoiceTurnLog.elder_id==eid).order_by(VoiceTurnLog.id)
    if request.method=="GET":
        return [{"user":t.transcript,"assistant":t.readback_text} for t in db.scalars(turns)]
    if not body:
        raise HTTPException(422,"Choose an action.")
    if body.action=="delete":
        for table in (VoiceTurnLog,PendingBoxChange,SearchContext,ConversationLabel):
            db.execute(delete(table).where(table.session_id==sid))
        db.delete(session)
    else:
        first = db.scalars(turns).first()
        label = db.get(ConversationLabel,sid) or ConversationLabel(session_id=sid,title=first.transcript[:60] if first else "Conversation")
        if body.action=="rename":
            if not body.title.strip():
                raise HTTPException(422,"Enter a title.")
            label.title=body.title.strip()
        else:
            label.archived=body.action=="archive"
        db.add(label)
    db.commit()
    return {"saved": True}
