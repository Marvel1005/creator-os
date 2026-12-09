from typing import Optional

import bcrypt
from sqlalchemy.orm import Session

from app.errors import APIError
from app.models.user import User
from app.schemas.auth import AuthLogin, Token, UserCreate, UserRead
from app.utils.jwt import create_access_token


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_user(db: Session, data: UserCreate) -> User:
    existing = db.query(User).filter(User.email == data.email).first()
    if existing is not None:
        raise APIError(409, "EMAIL_ALREADY_EXISTS", "A user with this email already exists")
    user = User(email=data.email, hashed_password=hash_password(data.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.query(User).filter(User.email == email).first()
    if user is None or not verify_password(password, user.hashed_password):
        raise APIError(401, "INVALID_CREDENTIALS", "Invalid email or password")
    if not user.is_active:
        raise APIError(403, "USER_INACTIVE", "User account is inactive")
    return user


def get_user_by_id(db: Session, user_id: str) -> Optional[User]:
    return db.query(User).filter(User.id == user_id).first()
