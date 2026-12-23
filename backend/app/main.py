"""FastAPI application: health check, CSV import, transaction list, category summary."""

import os
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.auth import require_user
from app.csv_import import CsvImportError, load_transactions
from app.db import Transaction, get_session, init_db, transaction_exists
from app.limits import LimitBodySize

app = FastAPI(title="Expense Analytics API")

# The React app runs on another origin (localhost:5173), so the browser needs CORS.
# When hosted, set CORS_ORIGINS to the address of the site (comma-separated).
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

# Added before CORS so that CORS wraps it and the browser can read the 413 error.
app.add_middleware(LimitBodySize)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in CORS_ORIGINS.split(",") if origin.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


# Every route that touches data takes the logged-in user's id and works only on
# that user's rows. /health stays public.
UserId = Annotated[str, Depends(require_user)]


class TransactionOut(BaseModel):
    id: int
    booked_on: date
    description: str
    amount: float
    category: str

    model_config = {"from_attributes": True}


class ImportResult(BaseModel):
    imported: int
    skipped_duplicates: int
    rejected: int


class CategorySummary(BaseModel):
    category: str
    total: float
    count: int


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/imports", response_model=ImportResult)
async def import_csv(
    user_id: UserId,
    file: Annotated[UploadFile, File()],
    session: Annotated[Session, Depends(get_session)],
) -> ImportResult:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv file")

    file_bytes = await file.read()
    try:
        frame, rejected = load_transactions(file_bytes)
    except CsvImportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    imported = 0
    skipped_duplicates = 0

    # to_dict gives ordinary Python dicts, one per DataFrame row.
    # Attribute access like row.date is valid at runtime with itertuples,
    # but the type checker sees those rows as plain tuples.
    for row in frame.to_dict(orient="records"):
        booked_on = row["date"]
        description = str(row["description"])
        amount = float(row["amount"])
        category = str(row["category"])

        if transaction_exists(session, user_id, booked_on, description, amount):
            skipped_duplicates += 1
            continue

        session.add(
            Transaction(
                user_id=user_id,
                booked_on=booked_on,
                description=description,
                amount=amount,
                category=category,
            )
        )
        imported += 1

    session.commit()
    return ImportResult(
        imported=imported,
        skipped_duplicates=skipped_duplicates,
        rejected=rejected,
    )


@app.get("/transactions", response_model=list[TransactionOut])
def list_transactions(
    user_id: UserId,
    session: Annotated[Session, Depends(get_session)],
    category: str | None = None,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
) -> list[Transaction]:
    statement = _filtered_transactions(user_id, category, date_from, date_to).order_by(
        Transaction.booked_on.desc(),
        Transaction.id.desc(),
    )
    return list(session.scalars(statement))


@app.get("/summary/by-category", response_model=list[CategorySummary])
def summary_by_category(
    user_id: UserId,
    session: Annotated[Session, Depends(get_session)],
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
) -> list[CategorySummary]:
    statement = (
        select(
            Transaction.category,
            func.sum(Transaction.amount).label("total"),
            func.count(Transaction.id).label("count"),
        )
        .where(Transaction.user_id == user_id)
        .group_by(Transaction.category)
        .order_by(func.sum(Transaction.amount))
    )
    statement = _apply_date_filters(statement, date_from, date_to)

    rows = session.execute(statement).all()
    return [
        CategorySummary(category=row.category, total=float(row.total), count=int(row.count))
        for row in rows
    ]


def _filtered_transactions(
    user_id: str,
    category: str | None,
    date_from: date | None,
    date_to: date | None,
) -> Select[tuple[Transaction]]:
    statement = select(Transaction).where(Transaction.user_id == user_id)
    if category:
        statement = statement.where(Transaction.category == category)
    return _apply_date_filters(statement, date_from, date_to)


def _apply_date_filters(statement, date_from: date | None, date_to: date | None):
    if date_from:
        statement = statement.where(Transaction.booked_on >= date_from)
    if date_to:
        statement = statement.where(Transaction.booked_on <= date_to)
    return statement
