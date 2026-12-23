"""Database connection and the Transaction table."""

import os
from datetime import date

from sqlalchemy import (
    Date,
    Float,
    Integer,
    String,
    create_engine,
    inspect,
    select,
    text,
    update,
)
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
    # Auth0 user id ("sub") of the owner. Empty only on rows imported before
    # every user got their own data; nobody sees those (see LEGACY_OWNER_ID).
    user_id: Mapped[str | None] = mapped_column(String(255), index=True)
    booked_on: Mapped[date] = mapped_column(Date, index=True)
    description: Mapped[str] = mapped_column(String(255))
    amount: Mapped[float] = mapped_column(Float)
    category: Mapped[str] = mapped_column(String(50), index=True)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    upgrade_db(engine, os.getenv("LEGACY_OWNER_ID", "").strip())


def upgrade_db(bind, legacy_owner: str = "") -> None:
    """Bring a table created by an older version up to date without losing rows.

    create_all only creates missing tables; it never changes an existing one.
    Safe to run on every start.
    """
    columns = {column["name"] for column in inspect(bind).get_columns("transactions")}
    with bind.begin() as connection:
        if "user_id" not in columns:
            connection.execute(text("ALTER TABLE transactions ADD COLUMN user_id VARCHAR(255)"))
            connection.execute(
                text("CREATE INDEX ix_transactions_user_id ON transactions (user_id)")
            )
        if legacy_owner:
            connection.execute(
                update(Transaction)
                .where(Transaction.user_id.is_(None))
                .values(user_id=legacy_owner)
            )


def get_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def transaction_exists(
    session, user_id: str, booked_on: date, description: str, amount: float
) -> bool:
    """Skip exact duplicates so re-importing the same CSV does not double the data."""
    statement = select(Transaction.id).where(
        Transaction.user_id == user_id,
        Transaction.booked_on == booked_on,
        Transaction.description == description,
        Transaction.amount == amount,
    )
    return session.scalar(statement) is not None
