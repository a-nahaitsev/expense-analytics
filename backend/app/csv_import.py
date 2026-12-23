"""Read a bank CSV export and turn it into clean transaction rows.

Expected columns: date, description, amount
- date: a calendar day: 2026-03-14, 14.03.2026 or 03/14/2026
  (with slashes the month comes first, unless the file shows otherwise)
- description: merchant or payment text
- amount: negative = expense, positive = income; -1234.50, "-1,234.50"
  and "-1 234,50" are all accepted
"""

import logging
import math
import re
from datetime import date
from io import BytesIO

import pandas as pd

from app.categories import categorize
from app.limits import MAX_CSV_ROWS

REQUIRED_COLUMNS = ("date", "description", "amount")
# The size of the description column in the database.
MAX_DESCRIPTION_LENGTH = 255
# Far above any personal payment, and small enough that sums cannot overflow.
MAX_AMOUNT = 1_000_000_000_000

logger = logging.getLogger(__name__)

# Day, month and year around "." or "/".
NUMERIC_DATE = re.compile(r"(\d{1,2})([./])(\d{1,2})\2(\d{4}|\d{2})")
# 1,234.50 (comma groups thousands)
COMMA_GROUPED = re.compile(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?")
# 12,50  1.234,50  1 234,50 (comma is the decimal mark)
DECIMAL_COMMA = re.compile(r"[+-]?(\d{1,3}([ .]\d{3})+|\d+),\d{1,2}")
# 1 234.50
SPACE_GROUPED = re.compile(r"[+-]?\d{1,3}( \d{3})+(\.\d+)?")


class CsvImportError(ValueError):
    """Raised when the uploaded file cannot be imported."""


def load_transactions(file_bytes: bytes) -> tuple[pd.DataFrame, int]:
    """Parse CSV bytes into a cleaned DataFrame.

    Returns (clean_rows, rejected_count).
    rejected_count is how many original rows were dropped as invalid.
    """
    try:
        # pandas reads the CSV into a DataFrame: a table with named columns.
        # One row over the limit is enough to know that the file is too long.
        raw = pd.read_csv(BytesIO(file_bytes), dtype=str, nrows=MAX_CSV_ROWS + 1)
    except Exception as exc:  # noqa: BLE001 - we convert any parse failure into a clear API error
        # The parser's own message goes to the server log, not to the user.
        logger.warning("Could not parse an uploaded CSV: %s", exc)
        raise CsvImportError(
            "Could not read CSV. Use a comma-separated UTF-8 text file with a header row."
        ) from exc

    raw.columns = [str(column).strip().lower() for column in raw.columns]
    missing = [column for column in REQUIRED_COLUMNS if column not in raw.columns]
    if missing:
        raise CsvImportError(
            "CSV must include columns: date, description, amount. "
            f"Missing: {', '.join(missing)}"
        )

    original_count = len(raw)
    if original_count > MAX_CSV_ROWS:
        raise CsvImportError(
            f"The file has too many rows. The limit is {MAX_CSV_ROWS:,} rows; split it into parts."
        )

    # Keep only the columns we understand, then drop rows with empty cells.
    frame = raw.loc[:, list(REQUIRED_COLUMNS)].copy()
    # PostgreSQL cannot store the NUL character.
    frame["description"] = (
        frame["description"].astype(str).str.replace("\x00", "", regex=False).str.strip()
    )
    frame = frame.replace({"description": {"": pd.NA, "nan": pd.NA}})
    frame = frame.dropna(subset=["date", "description", "amount"])
    frame = frame[frame["description"].map(len) <= MAX_DESCRIPTION_LENGTH].copy()

    # Convert text into real types. Invalid values become empty and are dropped.
    # Dates are plain dates (no time) so the database and API stay simple.
    frame["date"] = _parse_dates(frame["date"])
    frame["amount"] = frame["amount"].map(_parse_amount)
    frame = frame.dropna(subset=["date", "amount"])
    frame["amount"] = frame["amount"].astype(float)

    # Apply our Python categorizer to every remaining row.
    frame["category"] = [
        categorize(description, amount)
        for description, amount in zip(frame["description"], frame["amount"], strict=True)
    ]

    rejected_count = original_count - len(frame)
    return frame.reset_index(drop=True), rejected_count


def _parse_dates(column: pd.Series) -> pd.Series:
    texts = column.str.strip()
    # One order for the whole file: a slash date like 25/03 proves day-first.
    day_first = any(
        match and match[2] == "/" and int(match[1]) > 12
        for match in map(NUMERIC_DATE.fullmatch, texts)
    )
    return pd.Series(
        [_parse_date(text, day_first) for text in texts],
        index=column.index,
        dtype=object,
    )


def _parse_date(text: str, slash_day_first: bool) -> date | None:
    match = NUMERIC_DATE.fullmatch(text)
    if not match:
        parsed = pd.to_datetime(text, errors="coerce")
        return None if pd.isna(parsed) else parsed.date()

    first, separator, second, year = match.groups()
    # Dotted dates are always day.month.year.
    day_first = separator == "." or slash_day_first
    day, month = (first, second) if day_first else (second, first)
    try:
        return date(int(year) + (2000 if len(year) == 2 else 0), int(month), int(day))
    except ValueError:
        return None


def _parse_amount(text: str) -> float | None:
    text = text.strip().replace("\xa0", " ").replace("\u202f", " ")
    if COMMA_GROUPED.fullmatch(text):
        text = text.replace(",", "")
    elif DECIMAL_COMMA.fullmatch(text):
        text = text.replace(" ", "").replace(".", "").replace(",", ".")
    elif SPACE_GROUPED.fullmatch(text):
        text = text.replace(" ", "")
    try:
        value = float(text)
    except ValueError:
        return None
    # float() also accepts "inf" and "nan", which are not amounts.
    if not math.isfinite(value) or abs(value) > MAX_AMOUNT:
        return None
    return value
