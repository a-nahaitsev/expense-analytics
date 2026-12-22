import pytest

from app.categories import CATEGORY_RULES, categorize


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("City Rent January", "Rent"),
        ("Electric utility bill", "Utilities"),
        ("Lidl supermarket groceries", "Groceries"),
        ("Uber trip to office", "Transport"),
        ("Starbucks coffee", "Dining"),
        ("Amazon store order", "Shopping"),
        ("Dentist visit", "Health"),
        ("Gym membership", "Sports"),
    ],
)
def test_known_descriptions(description, expected):
    assert categorize(description, -10.0) == expected


def test_salary_is_income():
    assert categorize("Salary January payroll", 3200.0) == "Income"


def test_matching_ignores_case():
    assert categorize("STARBUCKS COFFEE", -5.0) == "Dining"


@pytest.mark.parametrize(
    ("amount", "expected"), [(-1.0, "Other"), (0.0, "Other"), (1.0, "Income")]
)
def test_unknown_description_falls_back_by_sign(amount, expected):
    assert categorize("Zzz unknown", amount) == expected


def test_specific_rule_wins_over_positive_amount():
    assert categorize("Amazon payment", 20.0) == "Shopping"


def test_first_matching_rule_wins():
    # "refund" (Income) is listed before "amazon" (Shopping).
    assert categorize("Amazon refund", 20.0) == "Income"


def test_every_keyword_is_lowercase():
    # Descriptions are lowercased, so an uppercase keyword could never match.
    for _, keywords in CATEGORY_RULES:
        assert all(keyword == keyword.lower() for keyword in keywords)


@pytest.mark.parametrize(
    ("description", "wrong_category"),
    [
        ("Parent meeting fee", "Rent"),
        ("Current account fee", "Rent"),
        ("Training course", "Transport"),
        ("Small business service", "Shopping"),
    ],
)
def test_keyword_does_not_match_part_of_a_word(description, wrong_category):
    assert categorize(description, -10.0) != wrong_category


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("McDonald's", "Dining"),
        ("Weekly groceries", "Groceries"),
        ("Electricity invoice", "Utilities"),
        ("SHELL1234 station", "Transport"),
    ],
)
def test_keyword_word_forms(description, expected):
    assert categorize(description, -10.0) == expected


def test_negative_amount_is_never_income():
    assert categorize("Security deposit", -950.0) == "Other"
