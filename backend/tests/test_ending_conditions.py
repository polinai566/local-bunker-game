from types import SimpleNamespace

import pytest

from pydantic import ValidationError

from schemas import GameCreate
from services.ending_conditions import (
    evaluate_ending_condition,
    validate_ending_condition,
)
from services.game_logic import (
    _build_ending_text,
    get_player_category_value,
)


def make_player(
    player_id,
    name,
    eliminated=False,
    **category_values,
):
    categories = {
        "biology": "Женщина, 35 лет",
        "profession": "Инженер",
        "physical_health": "Здоров",
        "mental_health": "Стабильное",
        "character": "Спокойный",
        "baggage": "Нет",
        "hobby": "Чтение",
        "extra": "Нет",
    }

    categories.update(category_values)

    return SimpleNamespace(
        id=player_id,
        name=name,
        character_card_id=player_id,
        is_eliminated=eliminated,
        character_card_snapshot={
            "id": player_id,
            "label": name,
            **categories,
        },
        character_overrides=[],
    )


def make_game(condition):
    return SimpleNamespace(
        endings=[
            {
                "text": "Особая концовка",
                "must_include_card_ids": [],
                "must_exclude_card_ids": [],
                "condition": condition,
            },
            {
                "text": "Дефолтная концовка",
                "must_include_card_ids": [],
                "must_exclude_card_ids": [],
                "condition": None,
            },
        ]
    )


def test_two_different_survivors_can_satisfy_related_conditions():
    """
    Один выживший должен иметь аптечку,
    другой — профессию врача.
    """

    condition = {
        "op": "exists",
        "var": "item_owner",
        "where": {
            "op": "and",
            "conditions": [
                {
                    "op": "category",
                    "player": "item_owner",
                    "category_key": "baggage",
                    "comparison": "contains",
                    "value": "Аптечка",
                },
                {
                    "op": "exists",
                    "var": "doctor",
                    "different_from": "item_owner",
                    "where": {
                        "op": "category",
                        "player": "doctor",
                        "category_key": "profession",
                        "comparison": "contains",
                        "value": "врач",
                    },
                },
            ],
        },
    }

    players = [
        make_player(
            1,
            "Анна",
            baggage="Аптечка",
        ),
        make_player(
            2,
            "Борис",
            profession="Врач",
        ),
        make_player(
            3,
            "Вера",
            profession="Учитель",
        ),
    ]

    result = _build_ending_text(
        make_game(condition),
        players,
    )

    assert result == "Особая концовка"


def test_related_conditions_require_different_players():
    """
    Один персонаж не может одновременно
    выступать двумя разными участниками условия.
    """

    condition = {
        "op": "exists",
        "var": "first",
        "where": {
            "op": "and",
            "conditions": [
                {
                    "op": "category",
                    "player": "first",
                    "category_key": "baggage",
                    "comparison": "contains",
                    "value": "Аптечка",
                },
                {
                    "op": "exists",
                    "var": "second",
                    "different_from": "first",
                    "where": {
                        "op": "category",
                        "player": "second",
                        "category_key": "profession",
                        "comparison": "contains",
                        "value": "Врач",
                    },
                },
            ],
        },
    }

    players = [
        make_player(
            1,
            "Анна",
            baggage="Аптечка",
            profession="Врач",
        ),
    ]

    result = _build_ending_text(
        make_game(condition),
        players,
    )

    assert result == "Дефолтная концовка"


def test_eliminated_players_are_not_used_in_conditions():
    condition = {
        "op": "exists",
        "var": "p",
        "where": {
            "op": "category",
            "player": "p",
            "category_key": "profession",
            "comparison": "equals",
            "value": "Врач",
        },
    }

    players = [
        make_player(
            1,
            "Анна",
            profession="Инженер",
        ),
        make_player(
            2,
            "Борис",
            eliminated=True,
            profession="Врач",
        ),
    ]

    result = _build_ending_text(
        make_game(condition),
        players,
    )

    assert result == "Дефолтная концовка"


def test_action_card_overrides_are_used_in_conditions():
    player = make_player(
        1,
        "Анна",
        profession="Инженер",
    )

    # Имитируем изменение профессии картой действия.
    player.character_overrides.append(
        SimpleNamespace(
            category_key="profession",
            value="Врач",
        )
    )

    condition = {
        "op": "exists",
        "var": "p",
        "where": {
            "op": "category",
            "player": "p",
            "category_key": "profession",
            "comparison": "equals",
            "value": "Врач",
        },
    }

    result = _build_ending_text(
        make_game(condition),
        [player],
    )

    assert result == "Особая концовка"


