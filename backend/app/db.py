"""Database connection and the Transaction table."""

import os
from datetime import date

from sqlalchemy import Date, Float, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://expenses:expenses@localhost:5432/expenses",
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class Transaction(Base):
    """One imported bank row, already cleaned and categorized."""

    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booked_on: Mapped[date] = mapped_column(Date, index=True)
    description: Mapped[str] = mapped_column(String(255))
    amount: Mapped[float] = mapped_column(Float)
    category: Mapped[str] = mapped_column(String(50), index=True)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def transaction_exists(session, booked_on: date, description: str, amount: float) -> bool:
    """Skip exact duplicates so re-importing the same CSV does not double the data."""
    statement = select(Transaction.id).where(
        Transaction.booked_on == booked_on,
        Transaction.description == description,
        Transaction.amount == amount,
    )
    return session.scalar(statement) is not None
