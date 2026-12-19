from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field

CurrencyCode = Literal["USD", "INR", "GBP", "JPY", "CNY", "EUR"]


class UserRegister(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ExpenseCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    category: Literal["Travel", "Software", "Meals", "Supplies", "Other"]
    amount: float = Field(..., gt=0)
    currency: CurrencyCode = "USD"
    expense_date: str = Field(..., min_length=8, max_length=20)
    receipt_note: Optional[str] = ""


class ExpenseDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: Optional[str] = ""


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    expense_id: int
    actor_id: int
    actor_name: str
    action: str
    comment: str
    timestamp: datetime


class ExpenseOut(BaseModel):
    id: int
    user_id: int
    owner_name: str
    owner_email: str
    title: str
    category: str
    amount: float
    currency: CurrencyCode = "USD"
    base_currency: str = "USD"
    fx_rate_used: float = 1.0
    amount_in_base: float = 0.0
    expense_date: str
    status: str
    receipt_note: str
    created_at: datetime
    audit_logs: list[AuditLogOut] = []


class SummaryOut(BaseModel):
    pending_count: int
    pending_total: float
    approved_count: int
    approved_total: float
    rejected_count: int
    rejected_total: float
