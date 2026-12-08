from datetime import datetime
from database import Base
from sqlalchemy import Boolean, Column, DateTime, Date, DECIMAL, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(String(255), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    biometric_token = Column(String(255), unique=True, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    accounts = relationship("Account", back_populates="user", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    budgets = relationship("Budget", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")

class Account(Base):
    __tablename__ = "accounts"

    account_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    account_name = Column(String(255), nullable=False)
    account_type = Column(String(50), nullable=False)  # "Bank", "Wallet"
    opening_balance = Column(DECIMAL(10, 2), nullable=False)
    current_balance = Column(DECIMAL(10, 2), nullable=False)
    balance_source = Column(String(50), nullable=False)

    user = relationship("User", back_populates="accounts")
    transactions = relationship("Transaction", back_populates="account", cascade="all, delete-orphan")

class Category(Base):
    __tablename__ = "categories"

    category_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=True)  # Null for system defaults
    category_name = Column(String(255), unique=True, nullable=False)
    type = Column(String(50), nullable=False)  # "Expense", "Income"

    transactions = relationship("Transaction", back_populates="category")
    budgets = relationship("Budget", back_populates="category", cascade="all, delete-orphan")

class Transaction(Base):
    __tablename__ = "transactions"

    transaction_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    account_id = Column(Integer, ForeignKey("accounts.account_id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.category_id"), nullable=True)
    amount = Column(DECIMAL(10, 2), nullable=False)
    date = Column(DateTime, nullable=False)
    merchant = Column(String(255), nullable=True)
    source = Column(String(50), nullable=False)  # "SMS", "Manual", "OCR", "Split"
    description = Column(Text, nullable=True)
    review_status = Column(String(50), nullable=False, default="pending review")  # "pending review", "confirmed"
    is_categorized_by_ai = Column(Boolean, nullable=False, default=True)

    user = relationship("User", back_populates="transactions")
    account = relationship("Account", back_populates="transactions")
    category = relationship("Category", back_populates="transactions")
    bill_splits = relationship("BillSplit", back_populates="transaction", cascade="all, delete-orphan")

class Session(Base):
    __tablename__ = "sessions"

    session_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    jwt_token = Column(String(500), nullable=False)
    device_id = Column(String(255), nullable=False)
    issued_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False)

    user = relationship("User", back_populates="sessions")

class Budget(Base):
    __tablename__ = "budgets"

    budget_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.category_id"), nullable=False)
    limit_amount = Column(DECIMAL(10, 2), nullable=False)
    period = Column(String(50), nullable=False)  # "Monthly", "Weekly"
    start_date = Column(Date, nullable=False)

    user = relationship("User", back_populates="budgets")
    category = relationship("Category", back_populates="budgets")

class BillSplit(Base):
    __tablename__ = "bill_splits"

    split_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    transaction_id = Column(Integer, ForeignKey("transactions.transaction_id"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    total_amount = Column(DECIMAL(10, 2), nullable=False)
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    transaction = relationship("Transaction", back_populates="bill_splits")
    participants = relationship("SplitParticipant", back_populates="bill_split", cascade="all, delete-orphan")

class SplitParticipant(Base):
    __tablename__ = "split_participants"

    participant_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    split_id = Column(Integer, ForeignKey("bill_splits.split_id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    transaction_id = Column(Integer, ForeignKey("transactions.transaction_id"), nullable=True)
    share_amount = Column(DECIMAL(10, 2), nullable=False)
    is_settled = Column(Boolean, nullable=False, default=False)

    bill_split = relationship("BillSplit", back_populates="participants")

class Notification(Base):
    __tablename__ = "notifications"

    notification_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    type = Column(String(50), nullable=False)  # "Category Confirmation", "Budget Warning", "Bill Split"
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="notifications")

class RecurringExpense(Base):
    __tablename__ = "recurring_expenses"

    recurring_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    account_id = Column(Integer, ForeignKey("accounts.account_id"), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.category_id"), nullable=False)
    title = Column(String(255), nullable=False)
    amount = Column(DECIMAL(10, 2), nullable=False)
    frequency = Column(String(50), nullable=False)  # "Monthly", "Weekly"
    next_due_date = Column(Date, nullable=False)
    is_paid = Column(Boolean, nullable=False, default=False)

    user = relationship("User")
    account = relationship("Account")
    category = relationship("Category")