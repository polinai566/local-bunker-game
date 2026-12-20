def character_payload():
    return {
        "label": "Тестовый персонаж",
        "biology": "Мужчина, 30 лет",
        "profession": "Врач",
        "physical_health": "Здоров",
        "mental_health": "Стабильное",
        "character": "Спокойный",
        "baggage": "Аптечка",
        "hobby": "Рыбалка",
        "extra": "Нет",
    }


def test_admin_can_clear_all_card_libraries(admin_client):
    character_response = admin_client.post(
        "/api/character-cards",
        json=character_payload(),
    )

    action_response = admin_client.post(
        "/api/action-card-templates",
        json={
            "title": "Защита",
            "description": "Защищает владельца.",
            "effect_type": "protect_from_vote",
            "category_key": None,
        },
    )

    event_response = admin_client.post(
        "/api/event-card-templates",
        json={
            "title": "Событие",
            "description": "Описание события.",
        },
    )

    room_response = admin_client.post(
        "/api/room-card-templates",
        json={
            "title": "Помещение",
            "description": "Описание помещения.",
        },
    )

    assert character_response.status_code == 201
    assert action_response.status_code == 201
    assert event_response.status_code == 201
    assert room_response.status_code == 201

    response = admin_client.post(
        "/api/admin/clear-card-libraries"
    )

    assert response.status_code == 204

    assert admin_client.get(
        "/api/character-cards"
    ).json() == []

    assert admin_client.get(
        "/api/action-card-templates"
    ).json() == []

    assert admin_client.get(
        "/api/event-card-templates"
    ).json() == []

    assert admin_client.get(
        "/api/room-card-templates"
    ).json() == []


def test_clear_card_libraries_refuses_when_cards_are_used(
    admin_client,
    db_session,
    make_game,
):
    make_game()

    admin_client.post(
        "/api/event-card-templates",
        json={
            "title": "Событие",
            "description": "Описание события.",
        },
    )

    response = admin_client.post(
        "/api/admin/clear-card-libraries"
    )

    assert response.status_code == 409

    # Очистка не должна удалить даже остальные библиотеки.
    assert len(
        admin_client.get(
            "/api/character-cards"
        ).json()
    ) == 3

    assert len(
        admin_client.get(
            "/api/event-card-templates"
        ).json()
    ) == 1


def test_clear_card_libraries_requires_admin(client):
    response = client.post(
        "/api/admin/clear-card-libraries"
    )

    assert response.status_code == 401
