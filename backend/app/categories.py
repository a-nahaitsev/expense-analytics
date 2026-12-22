"""Assign a spending category from a transaction description.

This is ordinary Python: a list of rules, a loop, and string checks.
pandas later applies `categorize` to every row.
"""

import re
from typing import Iterable

# Each rule is (category name, keywords). The first matching rule wins.
# Keywords are lowercase because we compare against a lowercased description.
CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Income", ("salary", "payroll", "refund", "deposit")),
    ("Rent", ("rent", "landlord")),
    ("Utilities", ("electric", "electricity", "water", "gas bill", "internet", "mobile", "utility", "utilities")),
    ("Groceries", ("grocery", "groceries", "supermarket", "hypermarket", "aldi", "lidl", "tesco", "walmart", "market")),
    ("Transport", ("uber", "bolt", "metro", "fuel", "petrol", "shell", "parking", "train")),
    ("Dining", ("cafe", "coffee", "restaurant", "pizza", "mcdonald", "starbucks", "sushi")),
    ("Shopping", ("amazon", "ikea", "zara", "mall", "store")),
    ("Health", ("pharmacy", "clinic", "dentist", "hospital", "doctor")),
    ("Sports", ("gym", "fitness", "sports", "club", "club med")),
]


def categorize(description: str, amount: float) -> str:
    """Return a category for one transaction.

    Positive amounts are treated as Income unless a more specific rule matches.
    Negative amounts are expenses, so they are never Income.
    Unknown descriptions fall back to Other.
    """
    text = description.lower()

    for category, keywords in CATEGORY_RULES:
        if category == "Income" and amount < 0:
            continue
        if _contains_any(text, keywords):
            return category

    if amount > 0:
        return "Income"

    return "Other"


def _contains_any(text: str, keywords: Iterable[str]) -> bool:
    """Match whole words only, also with a plural or possessive "s".

    Digits and punctuation may touch a keyword ("shell1234"), letters may not,
    so "rent" does not match "parent".
    """
    return any(
        re.search(rf"(?<![a-z]){re.escape(keyword)}(?:'?s)?(?![a-z])", text)
        for keyword in keywords
    )
