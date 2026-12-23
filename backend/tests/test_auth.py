import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app import auth
from app.main import app

DOMAIN = "tenant.example.com"
AUDIENCE = "https://expense-analytics-api"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def anonymous(monkeypatch):
    """The real app with real token checks; only Auth0's public key is faked."""
    monkeypatch.setenv("AUTH0_DOMAIN", DOMAIN)
    monkeypatch.setenv("AUTH0_AUDIENCE", AUDIENCE)
    fake = SimpleNamespace(
        get_signing_key_from_jwt=lambda token: SimpleNamespace(key=KEY.public_key())
    )
    monkeypatch.setattr(auth, "_jwks_client", lambda domain: fake)
    return TestClient(app)


def token(key=KEY, **changes) -> str:
    claims = {
        "sub": "auth0|1",
        "aud": AUDIENCE,
        "iss": f"https://{DOMAIN}/",
        "exp": time.time() + 60,
    } | changes
    return jwt.encode(claims, key, algorithm="RS256")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/transactions"),
        ("delete", "/transactions"),
        ("get", "/summary/by-category"),
        ("post", "/imports"),
    ],
)
def test_data_routes_need_a_token(anonymous, method, path):
    files = {"file": ("a.csv", b"x", "text/csv")} if method == "post" else None
    assert anonymous.request(method, path, files=files).status_code == 401


def test_health_stays_public(anonymous):
    assert anonymous.get("/health").status_code == 200


@pytest.mark.parametrize(
    "bad",
    [
        "not-a-token",
        token(key=OTHER_KEY),
        token(aud="https://another-api"),
        token(iss="https://evil.example/"),
        token(exp=time.time() - 60),
    ],
)
def test_bad_token_is_refused(anonymous, bad):
    response = anonymous.get("/transactions", headers={"Authorization": f"Bearer {bad}"})
    assert response.status_code == 401


def test_good_token_returns_the_user(anonymous):
    credentials = SimpleNamespace(credentials=token())
    assert auth.require_user(credentials) == "auth0|1"


def test_missing_settings_keep_the_api_closed(anonymous, monkeypatch):
    monkeypatch.delenv("AUTH0_DOMAIN")
    assert anonymous.get("/transactions").status_code == 503
