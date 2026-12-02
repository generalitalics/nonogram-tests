"""API Client: encapsulates endpoints and request structure."""
from typing import Any, Dict, List, Optional
import httpx


class GameAPI:
    """Game/levels API operations."""

    def __init__(self, client: httpx.Client, auth_headers: Optional[Dict[str, str]] = None):
        self._client = client
        self._auth_headers = auth_headers or {}

    def send(
        self,
        difficulty: str,
        matrix: List[List[int]],
        label: str = "",
        emoji: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create or update level via POST /api/game/send."""
        payload = {
            "difficulty": difficulty,
            "matrix": matrix,
            "label": label,
            "emoji": emoji,
        }
        resp = self._client.post(
            "/api/game/send",
            json=payload,
            headers=self._auth_headers,
        )
        resp.raise_for_status()
        return resp.json()

    def delete(self, difficulty: str, level_number: int) -> None:
        """Delete level via DELETE /levels/{difficulty}/{level_number}."""
        resp = self._client.delete(
            f"/levels/{difficulty}/{level_number}",
            headers=self._auth_headers,
        )
        resp.raise_for_status()


class ProgressAPI:
    """Progress API operations."""

    def __init__(
        self,
        client: httpx.Client,
        auth_headers: Optional[Dict[str, str]] = None,
    ):
        self._client = client
        self._auth_headers = auth_headers or {}

    def load(
        self,
        username: str,
        difficulty: str,
        level: int,
    ) -> httpx.Response:
        """Load progress via POST /progress/load."""
        payload = {
            "difficulty": difficulty,
            "level": level,
        }
        return self._client.post(
            "/progress/load",
            json=payload,
            headers=self._auth_headers,
        )

    def save(
        self,
        username: str,
        level: int,
        difficulty: str,
        matrix: List[List[int]],
        reason: str = "manual",
    ) -> Dict[str, Any]:
        """Save progress via POST /progress/save."""
        payload = {
            "level": level,
            "difficulty": difficulty,
            "matrix": matrix,
            "reason": reason,
        }
        resp = self._client.post(
            "/progress/save",
            json=payload,
            headers=self._auth_headers,
        )
        resp.raise_for_status()
        return resp.json()


class NonogramAPI:
    """API facade aggregating game and progress operations."""

    def __init__(self, client: httpx.Client, auth_headers: Optional[Dict[str, str]] = None):
        headers = auth_headers or {}
        self.game = GameAPI(client, auth_headers=headers)
        self.progress = ProgressAPI(client, auth_headers=headers)
