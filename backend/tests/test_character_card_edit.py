from sqlalchemy import inspect, select, create_engine

from models import (
    ActionCardReplacementCard,
    CharacterCard,
    GameActionCard,
)
from migrations import run_sqlite_snapshot_migrations
from services.game_logic import get_player_category_value


def card_payload():
    return {
        "label": "Обновлённый персонаж",
        "biology": "Женщина, 35 лет",
        "profession": "Инженер",
        "physical_health": "Отличное",
        "mental_health": "Стабильное",
        "character": "Решительная",
        "baggage": "Набор инструментов",
        "hobby": "Альпинизм",
        "extra": "Знает несколько языков",
    }


def test_edit_preserves_old_card_in_existing_game(
    admin_client,
    db_session,
    make_game,
):
    game, host, players = make_game(
        phase="reveal",
        round_number=1,
    )

    owner = players[0]
    old_card = owner.character_card

    old_profession = old_card.profession
    old_label = old_card.label

    response = admin_client.put(
        f"/api/character-cards/{old_card.id}",
        json=card_payload(),
    )

    assert response.status_code == 200

    # Библиотека содержит новые данные.
    db_session.refresh(old_card)

    assert old_card.label == "Обновлённый персонаж"
    assert old_card.profession == "Инженер"

    # В партии остался старый снимок.
    assert owner.character_card_snapshot["label"] == old_label

    assert (
        owner.character_card_snapshot["profession"]
        == old_profession
    )

    assert get_player_category_value(
        owner,
        "profession",
    ) == old_profession

    # И игровой API показывает старое значение.
    state_response = admin_client.get(
        "/api/games/state",
        params={
            "code": game.code,
            "player_name": owner.name,
        },
    )

    assert state_response.status_code == 200

    assert (
        state_response.json()["character_card"]["profession"]
        == old_profession
    )


def test_edit_preserves_action_card_replacement_source(
    admin_client,
    db_session,
    make_game,
):
    game, host, players = make_game(
        phase="reveal",
        round_number=1,
    )

    source_card = players[2].character_card
    old_profession = source_card.profession

    definition = GameActionCard(
        game_id=game.id,
        title="Замена профессии",
        description="Заменяет профессию.",
        effect_type="replace_fixed_category",
        category_key="profession",
        max_copies=1,
    )

    db_session.add(definition)
    db_session.flush()

    source = ActionCardReplacementCard(
        game_action_card_id=definition.id,
        character_card_id=source_card.id,
    )

    db_session.add(source)
    db_session.commit()

    response = admin_client.put(
        f"/api/character-cards/{source_card.id}",
        json=card_payload(),
    )

    assert response.status_code == 200

    db_session.refresh(source)
    db_session.refresh(source_card)

    assert (
        source.character_card_snapshot["profession"]
        == old_profession
    )

    assert source_card.profession == "Инженер"


def test_assigning_cards_creates_snapshots(
    client,
    db_session,
    make_game,
):
    game, host, players = make_game(
        phase="apocalypse",
    )

    response = client.post(
        "/api/games/assign-characters",
        json={
            "code": game.code,
            "name": host.name,
        },
    )

    assert response.status_code == 204

    for player in players:
        db_session.refresh(player)

        assert player.character_card_snapshot is not None
        assert (
            player.character_card_snapshot["id"]
            == player.character_card_id
        )


def test_update_card_not_found(admin_client):
    response = admin_client.put(
        "/api/character-cards/999999",
        json=card_payload(),
    )

    assert response.status_code == 404


def test_update_card_requires_admin(client, make_game):
    response = client.put(
        "/api/character-cards/1",
        json=card_payload(),
    )

    assert response.status_code == 401


def test_sqlite_snapshot_migration_adds_missing_columns():
    engine = create_engine("sqlite://")

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE players (id INTEGER PRIMARY KEY)"
        )

        connection.exec_driver_sql(
            "CREATE TABLE action_card_replacement_cards "
            "(id INTEGER PRIMARY KEY)"
        )

    run_sqlite_snapshot_migrations(engine)

    inspector = inspect(engine)

    player_columns = {
        column["name"]
        for column in inspector.get_columns("players")
    }

    source_columns = {
        column["name"]
        for column in inspector.get_columns(
            "action_card_replacement_cards"
        )
    }

    assert "character_card_snapshot" in player_columns
    assert "character_card_snapshot" in source_columns

    engine.dispose()
