def event_payload():
    return {
        "title": "Нашествие мышей",
        "description": (
            "В бункере появились мыши. "
            "Участникам предстоит решить, "
            "как справиться с проблемой."
        ),
    }


def room_payload():
    return {
        "title": "Медицинский отсек",
        "description": (
            "В помещении находится медицинское "
            "оборудование."
        ),
    }


def test_event_template_crud(admin_client):
    response = admin_client.post(
        "/api/event-card-templates",
        json=event_payload(),
    )

    assert response.status_code == 201

    template_id = response.json()["id"]

    response = admin_client.get(
        "/api/event-card-templates"
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    updated = {
        **event_payload(),
        "title": "Грызуны в бункере",
    }

    response = admin_client.put(
        f"/api/event-card-templates/{template_id}",
        json=updated,
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Грызуны в бункере"

    response = admin_client.delete(
        f"/api/event-card-templates/{template_id}"
    )

    assert response.status_code == 204

    assert admin_client.get(
        "/api/event-card-templates"
    ).json() == []


def test_room_template_crud(admin_client):
    response = admin_client.post(
        "/api/room-card-templates",
        json=room_payload(),
    )

    assert response.status_code == 201

    template_id = response.json()["id"]

    response = admin_client.get(
        "/api/room-card-templates"
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    response = admin_client.put(
        f"/api/room-card-templates/{template_id}",
        json={
            **room_payload(),
            "title": "Лаборатория",
        },
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Лаборатория"

    response = admin_client.delete(
        f"/api/room-card-templates/{template_id}"
    )

    assert response.status_code == 204


def test_event_template_import_is_idempotent(admin_client):
    payload = {
        "format": "local-bunker-game.event-card-templates",
        "version": 1,
        "cards": [
            {
                "id": 9001,
                **event_payload(),
            }
        ],
    }

    first = admin_client.post(
        "/api/event-card-templates/import",
        json=payload,
    )

    assert first.status_code == 200
    assert first.json() == {
        "created": 1,
        "skipped": 0,
    }

    second = admin_client.post(
        "/api/event-card-templates/import",
        json=payload,
    )

    assert second.status_code == 200
    assert second.json() == {
        "created": 0,
        "skipped": 1,
    }


def test_room_template_import_is_idempotent(admin_client):
    payload = {
        "format": "local-bunker-game.room-card-templates",
        "version": 1,
        "cards": [
            {
                "id": 9002,
                **room_payload(),
            }
        ],
    }

    first = admin_client.post(
        "/api/room-card-templates/import",
        json=payload,
    )

    assert first.status_code == 200
    assert first.json()["created"] == 1

    second = admin_client.post(
        "/api/room-card-templates/import",
        json=payload,
    )

    assert second.status_code == 200
    assert second.json()["skipped"] == 1


def test_event_template_import_rejects_conflicting_id(
    admin_client,
):
    payload = {
        "format": "local-bunker-game.event-card-templates",
        "version": 1,
        "cards": [
            {
                "id": 9003,
                **event_payload(),
            }
        ],
    }

    first = admin_client.post(
        "/api/event-card-templates/import",
        json=payload,
    )

    assert first.status_code == 200

    conflicting = {
        "format": "local-bunker-game.event-card-templates",
        "version": 1,
        "cards": [
            {
                "id": 9003,
                "title": "Другое событие",
                "description": "Другое описание.",
            }
        ],
    }

    second = admin_client.post(
        "/api/event-card-templates/import",
        json=conflicting,
    )

    assert second.status_code == 409


def test_world_card_template_libraries_require_admin(client):
    event_response = client.get(
        "/api/event-card-templates"
    )

    room_response = client.get(
        "/api/room-card-templates"
    )

    assert event_response.status_code == 401
    assert room_response.status_code == 401
