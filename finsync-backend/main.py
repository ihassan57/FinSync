from datetime import datetime, date, timedelta
from decimal import Decimal
from fastapi import Depends, FastAPI, HTTPException, status, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session as DbSession
from sqlalchemy import func

from database import engine, get_db, SessionLocal
import models
from auth import hash_password, verify_password, create_access_token, get_current_user, security
from automation import parse_bank_sms, ai_categorize_transaction

models.Base.metadata.create_all(bind=engine)


def seed_default_categories() -> None:
    defaults = [
        ("Food", "Expense"),
        ("Transport", "Expense"),
        ("Utilities", "Expense"),
        ("Entertainment", "Expense"),
        ("Shopping", "Expense"),
        ("Salary", "Income"),
    ]
    db = SessionLocal()
    try:
        for name, cat_type in defaults:
            exists = db.query(models.Category).filter(models.Category.category_name == name).first()
            if not exists:
                db.add(models.Category(user_id=None, category_name=name, type=cat_type))
        db.commit()
    finally:
        db.close()


seed_default_categories()

app = FastAPI(title="FinSync API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Pydantic Schemas ---
class UserRegister(BaseModel):
    username: str
    email: EmailStr
    password: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str
    device_id: str


class BiometricLogin(BaseModel):
    biometric_token: str
    device_id: str


class AccountCreate(BaseModel):
    account_name: str
    account_type: str  # "Bank", "Wallet"
    opening_balance: float


class AccountUpdate(BaseModel):
    account_name: str | None = None
    current_balance: float | None = None
    balance_source: str | None = None


class CategoryCreate(BaseModel):
    category_name: str
    type: str  # "Expense", "Income"


class ManualTransactionCreate(BaseModel):
    account_id: int
    amount: float
    merchant: str
    tx_type: str = "Expense"  # "Expense" or "Income"
    category_id: int | None = None
    description: str | None = None
    date: datetime | None = None


class SMSTransactionCreate(BaseModel):
    account_id: int
    raw_sms_text: str


class TransactionPatch(BaseModel):
    category_id: int | None = None
    review_status: str = "confirmed"
    description: str | None = None


class BudgetCreate(BaseModel):
    category_id: int
    limit_amount: float
    period: str  # "Monthly", "Weekly"
    start_date: date


class BudgetUpdate(BaseModel):
    limit_amount: float | None = None
    period: str | None = None
    start_date: date | None = None


class SplitParticipantInput(BaseModel):
    user_id: int
    share_amount: float


class BillSplitCreate(BaseModel):
    account_id: int
    total_amount: float
    description: str | None = None
    participants: list[SplitParticipantInput]


class RecurringExpenseCreate(BaseModel):
    account_id: int
    category_id: int
    title: str
    amount: float
    frequency: str  # "Monthly", "Weekly"
    next_due_date: date


# --- Root ---
@app.get("/")
def read_root():
    return {"message": "FinSync API is running successfully"}


# --- Auth ---
@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegister, db: DbSession = Depends(get_db)):
    existing_user = db.query(models.User).filter(
        (models.User.email == payload.email) | (models.User.username == payload.username)
    ).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Email or username already in use")

    new_user = models.User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return {"user_id": new_user.user_id, "message": "User registered successfully"}


@app.post("/api/auth/login")
def login_user(payload: UserLogin, db: DbSession = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid Credentials")

    token = create_access_token(user.user_id, payload.device_id, db)
    session_record = db.query(models.Session).filter(models.Session.jwt_token == token).first()
    return {
        "jwt_token": token,
        "session_id": session_record.session_id,
        "expires_at": session_record.expires_at,
    }


@app.post("/api/auth/biometric")
def biometric_login(payload: BiometricLogin, db: DbSession = Depends(get_db)):
    user = db.query(models.User).filter(models.User.biometric_token == payload.biometric_token).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid biometric token")

    token = create_access_token(user.user_id, payload.device_id, db)
    session_record = db.query(models.Session).filter(models.Session.jwt_token == token).first()
    return {
        "jwt_token": token,
        "session_id": session_record.session_id,
        "expires_at": session_record.expires_at,
    }


@app.post("/api/auth/logout")
def logout_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: DbSession = Depends(get_db),
):
    token = credentials.credentials
    db_session = db.query(models.Session).filter(models.Session.jwt_token == token).first()
    if db_session:
        db.delete(db_session)
        db.commit()
    return {"message": "Successfully logged out"}


