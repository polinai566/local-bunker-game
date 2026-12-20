from models import (
    GameEventCard,
    GameRoomCard,
    WorldCardProposal,
    Vote,
)

from services.game_logic import get_opened_world_cards

def get_state(client, player_name):
    response = client.get(
        "/api/games/state",
        params={
            "code": "TEST01",
            "player_name": player_name,
        },
    )

    assert response.status_code == 200
    return response.json()


def prepare_voting_result(client, db_session, game, players):
    # Анна получает два голоса и выбывает.
    for voter, target_index in zip(players, [1, 0, 0]):
        db_session.add(
            Vote(
                game_id=game.id,
                round=game.current_round,
                voter_player_id=voter.id,
                target_player_id=players[target_index].id,
            )
        )

    db_session.commit()

    response = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 204

    response = client.post(
        "/api/games/resolve-voting",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "decision": "eliminate",
        },
    )

    assert response.status_code == 204


def add_world_cards(db_session, game):
    events = [
        GameEventCard(
            game_id=game.id,
            title="Отключение электричества",
            description="В бункере полностью отключилось электричество.",
        ),
        GameEventCard(
            game_id=game.id,
            title="Загрязнение воды",
            description="Запас питьевой воды оказался загрязнён.",
        ),
    ]

    rooms = [
        GameRoomCard(
            game_id=game.id,
            title="Медицинский отсек",
            description="В бункере обнаружен оборудованный медицинский отсек.",
        ),
        GameRoomCard(
            game_id=game.id,
            title="Гидропонная ферма",
            description="Обнаружена работающая система выращивания растений.",
        ),
    ]

    db_session.add_all(events + rooms)
    db_session.commit()


def test_eliminated_player_votes_and_opened_card_is_public(
    client,
    db_session,
    make_game,
):
    game, host, players = make_game()
    add_world_cards(db_session, game)

    prepare_voting_result(
        client,
        db_session,
        game,
        players,
    )

    # Анна выбыла и видит два названия.
    anna_state = get_state(client, "Анна")
    proposal = anna_state["world_card_proposal"]

    assert proposal is not None
    assert proposal["card_type"] == "event"
    assert len(proposal["options"]) == 2
    assert proposal["current_player_can_vote"] is True

    assert all(
        "description" not in option
        for option in proposal["options"]
    )

    # Живой игрок не видит названия вариантов.
    boris_state = get_state(client, "Борис")

    assert boris_state["world_card_proposal"]["options"] == []
    assert boris_state["world_card_proposal"]["current_player_can_vote"] is False

    # Живой игрок не может голосовать за следующую карту.
    forbidden_vote = client.post(
        "/api/games/world-card-vote",
        json={
            "code": "TEST01",
            "name": "Борис",
            "card_id": proposal["options"][0]["id"],
        },
    )

    assert forbidden_vote.status_code == 403

    # Анна выбирает один из вариантов.
    chosen_option = proposal["options"][0]

    response = client.post(
        "/api/games/world-card-vote",
        json={
            "code": "TEST01",
            "name": "Анна",
            "card_id": chosen_option["id"],
        },
    )

    assert response.status_code == 204

    # При одном выбывшем голосование завершается сразу.
    host_state = get_state(client, "Ведущий")

    assert host_state["world_card_proposal"] is None
    assert len(host_state["opened_world_cards"]) == 1

    opened_card = host_state["opened_world_cards"][0]

    assert opened_card["card_type"] == "event"
    assert opened_card["title"] == chosen_option["title"]
    assert opened_card["description"]
    assert opened_card["opened_round"] == 2

    # Живые игроки тоже видят описание открытой карты.
    boris_state = get_state(client, "Борис")

    assert boris_state["opened_world_cards"] == host_state["opened_world_cards"]


def test_card_types_alternate_by_round(
    client,
    db_session,
    make_game,
):
    game, host, players = make_game()
    add_world_cards(db_session, game)

    # После первого раунда открываем событие.
    prepare_voting_result(
        client,
        db_session,
        game,
        players,
    )

    first_proposal = get_state(
        client,
        "Анна",
    )["world_card_proposal"]

    assert first_proposal["card_type"] == "event"

    response = client.post(
        "/api/games/world-card-vote",
        json={
            "code": "TEST01",
            "name": "Анна",
            "card_id": first_proposal["options"][0]["id"],
        },
    )

    assert response.status_code == 204

    # Во втором раунде никто не выбывает.
    # Уже выбывшая Анна всё ещё может голосовать за карту.
    game.current_phase = "voting"
    game.current_round = 2

    active_players = players[1:]

    db_session.add_all([
        Vote(
            game_id=game.id,
            round=2,
            voter_player_id=active_players[0].id,
            target_player_id=active_players[1].id,
        ),
        Vote(
            game_id=game.id,
            round=2,
            voter_player_id=active_players[1].id,
            target_player_id=active_players[0].id,
        ),
    ])

    db_session.commit()

    response = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 204

    response = client.post(
        "/api/games/resolve-voting",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "decision": "keep",
        },
    )

    assert response.status_code == 204

    # В третьем раунде должны предлагаться помещения.
    third_round_state = get_state(client, "Анна")
    proposal = third_round_state["world_card_proposal"]

    assert proposal is not None
    assert proposal["target_round"] == 3
    assert proposal["card_type"] == "room"
    assert len(proposal["options"]) == 2

