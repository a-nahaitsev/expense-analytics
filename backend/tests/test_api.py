import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

from app import main
from app.auth import require_user
from app.db import upgrade_db
from app.limits import ImportGate
from app.main import app

CSV = (
    "date,description,amount\n"
    "2026-01-02,Salary payroll,3000\n"
    "2026-01-05,Lidl supermarket,-60\n"
    "2026-01-20,Lidl supermarket,-40\n"
    "2026-02-01,Starbucks coffee,-5\n"
    "bad-date,broken row,-1\n"
)


def upload(client, content: str = CSV, name: str = "bank.csv"):
    return client.post("/imports", files={"file": (name, content.encode(), "text/csv")})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_import_reports_counts(client):
    response = upload(client)

    assert response.status_code == 200
    assert response.json() == {"imported": 4, "skipped_duplicates": 0, "rejected": 1}


def test_reimport_skips_duplicates(client):
    upload(client)

    assert upload(client).json() == {"imported": 0, "skipped_duplicates": 4, "rejected": 1}
    assert len(client.get("/transactions").json()) == 4


def test_uppercase_extension_is_accepted(client):
    assert upload(client, name="BANK.CSV").status_code == 200


@pytest.mark.parametrize(
    ("content", "name", "message"),
    [
        (CSV, "bank.txt", "Please upload a .csv file"),
        ("a,b\n1,2\n", "bank.csv", "Missing: date, description, amount"),
        ("", "bank.csv", "Could not read CSV"),
    ],
)
def test_bad_upload_is_a_400(client, content, name, message):
    response = upload(client, content, name)

    assert response.status_code == 400
    assert message in response.json()["detail"]


def test_transactions_are_newest_first(client):
    upload(client)

    dates = [row["booked_on"] for row in client.get("/transactions").json()]
    assert dates == ["2026-02-01", "2026-01-20", "2026-01-05", "2026-01-02"]


def test_filter_by_category_and_inclusive_dates(client):
    upload(client)

    rows = client.get(
        "/transactions",
        params={"category": "Groceries", "date_from": "2026-01-05", "date_to": "2026-01-05"},
    ).json()

    assert [(row["booked_on"], row["amount"]) for row in rows] == [("2026-01-05", -60.0)]


def test_invalid_date_filter_is_a_422(client):
    assert client.get("/transactions", params={"date_from": "nope"}).status_code == 422


def summary(category, total, count, income=0.0, spent=0.0, spent_count=0):
    return {
        "category": category,
        "total": total,
        "count": count,
        "income": income,
        "spent": spent,
        "spent_count": spent_count,
    }


def test_summary_totals_per_category(client):
    upload(client)

    assert client.get("/summary/by-category").json() == [
        summary("Groceries", -100.0, 2, spent=100.0, spent_count=2),
        summary("Dining", -5.0, 1, spent=5.0, spent_count=1),
        summary("Income", 3000.0, 1, income=3000.0),
    ]


def test_summary_respects_date_filter(client):
    upload(client)

    rows = client.get("/summary/by-category", params={"date_from": "2026-02-01"}).json()
    assert rows == [summary("Dining", -5.0, 1, spent=5.0, spent_count=1)]


def test_search_applies_to_rows_and_totals(client):
    upload(client)

    params = {"search": "LIDL"}
    assert len(client.get("/transactions", params=params).json()) == 2
    assert [row["spent"] for row in client.get("/summary/by-category", params=params).json()] == [100.0]
    # Wildcards are plain characters.
    assert client.get("/transactions", params={"search": "%"}).json() == []


def test_transactions_are_paginated(client):
    upload(client)

    first = client.get("/transactions", params={"limit": 3}).json()
    second = client.get("/transactions", params={"limit": 3, "offset": 3}).json()

    assert [len(first), len(second)] == [3, 1]
    assert not {row["id"] for row in first} & {row["id"] for row in second}
    assert client.get("/transactions", params={"limit": 501}).status_code == 422


def test_delete_removes_only_the_users_own_rows(client):
    log_in_as("alice")
    upload(client)
    log_in_as("bob")
    upload(client)

    assert client.delete("/transactions").json() == {"deleted": 4}
    assert client.get("/transactions").json() == []
    log_in_as("alice")
    assert len(client.get("/transactions").json()) == 4


