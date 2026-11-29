from typing import Literal
from pydantic import BaseModel, Field


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    address: str = Field(min_length=2, max_length=300)
    phone: str = Field(min_length=6, max_length=30)


class NoteIn(BaseModel):
    kind: Literal["Condition", "Chronic disease", "Health history", "Taken", "Skipped"]
    description: str = Field(min_length=2, max_length=500)


class IntakeBatchIn(BaseModel):
    medicine_codes: list[str] | None = None
    quantity: int = Field(default=1, ge=1, le=20)
    note: str | None = Field(default=None, max_length=500)


class MedicineChange(BaseModel):
    code: str
    action: Literal["Add", "Taken", "Remove"]
    quantity: int = Field(default=1, ge=1, le=999)
    approved: Literal[True]


class RoutineIn(BaseModel):
    code: str
    at: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    quantity: int = Field(ge=1, le=99)


class PurchaseIn(BaseModel):
    code: str
    packs: int = Field(ge=1, le=10000)
    supplier: str = Field(min_length=2, max_length=150)
    auto_approve: bool = False


class StockIn(BaseModel):
    code: str
    packs: int = Field(ge=0, le=100000)
    price: float = Field(gt=0, le=100000, allow_inf_nan=False)


class LocationIn(BaseModel):
    address: str = Field(min_length=2, max_length=300)
    distance_km: float = Field(ge=0, le=500, allow_inf_nan=False)
