from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user_response
from app.auth.security import create_access_token
from app.auth.service import (
    authenticate_user,
    create_user,
    serialize_user,
    user_exists,
    user_roles,
)
from app.db.auth import get_db_auth
from app.schemas.auth import LoginRequest, TokenResponse, UserCreate, UserRead


router = APIRouter(prefix="/auth")


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserCreate, db: Session = Depends(get_db_auth)):
    if user_exists(db, username=payload.username, email=payload.email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists",
        )

    user = create_user(db, payload)
    return serialize_user(user)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db_auth)):
    user = authenticate_user(db, payload.username, payload.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    roles = user_roles(user)
    access_token, expires_in = create_access_token(
        subject=user.username,
        user_id=user.id,
        roles=roles,
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "roles": roles,
    }


@router.get("/me", response_model=UserRead)
def read_current_user(current_user: dict = Depends(get_current_user_response)):
    return current_user
