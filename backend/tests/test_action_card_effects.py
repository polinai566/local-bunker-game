from sqlalchemy import select

from models import (
    ActionCardEffect,
    ActionCardInstance,
    ActionCardReplacementCard,
    CharacterCard,
    GameActionCard,
)
from services.game_logic import get_player_category_value


def create_action_card(
    db,
    game,
    owner,
    effect_type,
    category_key=None,
    require_same_visibility=False,
    replacement_card_ids=None,
):
    definition = GameActionCard(
        game_id=game.id,
        title=f"Тестовая карта {effect_type}",
        description="Тестовый эффект",
        effect_type=effect_type,
        category_key=category_key,
        max_copies=1,
        require_same_visibility=require_same_visibility,
        replacement_cards=[
            ActionCardReplacementCard(
                character_card_id=card_id,
            )
            for card_id in (replacement_card_ids or [])
        ],
    )

    db.add(definition)
    db.flush()

    instance = ActionCardInstance(
        game_id=game.id,
        definition_id=definition.id,
        owner_player_id=owner.id,
        is_used=False,
    )

    db.add(instance)
    db.commit()
    db.refresh(instance)

    return instance


def activate(client, owner, instance, **payload):
    return client.post(
        "/api/action-cards/activate",
        json={
            "code": "TEST01",
            "name": owner.name,
            "action_card_instance_id": instance.id,
            **payload,
        },
    )


def test_action_cards_are_locked_until_round_two(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="character_intro",
        round_number=0,
    )

    owner, target = players[:2]

    instance = create_action_card(
        db_session,
        game,
        owner,
        "exchange_any_category",
    )

    payload = {
        "target_player_id": target.id,
        "category_key": "profession",
    }

    # Карты нельзя использовать до завершения первого раунда.
    first_round_phases = [
        ("character_intro", 0),
        ("reveal", 1),
        ("voting", 1),
    ]

    for phase, round_number in first_round_phases:
        game.current_phase = phase
        game.current_round = round_number
        db_session.commit()

        response = activate(
            client,
            owner,
            instance,
            **payload,
        )

        assert response.status_code == 409
        assert instance.is_used is False

    # После завершения первого раунда использование разрешено.
    game.current_phase = "reveal"
    game.current_round = 2
    db_session.commit()

    response = activate(
        client,
        owner,
        instance,
        **payload,
    )

    assert response.status_code == 204
    assert instance.is_used is True


def test_any_exchange_swaps_category_values(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal",
        round_number=2,
    )

    owner, target = players[:2]

    owner.character_card.profession = "Врач"
    target.character_card.profession = "Учитель"

    db_session.commit()

    instance = create_action_card(
        db_session,
        game,
        owner,
        "exchange_any_category",
    )

    response = activate(
        client,
        owner,
        instance,
        target_player_id=target.id,
        category_key="profession",
    )

    assert response.status_code == 204

    assert get_player_category_value(
        owner,
        "profession",
    ) == "Учитель"

    assert get_player_category_value(
        target,
        "profession",
    ) == "Врач"

    assert instance.is_used is True


def test_any_exchange_cannot_exchange_biology(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal", round_number=2
    )

    instance = create_action_card(
        db_session,
        game,
        players[0],
        "exchange_any_category",
    )

    response = activate(
        client,
        players[0],
        instance,
        target_player_id=players[1].id,
        category_key="biology",
    )

    assert response.status_code == 422
    assert instance.is_used is False


def test_any_exchange_requires_same_visibility(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal", round_number=2
    )

    owner, target = players[:2]

    owner.revealed_indices = [1]
    target.revealed_indices = []

    db_session.commit()

    instance = create_action_card(
        db_session,
        game,
        owner,
        "exchange_any_category",
    )

    response = activate(
        client,
        owner,
        instance,
        target_player_id=target.id,
        category_key="profession",
    )

    assert response.status_code == 409
    assert instance.is_used is False


def test_fixed_exchange_can_require_same_visibility(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal", round_number=2
    )

    owner, target = players[:2]

    owner.revealed_indices = [5]
    target.revealed_indices = []

    db_session.commit()

    instance = create_action_card(
        db_session,
        game,
        owner,
        "exchange_fixed_category",
        category_key="baggage",
        require_same_visibility=True,
    )

    response = activate(
        client,
        owner,
        instance,
        target_player_id=target.id,
    )

    assert response.status_code == 409
    assert instance.is_used is False


def test_protection_blocks_votes_against_owner(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal",
        round_number=2,
    )

    owner, voter = players[:2]

    instance = create_action_card(
        db_session,
        game,
        owner,
        "protect_from_vote",
    )

    response = activate(
        client,
        owner,
        instance,
    )

    assert response.status_code == 204

    game.current_phase = "voting"
    db_session.commit()

    response = client.post(
        "/api/games/vote",
        json={
            "code": "TEST01",
            "name": voter.name,
            "target_player_id": owner.id,
        },
    )

    assert response.status_code == 409


