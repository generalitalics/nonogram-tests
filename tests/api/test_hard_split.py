"""Tests for hard level split into four medium 10x10 parts."""
import pytest

HARD_SPLIT_CROPS = (
    (0, 10, 0, 10),    # 1 top-left
    (0, 10, 10, 20),   # 2 top-right
    (10, 20, 0, 10),   # 3 bottom-left
    (10, 20, 10, 20),  # 4 bottom-right
)


def matrix_20x20() -> list:
    """20x20 matrix with distinct non-empty quadrants (TL has 1s, TR/BL have 1s, BR empty)."""
    m = [[0] * 20 for _ in range(20)]
    # Top-left: filled block
    for i in range(5):
        for j in range(5):
            m[i][j] = 1
    # Top-right
    for i in range(2):
        for j in range(12, 15):
            m[i][j] = 1
    # Bottom-left
    for i in range(12, 16):
        for j in range(3):
            m[i][j] = 1
    # Bottom-right left empty (blank part)
    return m


def crop_part(matrix: list, part_idx: int) -> list:
    row_start, row_end, col_start, col_end = HARD_SPLIT_CROPS[part_idx - 1]
    return [list(row[col_start:col_end]) for row in matrix[row_start:row_end]]


@pytest.fixture
def hard_level_for_split(api):
    """Create a 20x20 hard level; delete on teardown (children cascade)."""
    data = api.game.send(
        difficulty="hard",
        matrix=matrix_20x20(),
        label="split-test-hard",
        emoji="🧩",
    )
    info = {
        "difficulty": data["difficulty"],
        "level": data["levelNumber"],
        "matrix": data["matrix"],
    }
    yield info
    try:
        api.game.delete(info["difficulty"], info["level"])
    except Exception:
        pass


class TestHardSplit:
    def test_split_creates_one_hard_and_four_medium(
        self, http_client, admin_auth_headers, hard_level_for_split, api
    ):
        ordinal = hard_level_for_split["level"]

        # Count medium catalog before
        before_medium = http_client.get(
            "/levels?difficulty=medium",
            headers=admin_auth_headers,
        )
        before_medium.raise_for_status()
        medium_before_count = len(before_medium.json()["levels"])

        before_hard = http_client.get(
            "/levels?difficulty=hard",
            headers=admin_auth_headers,
        )
        before_hard.raise_for_status()
        hard_before_ids = {lvl["id"] for lvl in before_hard.json()["levels"]}

        resp = http_client.post(
            f"/levels/hard/{ordinal}/split",
            headers=admin_auth_headers,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["success"] is True
        assert data["created"] is True
        assert len(data["parts"]) == 4
        assert data["continue_part"] in (1, 2, 3, 4)

        parent_id = data["parent_level_id"]
        for part in data["parts"]:
            assert part["part"] in (1, 2, 3, 4)
            assert part["status"] in ("not_started", "blank", "in_progress", "completed")

        # Catalog must not show the four children
        after_medium = http_client.get(
            "/levels?difficulty=medium",
            headers=admin_auth_headers,
        )
        after_medium.raise_for_status()
        assert len(after_medium.json()["levels"]) == medium_before_count

        after_hard = http_client.get(
            "/levels?difficulty=hard",
            headers=admin_auth_headers,
        )
        after_hard.raise_for_status()
        hard_after_ids = {lvl["id"] for lvl in after_hard.json()["levels"]}
        assert parent_id in hard_after_ids
        assert hard_before_ids == hard_after_ids  # same hard catalog

        # Idempotent second call
        resp2 = http_client.post(
            f"/levels/hard/{ordinal}/split",
            headers=admin_auth_headers,
        )
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["created"] is False
        assert len(data2["parts"]) == 4
        assert data2["parent_level_id"] == parent_id

        # GET status without creating
        status = http_client.get(
            f"/levels/hard/{ordinal}/split",
            headers=admin_auth_headers,
        )
        assert status.status_code == 200
        status_data = status.json()
        assert status_data["exists"] is True
        assert len(status_data["parts"]) == 4

        # progress/load part=2 returns 10 clues
        load = api.progress.load("player1", "hard", ordinal)
        # need part in payload — use raw client
        load_part = http_client.post(
            "/progress/load",
            json={"difficulty": "hard", "level": ordinal, "part": 2},
            headers=admin_auth_headers,
        )
        assert load_part.status_code == 200, load_part.text
        part_data = load_part.json()
        assert part_data["part"] == 2
        assert len(part_data["rowClues"]) == 10
        assert len(part_data["colClues"]) == 10
        assert part_data["parent_level_id"] == parent_id

    def test_complete_all_parts_completes_parent(
        self, http_client, admin_auth_headers, hard_level_for_split
    ):
        ordinal = hard_level_for_split["level"]
        split = http_client.post(
            f"/levels/hard/{ordinal}/split",
            headers=admin_auth_headers,
        )
        assert split.status_code == 200
        parts = split.json()["parts"]

        parent_matrix = hard_level_for_split["matrix"]
        for part in parts:
            part_idx = part["part"]
            if part["status"] == "blank":
                continue
            load = http_client.post(
                "/progress/load",
                json={"difficulty": "hard", "level": ordinal, "part": part_idx},
                headers=admin_auth_headers,
            )
            assert load.status_code == 200
            # complete requires a saved grid that matches the part solution
            save = http_client.post(
                "/progress/save",
                json={
                    "difficulty": "hard",
                    "level": ordinal,
                    "part": part_idx,
                    "matrix": crop_part(parent_matrix, part_idx),
                    "reason": "manual",
                },
                headers=admin_auth_headers,
            )
            assert save.status_code == 200, save.text
            complete = http_client.get(
                f"/progress/complete?difficulty=hard&level={ordinal}&part={part_idx}",
                headers=admin_auth_headers,
            )
            assert complete.status_code == 200, complete.text

        # Parent hard should now be completed
        check = http_client.get(
            f"/progress/check?difficulty=hard&level={ordinal}",
            headers=admin_auth_headers,
        )
        assert check.status_code == 200
        assert check.json()["has_progress"] is True
        assert check.json()["status"] == "completed"

        # Level list shows hard as solved
        levels = http_client.get(
            "/levels?difficulty=hard",
            headers=admin_auth_headers,
        )
        levels.raise_for_status()
        hard_entry = next(
            (lvl for lvl in levels.json()["levels"] if lvl["number"] == ordinal),
            None,
        )
        assert hard_entry is not None
        assert hard_entry["solved"] is True
