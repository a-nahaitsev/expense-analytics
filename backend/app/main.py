"""FastAPI application: health check, CSV import, transaction list, category summary."""

import os
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import Select, case, delete, func, select
from sqlalchemy.orm import Session

from app.auth import require_user
from app.csv_import import CsvImportError, load_transactions
from app.db import Transaction, existing_keys, get_session, init_db
from app.limits import MAX_ROWS_PER_USER, ImportGate, LimitBodySize

# /docs, /redoc and /openapi.json are off unless asked for, so production hides them.
API_DOCS = os.getenv("ENABLE_API_DOCS") == "1"

app = FastAPI(
    title="Expense Analytics API",
    docs_url="/docs" if API_DOCS else None,
    redoc_url="/redoc" if API_DOCS else None,
    openapi_url="/openapi.json" if API_DOCS else None,
)
import_gate = ImportGate()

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
    income: float
    spent: float
    spent_count: int


class DeleteResult(BaseModel):
    deleted: int


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# A plain `def` route runs in a worker thread, so a long import does not stop
# the other requests.
@app.post("/imports", response_model=ImportResult)
def import_csv(
    user_id: UserId,
    file: Annotated[UploadFile, File()],
    session: Annotated[Session, Depends(get_session)],
) -> ImportResult:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv file")

    with import_gate.enter(user_id):
        try:
            frame, rejected = load_transactions(file.file.read())
        except CsvImportError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        imported, skipped_duplicates = _store(session, user_id, frame.to_dict(orient="records"))

    return ImportResult(
        imported=imported,
        skipped_duplicates=skipped_duplicates,
        rejected=rejected,
    )


def _store(session: Session, user_id: str, rows: list[dict]) -> tuple[int, int]:
    """Save the rows that are new for this user. Returns (imported, skipped)."""
    if not rows:
        return 0, 0

    dates = [row["date"] for row in rows]
    known = existing_keys(session, user_id, min(dates), max(dates))
    new_rows = [
        Transaction(
            user_id=user_id,
            booked_on=row["date"],
            description=str(row["description"]),
            amount=float(row["amount"]),
            category=str(row["category"]),
        )
        for row in rows
        if (row["date"], str(row["description"]), float(row["amount"])) not in known
    ]

    stored = session.scalar(
        select(func.count(Transaction.id)).where(Transaction.user_id == user_id)
    )
    if new_rows and stored + len(new_rows) > MAX_ROWS_PER_USER:
        raise HTTPException(
            status_code=400,
            detail=(
                f"An account can hold {MAX_ROWS_PER_USER:,} transactions and you have "
                f"{stored:,}. Delete your data or import a smaller file."
            ),
        )

    session.add_all(new_rows)
    session.commit()
    return len(new_rows), len(rows) - len(new_rows)


@app.get("/transactions", response_model=list[TransactionOut])
def list_transactions(
    user_id: UserId,
    session: Annotated[Session, Depends(get_session)],
    category: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=255),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=MAX_ROWS_PER_USER),
) -> list[Transaction]:
    statement = _apply_filters(
        select(Transaction).where(Transaction.user_id == user_id),
        category,
        search,
        date_from,
        date_to,
    ).order_by(
        Transaction.booked_on.desc(),
        Transaction.id.desc(),
    )
    return list(session.scalars(statement.limit(limit).offset(offset)))


@app.delete("/transactions", response_model=DeleteResult)
def delete_transactions(
    user_id: UserId,
    session: Annotated[Session, Depends(get_session)],
) -> DeleteResult:
    """Delete all of the logged-in user's transactions."""
    result = session.execute(delete(Transaction).where(Transaction.user_id == user_id))
    session.commit()
    return DeleteResult(deleted=result.rowcount)


@app.get("/summary/by-category", response_model=list[CategorySummary])
def summary_by_category(
    user_id: UserId,
    session: Annotated[Session, Depends(get_session)],
    category: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=255),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
) -> list[CategorySummary]:
    """Totals over every matching row, not only the page shown in the table."""
    amount = Transaction.amount
    statement = (
        select(
            Transaction.category,
            func.sum(amount).label("total"),
            func.count(Transaction.id).label("count"),
            func.sum(case((amount > 0, amount), else_=0)).label("income"),
            func.sum(case((amount < 0, -amount), else_=0)).label("spent"),
            func.sum(case((amount < 0, 1), else_=0)).label("spent_count"),
        )
        .where(Transaction.user_id == user_id)
        .group_by(Transaction.category)
        .order_by(func.sum(amount))
    )
    statement = _apply_filters(statement, category, search, date_from, date_to)

    rows = session.execute(statement).all()
    return [CategorySummary.model_validate(row, from_attributes=True) for row in rows]


def _apply_filters(
    statement: Select,
    category: str | None,
    search: str | None,
    date_from: date | None,
    date_to: date | None,
) -> Select:
    # PostgreSQL refuses the NUL character, so drop it from text filters.
    category = (category or "").replace("\x00", "")
    search = (search or "").replace("\x00", "").strip()
    if category:
        statement = statement.where(Transaction.category == category)
    if search:
        # autoescape: % and _ typed by the user are ordinary characters.
        statement = statement.where(
            func.lower(Transaction.description).contains(search.lower(), autoescape=True)
        )
    if date_from:
        statement = statement.where(Transaction.booked_on >= date_from)
    if date_to:
        statement = statement.where(Transaction.booked_on <= date_to)
    return statement
