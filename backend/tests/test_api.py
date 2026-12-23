import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

from app.auth import require_user
from app.db import upgrade_db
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


def test_summary_totals_per_category(client):
    upload(client)

    assert client.get("/summary/by-category").json() == [
        {"category": "Groceries", "total": -100.0, "count": 2},
        {"category": "Dining", "total": -5.0, "count": 1},
        {"category": "Income", "total": 3000.0, "count": 1},
    ]


def test_summary_respects_date_filter(client):
    upload(client)

    rows = client.get("/summary/by-category", params={"date_from": "2026-02-01"}).json()
    assert rows == [{"category": "Dining", "total": -5.0, "count": 1}]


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
