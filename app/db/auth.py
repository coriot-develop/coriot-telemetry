import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


load_dotenv()

DATABASE_URL_AUTH = os.getenv("DATABASE_URL_AUTH")

if not DATABASE_URL_AUTH:
    raise ValueError("Missing environment variable: DATABASE_URL_AUTH")


engineAuth = create_engine(DATABASE_URL_AUTH)
SessionLocalAuth = sessionmaker(autocommit=False, autoflush=False, bind=engineAuth)
BaseAuth = declarative_base()


def get_db_auth():
    db = SessionLocalAuth()
    try:
        yield db
    finally:
        db.close()


def init_auth_db() -> None:
    from app.models.user import User, UserRole  # noqa: F401
    from app.models.dashboard import DashboardSetting  # noqa: F401

    BaseAuth.metadata.create_all(bind=engineAuth)
