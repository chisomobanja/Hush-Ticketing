import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is not set in the environment variables.")

# Create the SQLAlchemy engine with connection health checks
engine = create_engine(DATABASE_URL, pool_pre_ping=True)

# Session factory used by repositories/services
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for ORM models
Base = declarative_base()


def get_db():
    """Yields a database session and ensures it closes after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_connection() -> bool:
    """Quick helper to verify PostgreSQL connectivity."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return True
