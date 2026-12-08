from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
from database import get_db
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
from models import Session, User
from passlib.context import CryptContext
from sqlalchemy.orm import Session as DbSession

load_dotenv()

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "change-me-in-production")
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: int, device_id: str, db: DbSession) -> str:
    issued_at = datetime.utcnow()
    expires_at = issued_at + timedelta(hours=TOKEN_EXPIRE_HOURS)

    payload = {
        "sub": str(user_id),
        "device_id": device_id,
        "iat": issued_at,
        "exp": expires_at,
    }

    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

    db_session = Session(
        user_id=user_id,
        jwt_token=token,
        device_id=device_id,
        issued_at=issued_at,
        expires_at=expires_at,
    )
    db.add(db_session)
    db.commit()

    return token


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: DbSession = Depends(get_db),
) -> User:
    token = credentials.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials or session expired",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception

    db_session = db.query(Session).filter(Session.jwt_token == token).first()
    if not db_session or db_session.expires_at < datetime.utcnow():
        raise credentials_exception

    user = db.query(User).filter(User.user_id == int(user_id)).first()
    if user is None:
        raise credentials_exception

    return user

import bcrypt


def hash_password(password: str) -> str:
    password_bytes = password.encode("utf-8")[:72]
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    password_bytes = plain_password.encode("utf-8")[:72]
    return bcrypt.checkpw(password_bytes, hashed_password.encode("utf-8"))