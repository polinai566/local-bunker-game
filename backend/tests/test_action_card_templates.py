def template_payload():
    return {
        "title": "Защита",
        "description": "Защищает владельца от голосования.",
        "effect_type": "protect_from_vote",
        "category_key": None,
    }


def test_template_crud(admin_client):
    response = admin_client.post(
        "/api/action-card-templates",
        json=template_payload(),
    )

    assert response.status_code == 201

    template = response.json()
    template_id = template["id"]

    assert template["title"] == "Защита"

    updated_payload = {
        **template_payload(),
        "title": "Полная защита",
        "description": "Обновлённое описание.",
    }

    update_response = admin_client.put(
        f"/api/action-card-templates/{template_id}",
        json=updated_payload,
    )

    assert update_response.status_code == 200
    assert update_response.json()["title"] == "Полная защита"

    list_response = admin_client.get(
        "/api/action-card-templates"
    )

    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    delete_response = admin_client.delete(
        f"/api/action-card-templates/{template_id}"
    )

    assert delete_response.status_code == 204

    assert admin_client.get(
        "/api/action-card-templates"
    ).json() == []


def test_template_import_is_idempotent(admin_client):
    payload = {
        "format": "local-bunker-game.action-card-templates",
        "version": 1,
        "templates": [
            {
                "id": 9001,
                **template_payload(),
            }
        ],
    }

    first_response = admin_client.post(
        "/api/action-card-templates/import",
        json=payload,
    )

    assert first_response.status_code == 200
    assert first_response.json() == {
        "created": 1,
        "skipped": 0,
    }

    second_response = admin_client.post(
        "/api/action-card-templates/import",
        json=payload,
    )

    assert second_response.status_code == 200
    assert second_response.json() == {
        "created": 0,
        "skipped": 1,
    }


def test_template_import_rejects_conflicting_id(admin_client):
    payload = {
        "format": "local-bunker-game.action-card-templates",
        "version": 1,
        "templates": [
            {
                "id": 9002,
                **template_payload(),
            }
        ],
    }

    first_response = admin_client.post(
        "/api/action-card-templates/import",
        json=payload,
    )

    assert first_response.status_code == 200

    conflicting_payload = {
        **template_payload(),
        "title": "Другое название",
    }

    second_response = admin_client.post(
        "/api/action-card-templates/import",
        json={
            "format": "local-bunker-game.action-card-templates",
            "version": 1,
            "templates": [
                {
                    "id": 9002,
                    **conflicting_payload,
                }
            ],
        },
    )

    assert second_response.status_code == 409


def test_template_requires_category_for_fixed_effect(admin_client):
    response = admin_client.post(
        "/api/action-card-templates",
        json={
            "title": "Обмен профессии",
            "description": "Обмен профессией.",
            "effect_type": "exchange_fixed_category",
            "category_key": None,
        },
    )

    assert response.status_code == 422


def test_template_endpoints_require_admin(client):
    response = client.get("/api/action-card-templates")

    assert response.status_code == 401
