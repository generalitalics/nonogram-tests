"""Progress check / complete / reload / difficulty-complete / ownership."""
import httpx
import pytest

from tests.helpers.auth import create_user
from tests.helpers.test_data import matrix_empty, matrix_sample


def test_check_complete_reload_roundtrip(
    http_client: httpx.Client,
    admin_auth_headers: dict,
    level_for_load: dict,
):
    difficulty = level_for_load["difficulty"]
    level = level_for_load["level"]

    check_before = http_client.get(
        f"/progress/check?difficulty={difficulty}&level={level}",
        headers=admin_auth_headers,
    )
    assert check_before.status_code == 200
    before = check_before.json()
    assert before.get("success") is True
    # Fresh level: no completed progress yet (may still report has_progress false)
    assert before.get("status") != "completed"

    # complete requires a saved grid that matches the solution
    save = http_client.post(
        "/progress/save",
        json={
            "difficulty": difficulty,
            "level": level,
            "matrix": level_for_load["matrix"],
            "reason": "manual",
        },
        headers=admin_auth_headers,
    )
    assert save.status_code == 200, save.text

    complete = http_client.get(
        f"/progress/complete?difficulty={difficulty}&level={level}",
        headers=admin_auth_headers,
    )
    assert complete.status_code == 200, complete.text
    assert complete.json().get("success") is True

    check_after = http_client.get(
        f"/progress/check?difficulty={difficulty}&level={level}",
        headers=admin_auth_headers,
    )
    assert check_after.status_code == 200
    assert check_after.json()["status"] == "completed"
    assert check_after.json()["has_progress"] is True

    reload = http_client.get(
        f"/progress/reload?difficulty={difficulty}&level={level}",
        headers=admin_auth_headers,
    )
    assert reload.status_code == 200, reload.text
    assert reload.json().get("success") is True

    check_reloaded = http_client.get(
        f"/progress/check?difficulty={difficulty}&level={level}",
        headers=admin_auth_headers,
    )
    assert check_reloaded.status_code == 200
    assert check_reloaded.json()["status"] != "completed"


def test_progress_check_rejects_username_spoof(
    http_client: httpx.Client,
    admin_auth_headers: dict,
    level_for_load: dict,
):
    resp = http_client.get(
        f"/progress/check?difficulty={level_for_load['difficulty']}"
        f"&level={level_for_load['level']}&username=someone_else",
        headers=admin_auth_headers,
    )
    assert resp.status_code == 403


def test_get_progress_rejects_user_id_spoof(
    http_client: httpx.Client,
    admin_auth_headers: dict,
):
    me = http_client.get("/auth/me", headers=admin_auth_headers)
    me.raise_for_status()
    my_id = me.json()["user"]["id"]
    other_id = my_id + 99999

    resp = http_client.get(
        f"/progress?user_id={other_id}",
        headers=admin_auth_headers,
    )
    assert resp.status_code == 403


def test_get_progress_for_self(
    http_client: httpx.Client,
    admin_auth_headers: dict,
    level_for_load: dict,
    api,
):
    api.progress.save(
        username="player1",
        level=level_for_load["level"],
        difficulty=level_for_load["difficulty"],
        matrix=matrix_sample(),
        reason="manual",
    )
    me = http_client.get("/auth/me", headers=admin_auth_headers).json()["user"]
    resp = http_client.get(
        f"/progress?user_id={me['id']}"
        f"&difficulty={level_for_load['difficulty']}"
        f"&level={level_for_load['level']}",
        headers=admin_auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("success") is True


def test_difficulty_complete_requires_auth_and_validates(
    http_client: httpx.Client, admin_auth_headers: dict
):
    assert (
        http_client.post(
            "/progress/difficulty-complete?difficulty=easy"
        ).status_code
        == 401
    )

    bad = http_client.post(
        "/progress/difficulty-complete?difficulty=nightmare",
        headers=admin_auth_headers,
    )
    assert bad.status_code == 400

    ok = http_client.post(
        "/progress/difficulty-complete?difficulty=easy",
        headers=admin_auth_headers,
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data.get("success") is True
    assert data.get("difficulty") == "easy"
    assert data.get("username")


def test_user_cannot_complete_another_users_progress_via_spoof(
    http_client: httpx.Client,
    admin_auth_headers: dict,
    level_for_load: dict,
):
    _name, _pw, headers = create_user(http_client, admin_auth_headers)

    resp = http_client.get(
        f"/progress/complete?difficulty={level_for_load['difficulty']}"
        f"&level={level_for_load['level']}&username=player1",
        headers=headers,
    )
    assert resp.status_code == 403


def test_progress_alias_post_progress_works(
    http_client: httpx.Client,
    admin_auth_headers: dict,
    level_for_load: dict,
):
    """POST /progress is an alias of /progress/save."""
    matrix = matrix_empty(7, 7)
    resp = http_client.post(
        "/progress",
        json={
            "level": level_for_load["level"],
            "difficulty": level_for_load["difficulty"],
            "matrix": matrix,
            "reason": "manual",
        },
        headers=admin_auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json().get("success") is True


def test_invalid_part_rejected_on_check(
    http_client: httpx.Client,
    admin_auth_headers: dict,
    level_for_load: dict,
):
    resp = http_client.get(
        f"/progress/check?difficulty={level_for_load['difficulty']}"
        f"&level={level_for_load['level']}&part=9",
        headers=admin_auth_headers,
    )
    assert resp.status_code == 400
    assert "part" in str(resp.json().get("detail", "")).lower()
