import pytest

from pydantic import ValidationError

from schemas import GameCreate, GameActionCardCreate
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

def test_action_card_bank_must_cover_all_players():
    payload = make_game_payload()

    payload["action_cards"] = [
        {
            "title": "Обмен категории",
            "description": "Обменять выбранную категорию.",
            "effect_type": "exchange_any_category",
            "max_copies": 1,
        },
        {
            "title": "Защита",
            "description": "Защищает от голосования.",
            "effect_type": "protect_from_vote",
            "max_copies": 1,
        },
    ]

    with pytest.raises(ValidationError):
        GameCreate.model_validate(payload)


def test_six_players_require_all_six_action_card_types():
    payload = make_game_payload()

    payload["num_players"] = 6
    payload["character_card_ids"] = [1, 2, 3, 4, 5, 6]

    payload["action_cards"] = [
        {
            "title": "Обмен категории",
            "description": "Обмен выбранной категории.",
            "effect_type": "exchange_any_category",
            "max_copies": 2,
        },
        {
            "title": "Обмен багажа",
            "description": "Обмен багажом.",
            "effect_type": "exchange_fixed_category",
            "category_key": "baggage",
            "max_copies": 1,
        },
        {
            "title": "Защита",
            "description": "Защищает от голосования.",
            "effect_type": "protect_from_vote",
            "max_copies": 1,
        },
        {
            "title": "Запрет голоса",
            "description": "Запрещает голосовать против владельца.",
            "effect_type": "block_vote_against_owner",
            "max_copies": 1,
        },
        {
            "title": "Раскрытие профессии",
            "description": "Заставляет раскрыть профессию.",
            "effect_type": "force_reveal_category",
            "category_key": "profession",
            "max_copies": 1,
        },
    ]

    with pytest.raises(ValidationError):
        GameCreate.model_validate(payload)


def test_replacement_card_pool_must_cover_max_copies():
    with pytest.raises(ValidationError):
        GameActionCardCreate.model_validate({
            "title": "Замена профессии",
            "description": "Заменяет профессию случайным значением.",
            "effect_type": "replace_fixed_category",
            "category_key": "profession",
            "max_copies": 3,
            "replacement_card_ids": [10, 11],
        })

def test_action_card_deck_requires_at_least_two_types():
    payload = make_game_payload()

    payload["action_cards"] = [
        {
            "title": "Обмен категории",
            "description": "Обмен выбранной категории.",
            "effect_type": "exchange_any_category",
            "max_copies": 3,
        },
    ]

    with pytest.raises(ValidationError):
        GameCreate.model_validate(payload)


def test_legacy_required_flag_is_ignored():
    card = GameActionCardCreate.model_validate({
        "title": "Обмен категории",
        "description": "Обмен выбранной категории.",
        "effect_type": "exchange_any_category",
        "max_copies": 1,
        "required": True,
    })

    assert not hasattr(card, "required")
