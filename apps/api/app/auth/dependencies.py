from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import APIError
from app.models.user import User
from app.services.auth_service import get_user_by_id
from app.utils.jwt import decode_access_token

oauth2_scheme = HTTPBearer(auto_error=True)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    subject = decode_access_token(credentials.credentials)
    user = get_user_by_id(db, subject)
    if user is None:
        raise APIError(status_code=401, error_code="USER_NOT_FOUND", message="User not found")
    if not user.is_active:
        raise APIError(status_code=403, error_code="USER_INACTIVE", message="User account is inactive")
    return user
