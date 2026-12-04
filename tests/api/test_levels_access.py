"""Level access control: solution matrix must not leak to non-admins."""
import httpx

from tests.helpers.auth import create_user
from tests.helpers.test_data import matrix_sample


def test_metadata_requires_auth_and_has_no_solution(
    http_client: httpx.Client,
    admin_auth_headers: dict,
    api,
):
    data = api.game.send(
        difficulty="easy",
        matrix=matrix_sample(),
        label="meta-leak-test",
        emoji="🔐",
    )
    difficulty = data["difficulty"]
    level = data["levelNumber"]
    try:
        assert http_client.get(f"/levels/{difficulty}/{level}/metadata").status_code == 401

        resp = http_client.get(
            f"/levels/{difficulty}/{level}/metadata",
            headers=admin_auth_headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body.get("success") is True
        assert "emoji" in body or body.get("emoji") is None
        assert "label" in body
        # Must not expose solution
        assert "matrix" not in body
        assert "solution" not in body
        dumped = resp.text.lower()
        assert "[[1" not in dumped
    finally:
        api.game.delete(difficulty, level)


def test_get_level_with_matrix_is_admin_only(
    http_client: httpx.Client,
    admin_auth_headers: dict,
    api,
):
    data = api.game.send(
        difficulty="easy",
        matrix=matrix_sample(),
        label="admin-level-get",
        emoji="🛡",
    )
    difficulty = data["difficulty"]
    level = data["levelNumber"]
    try:
        assert http_client.get(f"/levels/{difficulty}/{level}").status_code == 401

        _name, _pw, user_headers = create_user(
            http_client, admin_auth_headers, is_admin=False
        )
        denied = http_client.get(
            f"/levels/{difficulty}/{level}",
            headers=user_headers,
        )
        assert denied.status_code == 403

        allowed = http_client.get(
            f"/levels/{difficulty}/{level}",
            headers=admin_auth_headers,
        )
        assert allowed.status_code == 200, allowed.text
        level_body = allowed.json()["level"]
        assert level_body["matrix"] == matrix_sample()
    finally:
        api.game.delete(difficulty, level)


def test_levels_info_is_admin_only(
    http_client: httpx.Client, admin_auth_headers: dict
):
    assert http_client.get("/levels/easy/info").status_code == 401

    _name, _pw, user_headers = create_user(
        http_client, admin_auth_headers, is_admin=False
    )
    assert (
        http_client.get("/levels/easy/info", headers=user_headers).status_code
        == 403
    )

    ok = http_client.get("/levels/easy/info", headers=admin_auth_headers)
    assert ok.status_code == 200
    levels = ok.json()
    assert isinstance(levels, list)
    if levels:
        # Admin info intentionally includes matrices
        assert "matrix" in levels[0]


def test_levels_list_does_not_include_matrix(
    http_client: httpx.Client, admin_auth_headers: dict, api
):
    data = api.game.send(
        difficulty="easy",
        matrix=matrix_sample(),
        label="list-no-matrix",
        emoji="📋",
    )
    try:
        resp = http_client.get(
            "/levels?difficulty=easy",
            headers=admin_auth_headers,
        )
        assert resp.status_code == 200
        levels = resp.json()["levels"]
        assert isinstance(levels, list)
        for lvl in levels:
            assert "matrix" not in lvl
            assert "solution" not in lvl
            assert "number" in lvl
            assert "solved" in lvl
    finally:
        api.game.delete(data["difficulty"], data["levelNumber"])


def test_progress_load_does_not_return_plaintext_solution(
    http_client: httpx.Client,
    admin_auth_headers: dict,
    level_for_load: dict,
):
    """Players get clues + obfuscated compared_matrix, not raw solution as matrix."""
    resp = http_client.post(
        "/progress/load",
        json={
            "difficulty": level_for_load["difficulty"],
            "level": level_for_load["level"],
        },
        headers=admin_auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "rowClues" in data
    assert "colClues" in data
    assert "compared_matrix" in data
    # Saved progress matrix must not equal the solution on a fresh level
    assert data["matrix"] != level_for_load["matrix"]
    # compared_matrix is obfuscated (not a raw 2D list)
    assert isinstance(data["compared_matrix"], str)
