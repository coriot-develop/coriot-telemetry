from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from dotenv import load_dotenv
import os


load_dotenv()
DATABASE_URL_CHIRPSTACK = os.getenv("DATABASE_URL_CHIRPSTACK")

if not DATABASE_URL_CHIRPSTACK:
    raise ValueError("Missing environment variable: DATABASE_URL_CHIRPSTACK")

engineChirpstack = create_engine(DATABASE_URL_CHIRPSTACK)
SessionLocalChirpstack = sessionmaker(autocommit=False, autoflush=False, bind=engineChirpstack)
BaseChirpstack = declarative_base()

def get_db_chirpstack():
    db = SessionLocalChirpstack()
    try:
        yield db
    finally:
        db.close()