def test_count_condition_checks_number_of_players():
    condition = {
        "op": "count",
        "var": "p",
        "where": {
            "op": "category",
            "player": "p",
            "category_key": "biology",
            "comparison": "contains",
            "value": "женщина",
        },
        "comparison": "gte",
        "value": 2,
    }

    players = [
        make_player(1, "Анна"),
        make_player(2, "Вера"),
        make_player(
            3,
            "Борис",
            biology="Мужчина, 40 лет",
        ),
    ]

    result = _build_ending_text(
        make_game(condition),
        players,
    )

    assert result == "Особая концовка"


def test_numeric_age_and_different_gender_conditions():
    """
    Проверяем наличие двух разных выживших:
    женщины и мужчины репродуктивного возраста.

    Для примера пока используем интервал 18–45 лет.
    """

    def age_condition(variable, gender):
        return {
            "op": "and",
            "conditions": [
                {
                    "op": "category",
                    "player": variable,
                    "category_key": "biology",
                    "comparison": "contains",
                    "value": gender,
                },
                {
                    "op": "category",
                    "player": variable,
                    "category_key": "biology",
                    "comparison": "number_gte",
                    "value": 18,
                },
                {
                    "op": "category",
                    "player": variable,
                    "category_key": "biology",
                    "comparison": "number_lte",
                    "value": 45,
                },
            ],
        }

    condition = {
        "op": "exists",
        "var": "woman",
        "where": {
            "op": "and",
            "conditions": [
                age_condition("woman", "Женщина"),
                {
                    "op": "exists",
                    "var": "man",
                    "different_from": "woman",
                    "where": age_condition(
                        "man",
                        "Мужчина",
                    ),
                },
            ],
        },
    }

    players = [
        make_player(
            1,
            "Анна",
            biology="Женщина, 35 лет",
        ),
        make_player(
            2,
            "Борис",
            biology="Мужчина, 40 лет",
        ),
    ]

    assert evaluate_ending_condition(
        condition,
        players,
        get_player_category_value,
    ) is True


def test_category_condition_supports_not_and_empty():
    players = [
        make_player(
            1,
            "Анна",
            baggage="",
        )
    ]

    condition = {
        "op": "exists",
        "var": "p",
        "where": {
            "op": "and",
            "conditions": [
                {
                    "op": "category",
                    "player": "p",
                    "category_key": "baggage",
                    "comparison": "is_empty",
                },
                {
                    "op": "not",
                    "condition": {
                        "op": "category",
                        "player": "p",
                        "category_key": "profession",
                        "comparison": "equals",
                        "value": "Врач",
                    },
                },
            ],
        },
    }

    assert evaluate_ending_condition(
        condition,
        players,
        get_player_category_value,
    ) is True


@pytest.mark.parametrize(
    "condition",
    [
        {
            "op": "unknown",
        },
        {
            "op": "exists",
            "var": "p",
            "where": {
                "op": "category",
                "player": "unknown",
                "category_key": "profession",
                "comparison": "equals",
                "value": "Врач",
            },
        },
        {
            "op": "exists",
            "var": "p",
            "where": {
                "op": "category",
                "player": "p",
                "category_key": "unknown",
                "comparison": "equals",
                "value": "Врач",
            },
        },
        {
            "op": "exists",
            "var": "p",
            "where": {
                "op": "exists",
                "var": "q",
                "different_from": "unknown",
                "where": {
                    "op": "category",
                    "player": "q",
                    "category_key": "profession",
                    "comparison": "equals",
                    "value": "Врач",
                },
            },
        },
    ],
)
def test_invalid_conditions_are_rejected(condition):
    with pytest.raises(ValueError):
        validate_ending_condition(condition)


def test_game_schema_accepts_logical_ending():
    payload = {
        "code": "TEST01",
        "apocalypse_text": "Тестовый апокалипсис",
        "num_players": 3,
        "end_threshold": 1,
        "character_card_ids": [1, 2, 3],
        "endings": [
            {
                "text": "Особая концовка",
                "condition": {
                    "op": "exists",
                    "var": "p",
                    "where": {
                        "op": "category",
                        "player": "p",
                        "category_key": "profession",
                        "comparison": "equals",
                        "value": "Врач",
                    },
                },
            },
            {
                "text": "Дефолтная концовка",
            },
        ],
    }

    game = GameCreate.model_validate(payload)

    assert game.endings[0].condition is not None
    assert game.endings[1].condition is None


