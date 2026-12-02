from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.auth.security import hash_password, verify_password
from app.models.user import User, UserRole
from app.schemas.auth import UserCreate


def normalize_roles(roles: list[str] | None) -> list[str]:
    cleaned_roles = []
    for role in roles or ["user"]:
        normalized = role.strip().lower()
        if normalized and normalized not in cleaned_roles:
            cleaned_roles.append(normalized)
    return cleaned_roles or ["user"]


def user_roles(user: User) -> list[str]:
    return [role.name for role in user.roles]


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "roles": user_roles(user),
    }


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.query(User).filter(User.username == username).first()


def get_user_by_id(db: Session, user_id: int) -> User | None:
    return db.query(User).filter(User.id == user_id).first()


def user_exists(db: Session, *, username: str, email: str | None = None) -> bool:
    filters = [User.username == username]
    if email:
        filters.append(User.email == email)
    return db.query(User).filter(or_(*filters)).first() is not None


def create_user(db: Session, payload: UserCreate) -> User:
    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        roles=[UserRole(name=role) for role in normalize_roles(payload.roles)],
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, username: str, password: str) -> User | None:
    user = get_user_by_username(db, username)
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user
