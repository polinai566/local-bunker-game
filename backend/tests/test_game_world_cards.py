def _create_character_cards(admin_client):
    card_ids = []

    for index in range(3):
        response = admin_client.post(
            "/api/character-cards",
            json={
                "label": f"Тестовый персонаж {index + 1}",
                "biology": "30 лет",
                "profession": "Врач",
                "physical_health": "Здоров",
                "mental_health": "Стабильное",
                "character": "Спокойный",
                "baggage": "Аптечка",
                "hobby": "Чтение",
                "extra": "Нет",
            },
        )

        assert response.status_code == 201
        card_ids.append(response.json()["id"])

    return card_ids


def _game_payload(
    admin_client,
    code="WORLD01",
    event_cards=None,
    room_cards=None,
):
    return {
        "code": code,
        "apocalypse_text": "Тестовый апокалипсис",
        "num_players": 3,
        "end_threshold": 1,
        "character_card_ids": _create_character_cards(admin_client),
        "endings": [
            {"text": "Бункер продолжает существовать"}
        ],
        "action_cards": [],
        "event_cards": event_cards or [],
        "room_cards": room_cards or [],
    }


def test_game_keeps_world_card_snapshots_after_template_update(
    admin_client,
):
    event = admin_client.post(
        "/api/event-card-templates",
        json={
            "title": "Отключение электричества",
            "description": "Электричество в бункере отключилось.",
        },
    ).json()

    room = admin_client.post(
        "/api/room-card-templates",
        json={
            "title": "Медицинский отсек",
            "description": "В помещении находится аптечное оборудование.",
        },
    ).json()

    payload = _game_payload(
        admin_client,
        event_cards=[
            {
                "source_template_id": event["id"],
                "title": event["title"],
                "description": event["description"],
            }
        ],
        room_cards=[
            {
                "source_template_id": room["id"],
                "title": room["title"],
                "description": room["description"],
            }
        ],
    )

    created = admin_client.post(
        "/api/games",
        json=payload,
    )

    assert created.status_code == 201

    game = created.json()

    assert game["event_cards"][0]["title"] == "Отключение электричества"
    assert game["room_cards"][0]["title"] == "Медицинский отсек"

    # Меняем шаблоны в библиотеках.
    admin_client.put(
        f"/api/event-card-templates/{event['id']}",
        json={
            "title": "Новое событие",
            "description": "Новое описание события.",
        },
    )

    admin_client.put(
        f"/api/room-card-templates/{room['id']}",
        json={
            "title": "Новое помещение",
            "description": "Новое описание помещения.",
        },
    )

    # Содержимое уже созданной игры должно остаться прежним.
    loaded = admin_client.get("/api/games").json()
    saved_game = next(item for item in loaded if item["id"] == game["id"])

    assert saved_game["event_cards"][0]["title"] == "Отключение электричества"
    assert saved_game["event_cards"][0]["description"] == (
        "Электричество в бункере отключилось."
    )
    assert saved_game["room_cards"][0]["title"] == "Медицинский отсек"
    assert saved_game["room_cards"][0]["description"] == (
        "В помещении находится аптечное оборудование."
    )


def test_game_world_decks_can_be_updated_and_duplicated(admin_client):
    payload = _game_payload(
        admin_client,
        code="WORLD02",
        event_cards=[
            {
                "source_template_id": 101,
                "title": "Первое событие",
                "description": "Описание первого события.",
            }
        ],
        room_cards=[
            {
                "source_template_id": 201,
                "title": "Первое помещение",
                "description": "Описание первого помещения.",
            }
        ],
    )

    created = admin_client.post("/api/games", json=payload)

    assert created.status_code == 201
    game_id = created.json()["id"]

    # Обновляем обе колоды в черновике.
    payload["event_cards"] = [
        {
            "source_template_id": 102,
            "title": "Второе событие",
            "description": "Описание второго события.",
        }
    ]
    payload["room_cards"] = []

    updated = admin_client.put(
        f"/api/games/{game_id}",
        json=payload,
    )

    assert updated.status_code == 200
    assert len(updated.json()["event_cards"]) == 1
    assert updated.json()["event_cards"][0]["title"] == "Второе событие"
    assert updated.json()["room_cards"] == []

    # Копирование игры должно перенести текущие снимки колод.
    duplicated = admin_client.post(
        f"/api/games/{game_id}/duplicate",
        json={"code": "WORLD03"},
    )

    assert duplicated.status_code == 201
    assert duplicated.json()["event_cards"][0]["title"] == "Второе событие"
    assert duplicated.json()["event_cards"][0]["source_template_id"] == 102
    assert duplicated.json()["room_cards"] == []
