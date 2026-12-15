from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.auth import AuthLogin, Token, UserCreate, UserRead
from app.security.rate_limit import enforce_rate_limit
from app.services.auth_service import authenticate, create_user
from app.utils.jwt import create_access_token

router = APIRouter(prefix="/auth")


@router.post(
    "/register",
    response_model=Token,
    status_code=201,
    dependencies=[Depends(enforce_rate_limit)],
)
def register(payload: UserCreate, db: Session = Depends(get_db)) -> Token:
    user = create_user(db, payload)
    return Token(access_token=create_access_token(str(user.id)))


@router.post(
    "/login",
    response_model=Token,
    dependencies=[Depends(enforce_rate_limit)],
)
def login(payload: AuthLogin, db: Session = Depends(get_db)) -> Token:
    user = authenticate(db, payload.email, payload.password)
    return Token(access_token=create_access_token(str(user.id)))


@router.get("/me", response_model= UserRead)
def me(user: User = Depends(get_current_user)) -> User:
    return user