def test_host_can_skip_world_card_vote_without_opening_a_card(
    client,
    db_session,
    make_game,
):
    game, host, players = make_game()

    add_world_cards(db_session, game)

    prepare_voting_result(
        client,
        db_session,
        game,
        players,
    )

    proposal = get_state(
        client,
        "Ведущий",
    )["world_card_proposal"]

    assert proposal is not None

    # Обычный игрок не может пропустить голосование.
    forbidden = client.post(
        "/api/games/skip-world-card-vote",
        json={
            "code": "TEST01",
            "name": "Борис",
        },
    )

    assert forbidden.status_code == 403

    # Пропуск ведущим.
    response = client.post(
        "/api/games/skip-world-card-vote",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 204

    state = get_state(client, "Ведущий")

    # Предложение больше не ожидает голосования.
    assert state["world_card_proposal"] is None

    # Ни одна карта не открыта.
    assert state["opened_world_cards"] == []

    skipped_proposal = db_session.query(
        WorldCardProposal
    ).filter_by(
        game_id=game.id,
        target_round=2,
    ).one()

    assert skipped_proposal.status == "resolved"
    assert skipped_proposal.chosen_card_id is None


def test_force_finishing_game_clears_pending_world_card_vote(
    admin_client,
    db_session,
    make_game,
):
    game, host, players = make_game(
        phase="reveal",
        round_number=2,
    )

    add_world_cards(db_session, game)

    cards = db_session.query(
        GameEventCard
    ).filter_by(
        game_id=game.id,
    ).all()

    game.endings = [
        {
            "text": "Итоговая концовка",
            "must_include_card_ids": [],
            "must_exclude_card_ids": [],
            "condition": None,
        }
    ]

    proposal = WorldCardProposal(
        game_id=game.id,
        target_round=2,
        card_type="event",
        candidate_card_ids=[
            card.id for card in cards
        ],
        status="pending",
    )

    db_session.add(proposal)
    db_session.commit()

    response = admin_client.post(
        f"/api/games/{game.id}/finish",
    )

    assert response.status_code == 200

    assert (
        response.json()["ending_text"]
        == "Итоговая концовка"
    )

    state = get_state(
        admin_client,
        "Ведущий",
    )

    assert state["status"] == "finished"
    assert state["current_phase"] == "finished"

    # Незавершённое голосование больше не блокирует интерфейс.
    assert state["world_card_proposal"] is None

    # Предложенная карта не считается открытой.
    assert state["opened_world_cards"] == []

    saved_proposal = db_session.query(
        WorldCardProposal
    ).filter_by(
        game_id=game.id,
        target_round=2,
    ).one()

    assert saved_proposal.status == "resolved"
    assert saved_proposal.chosen_card_id is None


def test_host_can_hide_and_unhide_opened_world_card(
    client,
    db_session,
    make_game,
):
    game, host, players = make_game()
    add_world_cards(db_session, game)

    prepare_voting_result(
        client,
        db_session,
        game,
        players,
    )

    proposal = get_state(
        client,
        "Анна",
    )["world_card_proposal"]

    chosen_option = proposal["options"][0]

    response = client.post(
        "/api/games/world-card-vote",
        json={
            "code": "TEST01",
            "name": "Анна",
            "card_id": chosen_option["id"],
        },
    )

    assert response.status_code == 204

    host_state = get_state(client, "Ведущий")
    opened_card = host_state["opened_world_cards"][0]

    forbidden = client.post(
        "/api/games/world-card-visibility",
        json={
            "code": "TEST01",
            "name": "Борис",
            "card_type": opened_card["card_type"],
            "card_id": opened_card["id"],
            "is_hidden": True,
        },
    )

    assert forbidden.status_code == 403

    hidden = client.post(
        "/api/games/world-card-visibility",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "card_type": opened_card["card_type"],
            "card_id": opened_card["id"],
            "is_hidden": True,
        },
    )

    assert hidden.status_code == 204

    host_state = get_state(client, "Ведущий")

    assert host_state["opened_world_cards"][0]["is_hidden"] is True

    # Скрытая карта остаётся в данных партии.
    assert len(
        get_opened_world_cards(db_session, game.id)
    ) == 1

    player_state = get_state(client, "Борис")

    assert player_state["opened_world_cards"] == []

    shown = client.post(
        "/api/games/world-card-visibility",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "card_type": opened_card["card_type"],
            "card_id": opened_card["id"],
            "is_hidden": False,
        },
    )

    assert shown.status_code == 204

    player_state = get_state(client, "Борис")

    assert len(player_state["opened_world_cards"]) == 1

    assert (
        player_state["opened_world_cards"][0]["is_hidden"]
        is False
    )
