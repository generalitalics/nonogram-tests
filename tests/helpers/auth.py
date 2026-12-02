"""Login helpers for authenticated API tests."""
from __future__ import annotations

import os
import uuid
from typing import Dict, Optional, Tuple

import httpx

DEFAULT_ADMIN_USERNAME = os.getenv("TEST_ADMIN_USERNAME", "player1")
DEFAULT_ADMIN_PASSWORD = os.getenv("TEST_ADMIN_PASSWORD", "password123")


def login(client: httpx.Client, username: str, password: str) -> Dict[str, str]:
    """Return Authorization headers for the given credentials."""
    resp = client.post(
        "/auth/login",
        json={"username": username, "password": password},
    )
    if resp.status_code >= 400:
        raise RuntimeError(
            f"Login failed for {username!r}: HTTP {resp.status_code} {resp.text}"
        )
    data = resp.json()
    token = data.get("access_token")
    if not token:
        raise RuntimeError(f"Login response missing access_token: {data}")
    return {"Authorization": f"Bearer {token}"}


def login_admin(client: httpx.Client) -> Dict[str, str]:
    """Return Authorization headers for the default admin test user."""
    return login(client, DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)


def unique_username(prefix: str = "tuser") -> str:
    """Generate a unique username for ephemeral test users."""
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def create_user(
    client: httpx.Client,
    admin_headers: Dict[str, str],
    *,
    username: Optional[str] = None,
    password: str = "TestPass1",
    is_admin: bool = False,
) -> Tuple[str, str, Dict[str, str]]:
    """
    Create a user via admin POST /auth/generate.
    Returns (username, password, bearer_headers for that user).
    """
    name = username or unique_username()
    resp = client.post(
        "/auth/generate",
        json={"username": name, "password": password, "is_admin": is_admin},
        headers=admin_headers,
    )
    resp.raise_for_status()
    data = resp.json()
    assert data.get("success") is True
    headers = login(client, name, password)
    return name, password, headers
