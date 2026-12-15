import time
from threading import Lock


PRESENCE_TIMEOUT_SECONDS = 10
_presence_lock = Lock()
_player_last_seen: dict[tuple[int, int], float] = {}


def _cleanup_expired_presence(now: float) -> None:
    expired_keys = [
        key
        for key, last_seen in _player_last_seen.items()
        if now - last_seen >= PRESENCE_TIMEOUT_SECONDS
    ]

    for key in expired_keys:
        del _player_last_seen[key]


def _get_online_player_ids(game_id: int) -> set[int]:
    now = time.monotonic()

    with _presence_lock:
        _cleanup_expired_presence(now)

        return {
            player_id
            for stored_game_id, player_id in _player_last_seen
            if stored_game_id == game_id
        }


def mark_player_online(game_id: int, player_id: int) -> None:
    now = time.monotonic()

    with _presence_lock:
        _cleanup_expired_presence(now)
        _player_last_seen[(game_id, player_id)] = now
