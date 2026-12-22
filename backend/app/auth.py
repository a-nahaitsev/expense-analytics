"""Check the Auth0 access token that the React app sends with every request."""

import os
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)


@lru_cache
def _jwks_client(domain: str) -> jwt.PyJWKClient:
    """Download and cache the public keys Auth0 signs tokens with."""
    return jwt.PyJWKClient(f"https://{domain}/.well-known/jwks.json")


def require_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    """Return the Auth0 user id, or refuse the request."""
    domain = os.getenv("AUTH0_DOMAIN")
    audience = os.getenv("AUTH0_AUDIENCE")
    if not domain or not audience:
        # Closed by default: a missing setting must never open the API.
        raise HTTPException(status_code=503, detail="Auth0 is not configured on the server")
    if credentials is None:
        raise _unauthorized()

    try:
        key = _jwks_client(domain).get_signing_key_from_jwt(credentials.credentials)
        claims = jwt.decode(
            credentials.credentials,
            key.key,
            algorithms=["RS256"],
            audience=audience,
            issuer=f"https://{domain}/",
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        raise HTTPException(status_code=503, detail="Could not reach Auth0") from exc
    except jwt.PyJWTError as exc:
        raise _unauthorized() from exc
    return claims["sub"]


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Please log in",
        headers={"WWW-Authenticate": "Bearer"},
    )
