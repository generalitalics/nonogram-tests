"""Auth, admin gates, ownership spoofing, CAPTCHA, and session checks."""
import httpx
import pytest

from tests.helpers.auth import (
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_ADMIN_USERNAME,
    create_user,
    login,
    login_admin,
    unique_username,
)


def test_users_list_requires_auth(http_client: httpx.Client):
    resp = http_client.get("/auth/users")
    assert resp.status_code == 401


def test_generate_user_requires_admin(http_client: httpx.Client):
    resp = http_client.post(
        "/auth/generate",
        json={
            "username": "hacker",
            "password": "password1",
            "is_admin": True,
        },
    )
    assert resp.status_code == 401


def test_register_requires_admin(http_client: httpx.Client):
    resp = http_client.post(
        "/auth/register",
        json={
            "username": unique_username("reg"),
            "password": "password1",
            "is_admin": False,
        },
    )
    assert resp.status_code == 401


def test_admin_can_list_users(http_client: httpx.Client, admin_auth_headers: dict):
    resp = http_client.get("/auth/users", headers=admin_auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("success") is True
    assert isinstance(data.get("users"), list)
    for user in data["users"]:
        assert "password" not in user
        assert "password_hash" not in user
        assert "username" in user
        assert "id" in user


def test_non_admin_cannot_list_or_create_users(
    http_client: httpx.Client, admin_auth_headers: dict
):
    _name, _pw, headers = create_user(http_client, admin_auth_headers, is_admin=False)

    assert http_client.get("/auth/users", headers=headers).status_code == 403
    assert (
        http_client.post(
            "/auth/generate",
            json={
                "username": unique_username("deny"),
                "password": "password1",
                "is_admin": True,
            },
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        http_client.post(
            "/auth/register",
            json={
                "username": unique_username("deny2"),
                "password": "password1",
                "is_admin": False,
            },
            headers=headers,
        ).status_code
        == 403
    )


def test_login_returns_bearer_token(http_client: httpx.Client):
    headers = login_admin(http_client)
    assert headers["Authorization"].startswith("Bearer ")


def test_me_requires_auth_and_returns_user(
    http_client: httpx.Client, admin_auth_headers: dict
):
    assert http_client.get("/auth/me").status_code == 401

    resp = http_client.get("/auth/me", headers=admin_auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("success") is True
    user = data["user"]
    assert user["username"] == DEFAULT_ADMIN_USERNAME
    assert user["is_admin"] is True
    assert "was_first_touch" in user
    assert "onboarding_status" in user


def test_invalid_bearer_rejected(http_client: httpx.Client):
    resp = http_client.get(
        "/auth/me",
        headers={"Authorization": "Bearer not.a.valid.token"},
    )
    assert resp.status_code == 401


def test_progress_save_requires_auth(http_client: httpx.Client):
    resp = http_client.post(
        "/progress/save",
        json={
            "level": 1,
            "difficulty": "easy",
            "matrix": [[0] * 7 for _ in range(7)],
            "reason": "manual",
        },
    )
    assert resp.status_code == 401


def test_progress_save_rejects_username_spoof(
    http_client: httpx.Client, admin_auth_headers: dict
):
    resp = http_client.post(
        "/progress/save",
        json={
            "username": "someone_else",
            "level": 1,
            "difficulty": "easy",
            "matrix": [[0] * 7 for _ in range(7)],
            "reason": "manual",
        },
        headers=admin_auth_headers,
    )
    assert resp.status_code == 403


def test_levels_list_requires_auth(http_client: httpx.Client):
    resp = http_client.get("/levels?difficulty=easy")
    assert resp.status_code == 401


def test_auth_config_is_public(http_client: httpx.Client):
    resp = http_client.get("/auth/config")
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("success") is True
    assert "google_oauth_enabled" in data
    assert isinstance(data.get("legal_documents"), list)
    for doc in data["legal_documents"]:
        assert "id" in doc
        assert "url" in doc
        assert doc["url"].startswith("/api/legal/")


def test_legal_consent_sets_cookie(http_client: httpx.Client):
    denied = http_client.post("/auth/legal-consent", json={"accepted": False})
    assert denied.status_code == 400

    ok = http_client.post("/auth/legal-consent", json={"accepted": True})
    assert ok.status_code == 200
    assert ok.json().get("success") is True
    assert "legal_consent" in ok.cookies


def test_google_login_requires_legal_consent(http_client: httpx.Client):
    # Fresh client without consent cookie
    with httpx.Client(base_url=str(http_client.base_url), timeout=10.0) as fresh:
        resp = fresh.get("/auth/google/login", follow_redirects=False)
        assert resp.status_code == 403


def test_google_session_rejects_invalid_handoff(http_client: httpx.Client):
    resp = http_client.post(
        "/auth/google/session",
        json={"token": "eyJhbGciOiJIUzI1NiJ9.invalid.signature"},
    )
    assert resp.status_code in (401, 403)


def test_captcha_endpoint_and_lockout_after_failures(http_client: httpx.Client):
    captcha = http_client.get("/auth/captcha")
    assert captcha.status_code == 200
    body = captcha.json()
    assert body.get("success") is True
    assert "captcha_id" in body["captcha"]
    assert "question" in body["captcha"]
    assert "answer" not in body["captcha"]

    probe = unique_username("cap")
    last = None
    for _ in range(4):
        last = http_client.post(
            "/auth/login",
            json={"username": probe, "password": "definitely-wrong-1"},
        )
    assert last is not None
    # After threshold: CAPTCHA required (403) — never reveal whether user exists
    assert last.status_code in (401, 403)
    if last.status_code == 403:
        detail = last.json().get("detail")
        assert isinstance(detail, dict)
        assert detail.get("captcha_required") is True
        assert "captcha" in detail


def test_wrong_password_does_not_enumerate_users(http_client: httpx.Client):
    missing = http_client.post(
        "/auth/login",
        json={"username": unique_username("nouser"), "password": "password1"},
    )
    wrong = http_client.post(
        "/auth/login",
        json={
            "username": DEFAULT_ADMIN_USERNAME,
            "password": "definitely-not-the-password-99",
        },
    )
    # Same status for missing vs wrong password (when CAPTCHA not yet required)
    if missing.status_code == 401 and wrong.status_code == 401:
        assert missing.json().get("detail") == wrong.json().get("detail")


def test_change_password_requires_old_password_and_rejects_spoof(
    http_client: httpx.Client, admin_auth_headers: dict
):
    name, old_pw, headers = create_user(http_client, admin_auth_headers)
    new_pw = "NewPass99"

    spoof = http_client.post(
        "/auth/change-password",
        json={
            "username": DEFAULT_ADMIN_USERNAME,
            "old_password": old_pw,
            "new_password": new_pw,
        },
        headers=headers,
    )
    assert spoof.status_code == 403

    bad_old = http_client.post(
        "/auth/change-password",
        json={"old_password": "WrongOld1", "new_password": new_pw},
        headers=headers,
    )
    assert bad_old.status_code == 400

    weak = http_client.post(
        "/auth/change-password",
        json={"old_password": old_pw, "new_password": "short"},
        headers=headers,
    )
    assert weak.status_code == 422

    ok = http_client.post(
        "/auth/change-password",
        json={"old_password": old_pw, "new_password": new_pw},
        headers=headers,
    )
    assert ok.status_code == 200
    assert ok.json().get("success") is True

    # Old password no longer works; new password does
    assert (
        http_client.post(
            "/auth/login",
            json={"username": name, "password": old_pw},
        ).status_code
        == 401
    )
    login(http_client, name, new_pw)


def test_onboarding_requires_auth_and_rejects_spoof(
    http_client: httpx.Client, admin_auth_headers: dict
):
    assert http_client.get("/auth/onboarding-state").status_code == 401

    name, _pw, headers = create_user(http_client, admin_auth_headers)

    state = http_client.get("/auth/onboarding-state", headers=headers)
    assert state.status_code == 200
    assert state.json()["state"]["username"] == name

    spoof = http_client.post(
        "/auth/onboarding/start",
        json={"username": DEFAULT_ADMIN_USERNAME, "replay": False},
        headers=headers,
    )
    assert spoof.status_code == 403

    start = http_client.post(
        "/auth/onboarding/start",
        json={"replay": False},
        headers=headers,
    )
    assert start.status_code == 200
    assert start.json()["state"]["onboarding_status"] == "in_progress"

    complete = http_client.post(
        "/auth/onboarding/complete",
        json={},
        headers=headers,
    )
    assert complete.status_code == 200
    assert complete.json()["state"]["onboarding_status"] == "completed"

    first_touch = http_client.post(
        "/auth/first-touch",
        json={},
        headers=headers,
    )
    assert first_touch.status_code == 200


def test_non_admin_cannot_send_game_or_create_nonogram(
    http_client: httpx.Client, admin_auth_headers: dict
):
    _name, _pw, headers = create_user(http_client, admin_auth_headers, is_admin=False)

    send = http_client.post(
        "/api/game/send",
        json={
            "difficulty": "easy",
            "matrix": [[1, 0], [0, 1]],
            "label": "should-fail",
            "emoji": "🚫",
        },
        headers=headers,
    )
    assert send.status_code == 403

    create = http_client.get("/nonogram/create", headers=headers)
    assert create.status_code == 403

    info = http_client.get("/levels/easy/info", headers=headers)
    assert info.status_code == 403
