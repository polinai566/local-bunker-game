import pytest

from models import CharacterCard, Game, Player


def create_test_game(
    db_session,
    status="draft",
    code="OLD01",
):
    cards = []

    for index in range(1, 6):
        card = CharacterCard(
            label=f"Персонаж {index}",
            biology="Мужчина, 30 лет",
            profession="Врач",
            physical_health="Здоров",
            mental_health="Стабильное",
            character="Спокойный",
            baggage="Аптечка",
            hobby="Рыбалка",
            extra="Нет",
        )
        db_session.add(card)
        cards.append(card)

    db_session.flush()

    game = Game(
        code=code,
        apocalypse_text="Старый сценарий",
        num_players=3,
        end_threshold=1,
        status=status,
        current_round=0,
        current_phase="lobby",
        character_card_ids=[
            card.id for card in cards[:3]
        ],
        endings=[
            {
                "text": "Старая концовка",
                "must_include_card_ids": [],
                "must_exclude_card_ids": [],
            }
        ],
    )

    game.players.append(
        Player(
            name="Ведущий",
            is_host=True,
        )
    )

    db_session.add(game)
    db_session.commit()

    return game, cards


def update_payload(cards, code="NEW01"):
    return {
        "code": code,
        "apocalypse_text": "Обновлённый сценарий",
        "num_players": 3,
        "end_threshold": 1,
        "character_card_ids": [
            card.id for card in cards[:3]
        ],
        "endings": [
            {
                "text": "Основная концовка",
                "must_include_card_ids": [cards[0].id],
                "must_exclude_card_ids": [cards[2].id],
            },
            {
                "text": "Запасная концовка",
                "must_include_card_ids": [],
                "must_exclude_card_ids": [],
            },
        ],
        "action_cards": [
            {
                "title": "Обмен профессией",
                "description": "Обмен выбранной профессией.",
                "effect_type": "exchange_fixed_category",
                "category_key": "profession",
                "max_copies": 2,
                "require_same_visibility": True,
                "replacement_card_ids": [],
            },
            {
                "title": "Замена багажа",
                "description": "Замена значения багажа.",
                "effect_type": "replace_fixed_category",
                "category_key": "baggage",
                "max_copies": 1,
                "require_same_visibility": False,
                "replacement_card_ids": [cards[3].id],
            },
        ],
    }


def test_update_draft_game_persists_all_settings(
    admin_client,
    db_session,
):
    game, cards = create_test_game(db_session)

    response = admin_client.put(
        f"/api/games/{game.id}",
        json=update_payload(cards),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["code"] == "NEW01"
    assert result["apocalypse_text"] == "Обновлённый сценарий"
    assert result["num_players"] == 3
    assert result["character_card_ids"] == [
        card.id for card in cards[:3]
    ]

    assert len(result["endings"]) == 2

    assert len(result["action_cards"]) == 2

    exchange = result["action_cards"][0]

    assert exchange["effect_type"] == "exchange_fixed_category"
    assert exchange["category_key"] == "profession"
    assert exchange["max_copies"] == 2
    assert exchange["require_same_visibility"] is True

    replacement = result["action_cards"][1]

    assert replacement["effect_type"] == "replace_fixed_category"
    assert replacement["category_key"] == "baggage"
    assert replacement["replacement_card_ids"] == [
        cards[3].id
    ]


@pytest.mark.parametrize(
    "game_status",
    ["active", "finished"],
)
def test_update_rejects_non_draft_games(
    admin_client,
    db_session,
    game_status,
):
    game, cards = create_test_game(
        db_session,
        status=game_status,
    )

    response = admin_client.put(
        f"/api/games/{game.id}",
        json=update_payload(cards),
    )

    assert response.status_code == 409


def test_update_rejects_missing_replacement_card(
    admin_client,
    db_session,
):
    game, cards = create_test_game(db_session)

    payload = update_payload(cards)
    payload["action_cards"][1]["replacement_card_ids"] = [
        999999
    ]

    response = admin_client.put(
        f"/api/games/{game.id}",
        json=payload,
    )

    assert response.status_code == 422


def test_update_rejects_duplicate_game_code(
    admin_client,
    db_session,
):
    game, cards = create_test_game(db_session)

    existing_game = Game(
        code="TAKEN01",
        apocalypse_text="Другой сценарий",
        num_players=3,
        end_threshold=1,
        status="draft",
        current_phase="lobby",
        current_round=0,
        character_card_ids=[
            card.id for card in cards[:3]
        ],
        endings=[],
    )

    existing_game.players.append(
        Player(
            name="Ведущий",
            is_host=True,
        )
    )

    db_session.add(existing_game)
    db_session.commit()

    response = admin_client.put(
        f"/api/games/{game.id}",
        json=update_payload(cards, code="TAKEN01"),
    )

    assert response.status_code == 409


def test_update_game_not_found(admin_client):
    response = admin_client.put(
        "/api/games/999999",
        json={
            "code": "NEW01",
            "apocalypse_text": "Тест",
            "num_players": 3,
            "end_threshold": 1,
            "character_card_ids": [1, 2, 3],
            "endings": [
                {
                    "text": "Концовка",
                    "must_include_card_ids": [],
                    "must_exclude_card_ids": [],
                }
            ],
            "action_cards": [],
        },
    )

    assert response.status_code == 404


def test_update_game_requires_admin(client):
    response = client.put(
        "/api/games/1",
        json={
            "code": "NEW01",
            "apocalypse_text": "Тест",
            "num_players": 3,
            "end_threshold": 1,
            "character_card_ids": [1, 2, 3],
            "endings": [
                {
                    "text": "Концовка",
                    "must_include_card_ids": [],
                    "must_exclude_card_ids": [],
                }
            ],
            "action_cards": [],
        },
    )

    assert response.status_code == 401
