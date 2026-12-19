from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="employee")  # "employee" or "manager"
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    expenses = relationship("Expense", back_populates="owner")
    audit_actions = relationship("AuditLog", back_populates="actor")


class Expense(Base):
    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(200), nullable=False)
    category = Column(String(60), nullable=False)  # Travel, Software, Meals, Supplies, Other
    amount = Column(Float, nullable=False)
    currency = Column(String(10), nullable=False, default="USD")
    base_currency = Column(String(10), nullable=False, default="USD")
    fx_rate_used = Column(Float, nullable=False, default=1.0)
    amount_in_base = Column(Float, nullable=False, default=0.0)
    expense_date = Column(String(20), nullable=False)  # YYYY-MM-DD
    status = Column(String(20), nullable=False, default="pending")  # pending, approved, rejected
    receipt_note = Column(Text, nullable=True, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    owner = relationship("User", back_populates="expenses")
    audit_logs = relationship("AuditLog", back_populates="expense", cascade="all, delete-orphan")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    expense_id = Column(Integer, ForeignKey("expenses.id"), nullable=False)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(40), nullable=False)  # submitted, approved, rejected
    comment = Column(Text, nullable=True, default="")
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    expense = relationship("Expense", back_populates="audit_logs")
    actor = relationship("User", back_populates="audit_actions")
