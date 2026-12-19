import csv
import io
import os
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_manager,
    verify_password,
)
from database import Base, SessionLocal, engine, get_db
from models import AuditLog, Expense, User
from schemas import (
    AuditLogOut,
    ExpenseCreate,
    ExpenseDecision,
    ExpenseOut,
    SummaryOut,
    TokenResponse,
    UserLogin,
    UserOut,
    UserRegister,
)

load_dotenv()
Base.metadata.create_all(bind=engine)

BASE_CURRENCY = os.getenv("BASE_CURRENCY", "USD").upper()

# Static fallback rates relative to USD (1 unit of currency -> USD)
USD_RATES = {
    "USD": 1.0,
    "INR": 0.0118,
    "GBP": 1.27,
    "JPY": 0.0066,
    "CNY": 0.138,
    "EUR": 1.08,
}


def convert_to_base(amount: float, currency: str) -> tuple[str, float, float]:
    code = (currency or "USD").upper()
    if code not in USD_RATES:
        raise HTTPException(status_code=400, detail=f"Unsupported currency: {code}")

    base = BASE_CURRENCY if BASE_CURRENCY in USD_RATES else "USD"
    rate = USD_RATES[code] / USD_RATES[base]
    amount_in_base = round(amount * rate, 2)
    return base, round(rate, 6), amount_in_base


def seed_demo_users() -> None:
    if os.getenv("SEED_DEMO_USERS", "false").lower() != "true":
        return

    mgr_email = os.getenv("DEMO_MANAGER_EMAIL", "manager@opsflow.local").lower()
    mgr_pass = os.getenv("DEMO_MANAGER_PASSWORD", "Manager123!")
    emp_email = os.getenv("DEMO_EMPLOYEE_EMAIL", "employee@opsflow.local").lower()
    emp_pass = os.getenv("DEMO_EMPLOYEE_PASSWORD", "Employee123!")

    db = SessionLocal()
    try:
        if not db.query(User).filter(User.email == mgr_email).first():
            db.add(
                User(
                    name="Demo Manager",
                    email=mgr_email,
                    password_hash=hash_password(mgr_pass),
                    role="manager",
                )
            )
        if not db.query(User).filter(User.email == emp_email).first():
            db.add(
                User(
                    name="Demo Employee",
                    email=emp_email,
                    password_hash=hash_password(emp_pass),
                    role="employee",
                )
            )
        db.commit()
    finally:
        db.close()


seed_demo_users()

app = FastAPI(title="OpsFlow API", version="1.1.0")