def test_game_schema_rejects_default_before_logical_endings():
    payload = {
        "code": "TEST01",
        "apocalypse_text": "Тестовый апокалипсис",
        "num_players": 3,
        "end_threshold": 1,
        "character_card_ids": [1, 2, 3],
        "endings": [
            {
                "text": "Дефолтная концовка",
            },
            {
                "text": "Особая концовка",
                "condition": {
                    "op": "exists",
                    "var": "p",
                    "where": {
                        "op": "category",
                        "player": "p",
                        "category_key": "profession",
                        "comparison": "equals",
                        "value": "Врач",
                    },
                },
            },
        ],
    }

    with pytest.raises(ValidationError):
        GameCreate.model_validate(payload)

def test_game_schema_rejects_malformed_ending_condition():
    payload = {
        "code": "TEST01",
        "apocalypse_text": "Тестовый апокалипсис",
        "num_players": 3,
        "end_threshold": 1,
        "character_card_ids": [1, 2, 3],
        "endings": [
            {
                "text": "Некорректная концовка",
                "condition": {
                    "op": "unknown",
                },
            },
            {
                "text": "Дефолтная концовка",
            },
        ],
    }

    with pytest.raises(ValidationError):
        GameCreate.model_validate(payload)

def test_world_card_condition_matches_opened_event():
    condition = {
        "op": "world_card",
        "card_type": "event",
        "card_title": "Отключение электричества",
        "opened": True,
    }

    opened_cards = [
        SimpleNamespace(
            card_type="event",
            title="Отключение электричества",
        )
    ]

    assert evaluate_ending_condition(
        condition,
        [],
        get_player_category_value,
        opened_cards,
    ) is True


def test_world_card_condition_fails_when_card_was_not_opened():
    condition = {
        "op": "world_card",
        "card_type": "room",
        "card_title": "Медицинский отсек",
        "opened": True,
    }

    opened_cards = []

    assert evaluate_ending_condition(
        condition,
        [],
        get_player_category_value,
        opened_cards,
    ) is False


def test_world_card_condition_can_require_card_not_to_be_opened():
    condition = {
        "op": "world_card",
        "card_type": "event",
        "card_title": "Пожар",
        "opened": False,
    }

    opened_cards = []

    assert evaluate_ending_condition(
        condition,
        [],
        get_player_category_value,
        opened_cards,
    ) is True


def test_world_card_condition_works_inside_and():
    condition = {
        "op": "and",
        "conditions": [
            {
                "op": "world_card",
                "card_type": "event",
                "card_title": "Пожар",
                "opened": True,
            },
            {
                "op": "world_card",
                "card_type": "room",
                "card_title": "Медицинский отсек",
                "opened": True,
            },
        ],
    }

    opened_cards = [
        SimpleNamespace(
            card_type="event",
            title="Пожар",
        ),
        SimpleNamespace(
            card_type="room",
            title="Медицинский отсек",
        ),
    ]

    assert evaluate_ending_condition(
        condition,
        [],
        get_player_category_value,
        opened_cards,
    ) is True


def test_ending_text_uses_opened_world_cards():
    condition = {
        "op": "world_card",
        "card_type": "event",
        "card_title": "Пожар",
        "opened": True,
    }

    opened_cards = [
        SimpleNamespace(
            card_type="event",
            title="Пожар",
        )
    ]

    result = _build_ending_text(
        make_game(condition),
        [],
        opened_cards,
    )

    assert result == "Особая концовка"


def test_game_schema_accepts_world_card_condition():
    payload = {
        "code": "TEST01",
        "apocalypse_text": "Тестовый апокалипсис",
        "num_players": 3,
        "end_threshold": 1,
        "character_card_ids": [1, 2, 3],

        "event_cards": [
            {
                "title": "Пожар",
                "description": "В бункере начался пожар.",
            }
        ],

        "endings": [
            {
                "text": "Особая концовка",
                "condition": {
                    "op": "world_card",
                    "card_type": "event",
                    "card_title": "Пожар",
                    "opened": True,
                },
            },
            {
                "text": "Дефолтная концовка",
            },
        ],
    }

    game = GameCreate.model_validate(payload)

    assert game.endings[0].condition["op"] == "world_card"


def test_game_schema_rejects_missing_world_card_reference():
    payload = {
        "code": "TEST01",
        "apocalypse_text": "Тестовый апокалипсис",
        "num_players": 3,
        "end_threshold": 1,
        "character_card_ids": [1, 2, 3],

        "event_cards": [],

        "endings": [
            {
                "text": "Особая концовка",
                "condition": {
                    "op": "world_card",
                    "card_type": "event",
                    "card_title": "Несуществующее событие",
                    "opened": True,
                },
            },
            {
                "text": "Дефолтная концовка",
            },
        ],
    }

    with pytest.raises(ValidationError):
        GameCreate.model_validate(payload)
