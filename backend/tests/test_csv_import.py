from datetime import date
from pathlib import Path

import pytest

from app.csv_import import CsvImportError, load_transactions

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
HEADER = "date,description,amount\n"


def load(body: str, header: str = HEADER):
    return load_transactions((header + body).encode())


def test_valid_row_is_converted_and_categorized():
    frame, rejected = load("2026-03-14, Starbucks coffee , -4.80\n")

    assert rejected == 0
    assert frame.to_dict(orient="records") == [
        {
            "date": date(2026, 3, 14),
            "description": "Starbucks coffee",
            "amount": -4.8,
            "category": "Dining",
        }
    ]


def test_header_case_spaces_and_extra_columns():
    frame, rejected = load(
        "2026-03-14,x,-1,note\n", header=" Date ,DESCRIPTION,Amount,extra\n"
    )

    assert rejected == 0
    assert list(frame.columns) == ["date", "description", "amount", "category"]


def test_utf8_bom_is_accepted():
    frame, _ = load("2026-03-14,x,-1\n", header="\ufeff" + HEADER)
    assert len(frame) == 1


@pytest.mark.parametrize(
    "row",
    [
        ",x,-1",
        "2026-03-14,,-1",
        "2026-03-14,   ,-1",
        "2026-03-14,x,",
        "not-a-date,x,-1",
        "2026-02-30,x,-1",
        "2026-03-14,x,abc",
    ],
)
def test_invalid_row_is_rejected_and_counted(row):
    frame, rejected = load(f"2026-03-01,ok,-1\n{row}\n")

    assert list(frame["description"]) == ["ok"]
    assert rejected == 1


def test_header_only_file_gives_no_rows():
    frame, rejected = load("")
    assert (len(frame), rejected) == (0, 0)


def test_empty_file_raises():
    with pytest.raises(CsvImportError, match="Could not read CSV"):
        load_transactions(b"")


def test_missing_column_is_named():
    with pytest.raises(CsvImportError, match="Missing: amount"):
        load("2026-03-14,x\n", header="date,description\n")


# The sample file has two deliberately broken rows, the April file has none.
@pytest.mark.parametrize(
    ("name", "expected_rejected"),
    [("sample_transactions.csv", 2), ("april_transactions.csv", 0)],
)
def test_bundled_sample_files(name, expected_rejected):
    frame, rejected = load_transactions((DATA_DIR / name).read_bytes())

    assert rejected == expected_rejected
    assert len(frame) > 0


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("04.03.2026", "25.03.2026"),
        ("04.03.26", "25.03.26"),
        ("04/03/2026", "25/03/2026"),  # 25 proves the file is day-first
        ("03/04/2026", "03/25/2026"),
        ("03/04/2026", "2026-03-25"),  # month-first by default
    ],
)
def test_date_formats(first, second):
    frame, rejected = load(f"{first},a,-1\n{second},b,-1\n")

    assert rejected == 0
    assert list(frame["date"]) == [date(2026, 3, 4), date(2026, 3, 25)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('"-1,234.50"', -1234.50),
        ('"1,234"', 1234.0),
        ('"-12,50"', -12.50),
        ('"-1.234,50"', -1234.50),
        ("-1 234.50", -1234.50),
        ('"-1\xa0234,50"', -1234.50),
        ("+15", 15.0),
    ],
)
def test_formatted_amounts(text, expected):
    frame, _ = load(f"2026-03-14,x,{text}\n")
    assert list(frame["amount"]) == [expected]


@pytest.mark.parametrize("text", ["inf", "-inf", "nan", '"1,2,3"'])
def test_non_numbers_are_rejected(text):
    frame, rejected = load(f"2026-03-14,x,{text}\n")
    assert (len(frame), rejected) == (0, 1)