def test_protection_cannot_be_activated_during_character_intro(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="character_intro",
        round_number=0,
    )

    owner = players[0]

    instance = create_action_card(
        db_session,
        game,
        owner,
        "protect_from_vote",
    )

    response = activate(
        client,
        owner,
        instance,
    )

    assert response.status_code == 409
    assert instance.is_used is False

    effect = db_session.scalar(
        select(ActionCardEffect).where(
            ActionCardEffect.action_card_instance_id == instance.id
        )
    )

    # Эффект не должен создаваться до второго раунда.
    assert effect is None


def test_protection_cannot_be_activated_after_voting_starts(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="voting",
        round_number=2
    )

    instance = create_action_card(
        db_session,
        game,
        players[0],
        "protect_from_vote",
    )

    response = activate(
        client,
        players[0],
        instance,
    )

    assert response.status_code == 409
    assert instance.is_used is False


def test_block_vote_against_owner_only_blocks_selected_target(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal", round_number=2
    )

    owner, blocked_player, another_player = players

    instance = create_action_card(
        db_session,
        game,
        owner,
        "block_vote_against_owner",
    )

    response = activate(
        client,
        owner,
        instance,
        target_player_id=blocked_player.id,
    )

    assert response.status_code == 204

    game.current_phase = "voting"
    db_session.commit()

    blocked_vote = client.post(
        "/api/games/vote",
        json={
            "code": "TEST01",
            "name": blocked_player.name,
            "target_player_id": owner.id,
        },
    )

    assert blocked_vote.status_code == 409

    allowed_vote = client.post(
        "/api/games/vote",
        json={
            "code": "TEST01",
            "name": blocked_player.name,
            "target_player_id": another_player.id,
        },
    )

    assert allowed_vote.status_code == 204


def test_forced_reveal_must_be_used_in_next_round(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal",
        round_number=2,
    )

    owner, target = players[:2]

    instance = create_action_card(
        db_session,
        game,
        owner,
        "force_reveal_category",
        category_key="profession",
    )

    response = activate(
        client,
        owner,
        instance,
        target_player_id=target.id,
    )

    assert response.status_code == 204

    effect = db_session.scalar(
        select(ActionCardEffect).where(
            ActionCardEffect.action_card_instance_id == instance.id
        )
    )

    assert effect.due_round == 3

    # Переходим к следующему раунду.
    game.current_round = 3
    db_session.commit()

    wrong_category = client.post(
        "/api/games/reveal-category",
        json={
            "code": "TEST01",
            "name": target.name,
            "category_key": "baggage",
        },
    )

    assert wrong_category.status_code == 409

    required_category = client.post(
        "/api/games/reveal-category",
        json={
            "code": "TEST01",
            "name": target.name,
            "category_key": "profession",
        },
    )

    assert required_category.status_code == 204

    assert effect.is_resolved is True
    assert effect.is_active is False


def test_forced_reveal_cannot_be_activated_during_character_intro(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="character_intro",
        round_number=0,
    )

    owner, target = players[:2]

    instance = create_action_card(
        db_session,
        game,
        owner,
        "force_reveal_category",
        category_key="profession",
    )

    response = activate(
        client,
        owner,
        instance,
        target_player_id=target.id,
    )

    assert response.status_code == 409
    assert instance.is_used is False

    effect = db_session.scalar(
        select(ActionCardEffect).where(
            ActionCardEffect.action_card_instance_id == instance.id
        )
    )

    # Эффект не должен создаваться до второго раунда.
    assert effect is None


def test_same_player_cannot_be_targeted_by_forced_reveal_twice(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal",
        round_number=2,
    )

    first_instance = create_action_card(
        db_session,
        game,
        players[0],
        "force_reveal_category",
        category_key="profession",
    )

    first_response = activate(
        client,
        players[0],
        first_instance,
        target_player_id=players[1].id,
    )

    assert first_response.status_code == 204

    second_instance = create_action_card(
        db_session,
        game,
        players[2],
        "force_reveal_category",
        category_key="baggage",
    )

    second_response = activate(
        client,
        players[2],
        second_instance,
        target_player_id=players[1].id,
    )

    assert second_response.status_code == 409
    assert second_instance.is_used is False


def test_replace_category_uses_extra_character_card(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal", round_number=2
    )

    owner = players[0]
    owner.character_card.profession = "Врач"

    source_card = CharacterCard(
        label="Карточка для замены",
        biology="Женщина, 40 лет",
        profession="Повар",
        physical_health="Здоров",
        mental_health="Стабильное",
        character="Решительный",
        baggage="Набор инструментов",
        hobby="Садоводство",
        extra="Нет",
    )

    db_session.add(source_card)
    db_session.commit()

    instance = create_action_card(
        db_session,
        game,
        owner,
        "replace_fixed_category",
        category_key="profession",
        replacement_card_ids=[source_card.id],
    )

    response = activate(
        client,
        owner,
        instance,
    )

    assert response.status_code == 204

    assert get_player_category_value(
        owner,
        "profession",
    ) == "Повар"

    state_response = client.get(
        "/api/games/state",
        params={
            "code": "TEST01",
            "player_name": owner.name,
        },
    )

    assert state_response.status_code == 200
    assert state_response.json()["character_card"]["profession"] == "Повар"

    source = db_session.scalar(
        select(ActionCardReplacementCard).where(
            ActionCardReplacementCard.character_card_id == source_card.id,
        )
    )

    assert source.is_used is True
    assert source.used_by_player_id == owner.id
