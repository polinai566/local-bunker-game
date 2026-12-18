import pytest

from pydantic import ValidationError

from schemas import GameCreate
from services.game_logic import _build_ending_text


def make_game_payload():
    return {
        "code": "TEST01",
        "apocalypse_text": "Тестовый апокалипсис",
        "num_players": 3,
        "end_threshold": 1,
        "character_card_ids": [1, 2, 3],
        "endings": [
            {
                "text": "Обычная концовка",
                "must_include_card_ids": [1],
                "must_exclude_card_ids": [],
            },
            {
                "text": "Дефолтная концовка",
                "must_include_card_ids": [],
                "must_exclude_card_ids": [],
            },
        ],
    }


def test_game_requires_at_least_three_players():
    payload = make_game_payload()
    payload["num_players"] = 2
    payload["character_card_ids"] = [1, 2]

    with pytest.raises(ValidationError):
        GameCreate.model_validate(payload)


def test_game_accepts_three_players():
    game = GameCreate.model_validate(make_game_payload())

    assert game.num_players == 3


def test_default_ending_must_be_last():
    payload = make_game_payload()
    payload["endings"].reverse()

    with pytest.raises(ValidationError):
        GameCreate.model_validate(payload)


def test_game_rejects_multiple_default_endings():
    payload = make_game_payload()
    payload["endings"].append({
        "text": "Ещё одна дефолтная",
        "must_include_card_ids": [],
        "must_exclude_card_ids": [],
    })

    with pytest.raises(ValidationError):
        GameCreate.model_validate(payload)


def test_specific_ending_has_priority_over_legacy_default():
    from types import SimpleNamespace

    game = SimpleNamespace(
        endings=[
            {
                "text": "Дефолтная",
                "must_include_card_ids": [],
                "must_exclude_card_ids": [],
            },
            {
                "text": "Особая концовка",
                "must_include_card_ids": [1],
                "must_exclude_card_ids": [],
            },
        ]
    )

    players = [
        SimpleNamespace(
            name="Анна",
            character_card_id=1,
            is_eliminated=False,
        )
    ]

    assert _build_ending_text(game, players) == "Особая концовка"


def test_default_ending_is_used_when_no_conditions_match():
    from types import SimpleNamespace

    game = SimpleNamespace(
        endings=[
            {
                "text": "Обычная",
                "must_include_card_ids": [2],
                "must_exclude_card_ids": [],
            },
            {
                "text": "Дефолтная",
                "must_include_card_ids": [],
                "must_exclude_card_ids": [],
            },
        ]
    )

    players = [
        SimpleNamespace(
            name="Анна",
            character_card_id=1,
            is_eliminated=False,
        )
    ]

    assert _build_ending_text(game, players) == "Дефолтная"
    