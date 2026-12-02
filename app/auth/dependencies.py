from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.auth.security import JWT_ALGORITHM, JWT_SECRET_KEY
from app.auth.service import get_user_by_id, serialize_user
from app.db.auth import get_db_auth
from app.models.user import User


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db_auth),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("user_id")
        if user_id is None:
            raise credentials_exception
    except JWTError as exc:
        raise credentials_exception from exc

    user = get_user_by_id(db, int(user_id))
    if user is None or not user.is_active:
        raise credentials_exception
    return user


def get_current_user_response(current_user: User = Depends(get_current_user)) -> dict:
    return serialize_user(current_user)


def require_roles(*required_roles: str):
    normalized_required_roles = {role.strip().lower() for role in required_roles}

    def dependency(current_user: User = Depends(get_current_user)) -> User:
        current_roles = {role.name for role in current_user.roles}
        if not normalized_required_roles.intersection(current_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return dependency
