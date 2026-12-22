import pytest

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