def test_row_quota_per_user(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_ROWS_PER_USER", 4)
    assert upload(client).status_code == 200
    # Duplicates add nothing, so they are still accepted at the quota.
    assert upload(client).status_code == 200

    response = upload(client, "date,description,amount\n2026-03-01,one more,-1\n")
    assert response.status_code == 400
    assert "Delete your data" in response.json()["detail"]


def test_imports_per_minute_are_limited(client):
    for _ in range(10):
        assert upload(client).status_code == 200

    response = upload(client)
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


def test_gate_allows_one_import_at_a_time_and_recovers():
    now = [0.0]
    gate = ImportGate(per_minute=2, clock=lambda: now[0])
    with gate.enter("a"):
        with pytest.raises(HTTPException):
            with gate.enter("a"):
                pass
        with gate.enter("b"):
            pass
    with gate.enter("a"):
        pass
    with pytest.raises(HTTPException):
        with gate.enter("a"):
            pass
    now[0] = 61.0
    with gate.enter("a"):
        pass


def test_long_description_and_huge_amount_are_rejected_rows(client):
    content = (
        "date,description,amount\n"
        f"2026-01-01,{'a' * 256},-1\n"
        f"2026-01-01,{'b' * 255},-1\n"
        "2026-01-01,big,1e308\n"
    )

    assert upload(client, content).json() == {"imported": 1, "skipped_duplicates": 0, "rejected": 2}
    assert client.get("/summary/by-category").status_code == 200


def test_parser_error_text_is_not_returned(client):
    detail = upload(client, 'date,description,amount\n"unclosed').json()["detail"]

    assert detail.startswith("Could not read CSV.")
    assert "EOF" not in detail and "tokeniz" not in detail


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_off_by_default(client, path):
    assert client.get(path).status_code == 404


def log_in_as(user_id: str) -> None:
    app.dependency_overrides[require_user] = lambda: user_id


def test_users_see_only_their_own_rows(client):
    log_in_as("alice")
    upload(client)
    log_in_as("bob")

    assert client.get("/transactions").json() == []
    assert client.get("/summary/by-category").json() == []
    assert client.get("/transactions", params={"category": "Groceries"}).json() == []

    # The same file is not a duplicate for another user.
    assert upload(client).json()["imported"] == 4
    assert len(client.get("/transactions").json()) == 4


def test_upgrade_keeps_old_rows_and_gives_them_to_the_chosen_owner():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as connection:
        # The table as the previous version created it.
        connection.execute(
            text(
                "CREATE TABLE transactions (id INTEGER PRIMARY KEY, booked_on DATE, "
                "description VARCHAR(255), amount FLOAT, category VARCHAR(50))"
            )
        )
        connection.execute(
            text("INSERT INTO transactions VALUES (1, '2026-01-02', 'Lidl', -5, 'Groceries')")
        )
    owners = text("SELECT user_id FROM transactions")

    upgrade_db(engine)
    with engine.connect() as connection:
        assert connection.execute(owners).scalars().all() == [None]

    upgrade_db(engine, "auth0|me")
    upgrade_db(engine, "auth0|someone-else")  # already owned rows never move
    with engine.connect() as connection:
        assert connection.execute(owners).scalars().all() == ["auth0|me"]
    assert "user_id" in {column["name"] for column in inspect(engine).get_columns("transactions")}
    engine.dispose()


def rows_csv(count: int) -> str:
    return "date,description,amount\n" + "2026-01-02,Lidl,-1\n" * count


def test_too_large_upload_is_a_413_the_browser_can_read(client):
    response = client.post(
        "/imports",
        files={"file": ("bank.csv", b"x" * (2 * 1024 * 1024 + 1), "text/csv")},
        headers={"Origin": "http://localhost:5173"},
    )

    assert response.status_code == 413
    assert "2 MB" in response.json()["detail"]
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_too_large_upload_without_content_length_is_a_413(client):
    def chunks():
        yield (
            b'--x\r\nContent-Disposition: form-data; name="file"; filename="bank.csv"'
            b"\r\n\r\n"
        )
        for _ in range(3):
            yield b"x" * (1024 * 1024)
        yield b"\r\n--x--\r\n"

    response = client.post(
        "/imports",
        content=chunks(),
        headers={"Content-Type": "multipart/form-data; boundary=x"},
    )

    assert response.status_code == 413


def test_row_limit(client):
    assert upload(client, rows_csv(10_000)).status_code == 200

    response = upload(client, rows_csv(10_001))
    assert response.status_code == 400
    assert "10,000" in response.json()["detail"]