allowed_origins_env = os.getenv("CORS_ORIGINS", "*")
allowed_origins = (
    ["*"]
    if allowed_origins_env.strip() == "*"
    else [o.strip() for o in allowed_origins_env.split(",") if o.strip()]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=allowed_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RoleUpdateRequest(BaseModel):
    role: str = Field(..., pattern="^(employee|manager)$")


def serialize_expense(exp: Expense) -> ExpenseOut:
    currency = getattr(exp, "currency", "USD") or "USD"
    base_currency = getattr(exp, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
    fx_rate_used = getattr(exp, "fx_rate_used", 1.0)
    amount_in_base = getattr(exp, "amount_in_base", exp.amount)

    data = {
        "id": exp.id,
        "user_id": exp.user_id,
        "owner_name": exp.owner.name,
        "owner_email": exp.owner.email,
        "title": exp.title,
        "category": exp.category,
        "amount": round(exp.amount, 2),
        "expense_date": exp.expense_date,
        "status": exp.status,
        "receipt_note": exp.receipt_note or "",
        "created_at": exp.created_at,
        "audit_logs": [
            AuditLogOut(
                id=log.id,
                expense_id=log.expense_id,
                actor_id=log.actor_id,
                actor_name=log.actor.name,
                action=log.action,
                comment=log.comment or "",
                timestamp=log.timestamp,
            )
            for log in sorted(exp.audit_logs, key=lambda l: l.timestamp, reverse=True)
        ],
    }

    # Include currency fields if your ExpenseOut schema defines them
    fields = getattr(ExpenseOut, "model_fields", {})
    if "currency" in fields:
        data["currency"] = currency
    if "base_currency" in fields:
        data["base_currency"] = base_currency
    if "fx_rate_used" in fields:
        data["fx_rate_used"] = fx_rate_used
    if "amount_in_base" in fields:
        data["amount_in_base"] = round(amount_in_base, 2)

    return ExpenseOut(**data)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "opsflow", "base_currency": BASE_CURRENCY}


# --- Auth Routes ---
@app.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    user = User(
        name=payload.name.strip(),
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role="employee",  # Always locked to employee on public sign-up
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@app.post("/auth/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = create_access_token(user.id, user.role)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@app.get("/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@app.patch("/users/{user_id}/role", response_model=UserOut)
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")

    if target.id == manager.id and payload.role != "manager":
        manager_count = db.query(User).filter(User.role == "manager").count()
        if manager_count <= 1:
            raise HTTPException(status_code=400, detail="Cannot demote the last remaining manager.")

    target.role = payload.role
    db.commit()
    db.refresh(target)
    return UserOut.model_validate(target)


# --- Expense Routes ---
@app.post("/expenses", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    currency = (getattr(payload, "currency", None) or "USD").upper()
    amount = round(payload.amount, 2)
    base_currency, fx_rate_used, amount_in_base = convert_to_base(amount, currency)

    expense = Expense(
        user_id=current_user.id,
        title=payload.title.strip(),
        category=payload.category,
        amount=amount,
        currency=currency,
        base_currency=base_currency,
        fx_rate_used=fx_rate_used,
        amount_in_base=amount_in_base,
        expense_date=payload.expense_date.strip(),
        status="pending",
        receipt_note=(payload.receipt_note or "").strip(),
    )
    db.add(expense)
    db.flush()

    log = AuditLog(
        expense_id=expense.id,
        actor_id=current_user.id,
        action="submitted",
        comment=f"Expense submitted ({amount:.2f} {currency} -> {amount_in_base:.2f} {base_currency}).",
    )
    db.add(log)
    db.commit()

    fresh = (
        db.query(Expense)
        .options(joinedload(Expense.owner), joinedload(Expense.audit_logs).joinedload(AuditLog.actor))
        .filter(Expense.id == expense.id)
        .first()
    )
    return serialize_expense(fresh)


@app.get("/expenses/export")
def export_expenses_csv(
    category: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Expense).options(joinedload(Expense.owner))
    if current_user.role != "manager":
        query = query.filter(Expense.user_id == current_user.id)
    if category and category != "All":
        query = query.filter(Expense.category == category)
    if status_filter and status_filter != "All":
        query = query.filter(Expense.status == status_filter)

    rows = query.order_by(Expense.created_at.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID",
        "Employee",
        "Email",
        "Title",
        "Category",
        "Amount",
        "Currency",
        "FX Rate",
        f"Amount ({BASE_CURRENCY})",
        "Date",
        "Status",
        "Receipt Note",
    ])
    for r in rows:
        currency = getattr(r, "currency", "USD") or "USD"
        fx_rate = getattr(r, "fx_rate_used", 1.0)
        amt_base = getattr(r, "amount_in_base", r.amount)
        writer.writerow([
            r.id,
            r.owner.name,
            r.owner.email,
            r.title,
            r.category,
            f"{r.amount:.2f}",
            currency,
            fx_rate,
            f"{amt_base:.2f}",
            r.expense_date,
            r.status,
            r.receipt_note or "",
        ])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=opsflow_expenses.csv"},
    )


@app.get("/expenses", response_model=list[ExpenseOut])
def list_expenses(
    category: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Expense).options(
        joinedload(Expense.owner),
        joinedload(Expense.audit_logs).joinedload(AuditLog.actor),
    )

    if current_user.role != "manager":
        query = query.filter(Expense.user_id == current_user.id)

    if category and category != "All":
        query = query.filter(Expense.category == category)

    if status_filter and status_filter != "All":
        query = query.filter(Expense.status == status_filter)

    rows = query.order_by(Expense.created_at.desc()).all()
    return [serialize_expense(r) for r in rows]


@app.post("/expenses/{expense_id}/decision", response_model=ExpenseOut)
def decide_expense(
    expense_id: int,
    payload: ExpenseDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager),
):
    expense = (
        db.query(Expense)
        .options(joinedload(Expense.owner), joinedload(Expense.audit_logs).joinedload(AuditLog.actor))
        .filter(Expense.id == expense_id)
        .first()
    )
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found.")

    if expense.user_id == manager.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot approve or reject your own expense.",
        )

    if expense.status != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Expense is already {expense.status} and cannot be modified.",
        )

    expense.status = payload.decision
    log = AuditLog(
        expense_id=expense.id,
        actor_id=manager.id,
        action=payload.decision,
        comment=(payload.comment or f"Marked as {payload.decision}.").strip(),
    )
    db.add(log)
    db.commit()

    fresh = (
        db.query(Expense)
        .options(joinedload(Expense.owner), joinedload(Expense.audit_logs).joinedload(AuditLog.actor))
        .filter(Expense.id == expense.id)
        .first()
    )
    return serialize_expense(fresh)


@app.get("/summary", response_model=SummaryOut)
def get_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Expense)
    if current_user.role != "manager":
        query = query.filter(Expense.user_id == current_user.id)

    rows = query.all()
    buckets = {
        "pending": {"count": 0, "total": 0.0},
        "approved": {"count": 0, "total": 0.0},
        "rejected": {"count": 0, "total": 0.0},
    }
    for exp in rows:
        if exp.status in buckets:
            buckets[exp.status]["count"] += 1
            val = getattr(exp, "amount_in_base", None)
            buckets[exp.status]["total"] += exp.amount if val is None else val

    return SummaryOut(
        pending_count=buckets["pending"]["count"],
        pending_total=round(buckets["pending"]["total"], 2),
        approved_count=buckets["approved"]["count"],
        approved_total=round(buckets["approved"]["total"], 2),
        rejected_count=buckets["rejected"]["count"],
        rejected_total=round(buckets["rejected"]["total"], 2),
    )