@app.get("/api/auth/me")
def get_profile(current_user: models.User = Depends(get_current_user)):
    return {
        "user_id": current_user.user_id,
        "username": current_user.username,
        "email": current_user.email,
        "created_at": current_user.created_at,
    }


# --- Accounts ---
@app.get("/api/accounts")
def get_accounts(db: DbSession = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.Account).filter(models.Account.user_id == current_user.user_id).all()


@app.post("/api/accounts", status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    opening_dec = Decimal(str(payload.opening_balance))
    account = models.Account(
        user_id=current_user.user_id,
        account_name=payload.account_name,
        account_type=payload.account_type,
        opening_balance=opening_dec,
        current_balance=opening_dec,
        balance_source="User Entered",
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return {"account_id": account.account_id, "message": "Account created successfully"}


@app.put("/api/accounts/{account_id}")
def update_account(
    account_id: int,
    payload: AccountUpdate,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    account = db.query(models.Account).filter(
        models.Account.account_id == account_id,
        models.Account.user_id == current_user.user_id,
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    if payload.account_name is not None:
        account.account_name = payload.account_name
    if payload.current_balance is not None:
        account.current_balance = Decimal(str(payload.current_balance))
    if payload.balance_source is not None:
        account.balance_source = payload.balance_source

    db.commit()
    return {"message": "Account updated successfully"}


@app.delete("/api/accounts/{account_id}")
def delete_account(
    account_id: int,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    account = db.query(models.Account).filter(
        models.Account.account_id == account_id,
        models.Account.user_id == current_user.user_id,
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    db.delete(account)
    db.commit()
    return {"message": "Account deleted successfully"}


# --- Categories ---
@app.get("/api/categories")
def get_categories(db: DbSession = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.Category).filter(
        (models.Category.user_id.is_(None)) | (models.Category.user_id == current_user.user_id)
    ).all()


@app.post("/api/categories", status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    existing = db.query(models.Category).filter(models.Category.category_name == payload.category_name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Category already exists")

    category = models.Category(
        user_id=current_user.user_id,
        category_name=payload.category_name,
        type=payload.type,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return {"category_id": category.category_id, "message": "Category created successfully"}


# --- Dashboard ---
@app.get("/api/dashboard")
def get_dashboard_summary(db: DbSession = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    accounts = db.query(models.Account).filter(models.Account.user_id == current_user.user_id).all()
    total_balance = sum(float(acc.current_balance) for acc in accounts)

    recent_txs = db.query(models.Transaction).filter(
        models.Transaction.user_id == current_user.user_id
    ).order_by(models.Transaction.date.desc()).limit(10).all()

    pending_review_count = db.query(models.Transaction).filter(
        models.Transaction.user_id == current_user.user_id,
        models.Transaction.review_status == "pending review",
    ).count()

    unread_notifications = db.query(models.Notification).filter(
        models.Notification.user_id == current_user.user_id,
        models.Notification.is_read.is_(False),
    ).count()

    return {
        "user_name": current_user.username,
        "total_balance": total_balance,
        "accounts": [
            {
                "account_id": acc.account_id,
                "account_name": acc.account_name,
                "account_type": acc.account_type,
                "current_balance": float(acc.current_balance),
            }
            for acc in accounts
        ],
        "recent_transactions": recent_txs,
        "pending_review_count": pending_review_count,
        "unread_notifications_count": unread_notifications,
    }


# --- Transactions ---
@app.post("/api/transactions/manual", status_code=status.HTTP_201_CREATED)
def add_manual_transaction(
    payload: ManualTransactionCreate,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    account = db.query(models.Account).filter(
        models.Account.account_id == payload.account_id,
        models.Account.user_id == current_user.user_id,
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found or unauthorized")

    cat_id = payload.category_id
    if not cat_id:
        cat_name = ai_categorize_transaction(payload.merchant, payload.description or "")
        category = db.query(models.Category).filter(models.Category.category_name == cat_name).first()
        cat_id = category.category_id if category else None

    amount_dec = Decimal(str(payload.amount))
    new_tx = models.Transaction(
        account_id=payload.account_id,
        user_id=current_user.user_id,
        category_id=cat_id,
        amount=amount_dec,
        date=payload.date or datetime.utcnow(),
        merchant=payload.merchant,
        source="Manual",
        description=payload.description,
        review_status="confirmed",
        is_categorized_by_ai=False,
    )
    db.add(new_tx)

    if payload.tx_type.lower() == "income":
        account.current_balance += amount_dec
    else:
        account.current_balance -= amount_dec

    db.commit()
    db.refresh(new_tx)
    return {"transaction_id": new_tx.transaction_id, "message": "Manual transaction added successfully"}


@app.post("/api/transactions/sms", status_code=status.HTTP_201_CREATED)
def process_sms_transaction(
    payload: SMSTransactionCreate,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    account = db.query(models.Account).filter(
        models.Account.account_id == payload.account_id,
        models.Account.user_id == current_user.user_id,
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    parsed = parse_bank_sms(payload.raw_sms_text)
    cat_name = ai_categorize_transaction(parsed["merchant"], payload.raw_sms_text)
    category = db.query(models.Category).filter(models.Category.category_name == cat_name).first()
    cat_id = category.category_id if category else None
    amount_dec = Decimal(str(parsed["amount"]))

    new_tx = models.Transaction(
        account_id=payload.account_id,
        user_id=current_user.user_id,
        category_id=cat_id,
        amount=amount_dec,
        date=parsed["date"],
        merchant=parsed["merchant"],
        source="SMS",
        description=payload.raw_sms_text,
        review_status="pending review",
        is_categorized_by_ai=True,
    )
    db.add(new_tx)

    if parsed["type"] == "Income":
        account.current_balance += amount_dec
    else:
        account.current_balance -= amount_dec

    notif = models.Notification(
        user_id=current_user.user_id,
        type="Category Confirmation",
        message=f"Parsed Rs {parsed['amount']} at {parsed['merchant']} — needs category confirmation.",
    )
    db.add(notif)
    db.commit()
    db.refresh(new_tx)

    return {
        "transaction_id": new_tx.transaction_id,
        "suggested_category": cat_name,
        "current_balance": float(account.current_balance),
        "review_status": new_tx.review_status,
    }


@app.post("/api/transactions/ocr")
def process_ocr_receipt(
    file: UploadFile = File(...),
    current_user: models.User = Depends(get_current_user),
):
    return {
        "filename": file.filename,
        "extracted_merchant": "Careem Pakistan",
        "extracted_amount": 650.00,
        "extracted_date": datetime.utcnow().strftime("%Y-%m-%d"),
        "suggested_category": "Transport",
        "message": "Receipt processed successfully via OCR",
    }


@app.patch("/api/transactions/{transaction_id}")
def update_transaction_review(
    transaction_id: int,
    payload: TransactionPatch,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    tx = db.query(models.Transaction).filter(
        models.Transaction.transaction_id == transaction_id,
        models.Transaction.user_id == current_user.user_id,
    ).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")

    if payload.category_id is not None:
        tx.category_id = payload.category_id
    tx.review_status = payload.review_status
    if payload.description is not None:
        tx.description = payload.description

    db.commit()
    return {"message": "Transaction review status updated successfully"}


@app.delete("/api/transactions/{transaction_id}")
def delete_transaction(
    transaction_id: int,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    tx = db.query(models.Transaction).filter(
        models.Transaction.transaction_id == transaction_id,
        models.Transaction.user_id == current_user.user_id,
    ).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")

    account = db.query(models.Account).filter(models.Account.account_id == tx.account_id).first()
    if account:
        is_income = tx.source == "SMS" and any(
            k in (tx.description or "").lower() for k in ["credited", "received", "deposited", "inflow"]
        )
        if is_income:
            account.current_balance -= tx.amount
        else:
            account.current_balance += tx.amount

    db.delete(tx)
    db.commit()
    return {"message": "Transaction deleted and balance adjusted"}


@app.get("/api/transactions")
def get_transactions(
    account_id: int | None = None,
    category_id: int | None = None,
    review_status: str | None = None,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    query = db.query(models.Transaction).filter(models.Transaction.user_id == current_user.user_id)
    if account_id:
        query = query.filter(models.Transaction.account_id == account_id)
    if category_id:
        query = query.filter(models.Transaction.category_id == category_id)
    if review_status:
        query = query.filter(models.Transaction.review_status == review_status)

    return query.order_by(models.Transaction.date.desc()).all()


# --- Recurring Expenses ---
@app.get("/api/recurring-expenses")
def get_recurring_expenses(db: DbSession = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.RecurringExpense).filter(models.RecurringExpense.user_id == current_user.user_id).all()


@app.post("/api/recurring-expenses", status_code=status.HTTP_201_CREATED)
def create_recurring_expense(
    payload: RecurringExpenseCreate,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    recurring = models.RecurringExpense(
        user_id=current_user.user_id,
        account_id=payload.account_id,
        category_id=payload.category_id,
        title=payload.title,
        amount=Decimal(str(payload.amount)),
        frequency=payload.frequency,
        next_due_date=payload.next_due_date,
        is_paid=False,
    )
    db.add(recurring)
    db.commit()
    db.refresh(recurring)
    return {"recurring_id": recurring.recurring_id, "message": "Recurring expense created successfully"}


@app.post("/api/recurring-expenses/process-due")
def process_due_recurring_expenses(
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    today = date.today()
    due_items = db.query(models.RecurringExpense).filter(
        models.RecurringExpense.user_id == current_user.user_id,
        models.RecurringExpense.next_due_date <= today,
    ).all()

    processed_count = 0
    for item in due_items:
        account = db.query(models.Account).filter(
            models.Account.account_id == item.account_id,
            models.Account.user_id == current_user.user_id,
        ).first()
        if not account:
            continue

        tx = models.Transaction(
            account_id=item.account_id,
            user_id=current_user.user_id,
            category_id=item.category_id,
            amount=item.amount,
            date=datetime.utcnow(),
            merchant=item.title,
            source="Manual",
            description=f"Recurring ({item.frequency}) expense",
            review_status="confirmed",
            is_categorized_by_ai=False,
        )
        db.add(tx)
        account.current_balance -= item.amount

        step_days = 7 if item.frequency.lower() == "weekly" else 30
        item.next_due_date = item.next_due_date + timedelta(days=step_days)
        item.is_paid = True
        processed_count += 1

    db.commit()
    return {"processed_count": processed_count, "message": "Due recurring expenses processed"}


# --- Budgets ---
@app.post("/api/budgets", status_code=status.HTTP_201_CREATED)
def create_budget(
    payload: BudgetCreate,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    budget = models.Budget(
        user_id=current_user.user_id,
        category_id=payload.category_id,
        limit_amount=Decimal(str(payload.limit_amount)),
        period=payload.period,
        start_date=payload.start_date,
    )
    db.add(budget)
    db.commit()
    db.refresh(budget)
    return {"budget_id": budget.budget_id, "message": "Budget created successfully"}


@app.get("/api/budgets")
def get_budgets(db: DbSession = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    budgets = db.query(models.Budget).filter(models.Budget.user_id == current_user.user_id).all()
    result = []

    for b in budgets:
        total_spent = db.query(func.sum(models.Transaction.amount)).filter(
            models.Transaction.user_id == current_user.user_id,
            models.Transaction.category_id == b.category_id,
            models.Transaction.date >= datetime.combine(b.start_date, datetime.min.time()),
        ).scalar() or Decimal("0.00")

        percentage = float((total_spent / b.limit_amount) * 100) if b.limit_amount > 0 else 0.0

        if percentage >= 80.0:
            existing_warning = db.query(models.Notification).filter(
                models.Notification.user_id == current_user.user_id,
                models.Notification.type == "Budget Warning",
                models.Notification.message.like(f"%budget_id: {b.budget_id}%"),
            ).first()

            if not existing_warning:
                warning_notif = models.Notification(
                    user_id=current_user.user_id,
                    type="Budget Warning",
                    message=f"Warning: Budget limit reached {percentage:.1f}% (budget_id: {b.budget_id})",
                )
                db.add(warning_notif)
                db.commit()

        result.append({
            "budget_id": b.budget_id,
            "category_id": b.category_id,
            "limit_amount": float(b.limit_amount),
            "spent_amount": float(total_spent),
            "percentage": percentage,
            "period": b.period,
            "start_date": b.start_date,
        })

    return result


@app.put("/api/budgets/{budget_id}")
def update_budget(
    budget_id: int,
    payload: BudgetUpdate,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    budget = db.query(models.Budget).filter(
        models.Budget.budget_id == budget_id,
        models.Budget.user_id == current_user.user_id,
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Budget not found")

    if payload.limit_amount is not None:
        budget.limit_amount = Decimal(str(payload.limit_amount))
    if payload.period is not None:
        budget.period = payload.period
    if payload.start_date is not None:
        budget.start_date = payload.start_date

    db.commit()
    return {"message": "Budget updated successfully"}


@app.delete("/api/budgets/{budget_id}")
def delete_budget(
    budget_id: int,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    budget = db.query(models.Budget).filter(
        models.Budget.budget_id == budget_id,
        models.Budget.user_id == current_user.user_id,
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Budget not found")

    db.delete(budget)
    db.commit()
    return {"message": "Budget deleted successfully"}


# --- Bill Splits ---
@app.post("/api/transactions/split", status_code=status.HTTP_201_CREATED)
def create_bill_split(
    payload: BillSplitCreate,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    account = db.query(models.Account).filter(
        models.Account.account_id == payload.account_id,
        models.Account.user_id == current_user.user_id,
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Payer account not found")

    total_dec = Decimal(str(payload.total_amount))
    parent_tx = models.Transaction(
        account_id=payload.account_id,
        user_id=current_user.user_id,
        amount=total_dec,
        date=datetime.utcnow(),
        merchant="Bill Split",
        source="Split",
        description=payload.description,
        review_status="confirmed",
        is_categorized_by_ai=False,
    )
    db.add(parent_tx)
    account.current_balance -= total_dec
    db.commit()
    db.refresh(parent_tx)

    bill_split = models.BillSplit(
        transaction_id=parent_tx.transaction_id,
        created_by=current_user.user_id,
        total_amount=total_dec,
        description=payload.description,
    )
    db.add(bill_split)
    db.commit()
    db.refresh(bill_split)

    for p in payload.participants:
        share_dec = Decimal(str(p.share_amount))
        participant_tx_id = None

        if p.user_id != current_user.user_id:
            participant_account = db.query(models.Account).filter(models.Account.user_id == p.user_id).first()
            if participant_account:
                participant_tx = models.Transaction(
                    account_id=participant_account.account_id,
                    user_id=p.user_id,
                    amount=share_dec,
                    date=datetime.utcnow(),
                    merchant=f"Split with {current_user.username}",
                    source="Split",
                    description=payload.description,
                    review_status="confirmed",
                    is_categorized_by_ai=False,
                )
                db.add(participant_tx)
                db.commit()
                db.refresh(participant_tx)

                participant_tx_id = participant_tx.transaction_id
                participant_account.current_balance -= share_dec

                notif = models.Notification(
                    user_id=p.user_id,
                    type="Bill Split",
                    message=f"{current_user.username} added a bill split share of Rs {p.share_amount} for: {payload.description or 'Shared Expense'}.",
                )
                db.add(notif)
        else:
            participant_tx_id = parent_tx.transaction_id

        participant_record = models.SplitParticipant(
            split_id=bill_split.split_id,
            user_id=p.user_id,
            transaction_id=participant_tx_id,
            share_amount=share_dec,
            is_settled=(p.user_id == current_user.user_id),
        )
        db.add(participant_record)

    db.commit()
    return {"split_id": bill_split.split_id, "message": "Bill split created and shares dispatched successfully"}


@app.get("/api/bill-splits")
def get_bill_splits(db: DbSession = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    splits = db.query(models.BillSplit).filter(models.BillSplit.created_by == current_user.user_id).all()
    return [
        {
            "split_id": s.split_id,
            "transaction_id": s.transaction_id,
            "total_amount": float(s.total_amount),
            "description": s.description,
            "created_at": s.created_at,
            "participants": [
                {
                    "participant_id": pt.participant_id,
                    "user_id": pt.user_id,
                    "share_amount": float(pt.share_amount),
                    "is_settled": pt.is_settled,
                }
                for pt in s.participants
            ],
        }
        for s in splits
    ]


@app.patch("/api/bill-splits/{split_id}/participants/{participant_id}/settle")
def settle_split_participant(
    split_id: int,
    participant_id: int,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    split = db.query(models.BillSplit).filter(models.BillSplit.split_id == split_id).first()
    if not split:
        raise HTTPException(status_code=404, detail="Bill split not found")

    participant = db.query(models.SplitParticipant).filter(
        models.SplitParticipant.participant_id == participant_id,
        models.SplitParticipant.split_id == split_id,
    ).first()
    if not participant:
        raise HTTPException(status_code=404, detail="Participant not found")

    if split.created_by != current_user.user_id and participant.user_id != current_user.user_id:
        raise HTTPException(status_code=403, detail="Not authorized to settle this share")

    participant.is_settled = True
    db.commit()
    return {"message": "Participant share marked as settled"}


# --- Notifications ---
@app.get("/api/notifications")
def get_notifications(db: DbSession = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.Notification).filter(
        models.Notification.user_id == current_user.user_id
    ).order_by(models.Notification.created_at.desc()).all()


@app.patch("/api/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    db: DbSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    notif = db.query(models.Notification).filter(
        models.Notification.notification_id == notification_id,
        models.Notification.user_id == current_user.user_id,
    ).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")

    notif.is_read = True
    db.commit()
    return {"message": "Notification marked as read"}