from sqlalchemy import select, func

from models import (
    ActionCardInstance,
    ActionLog,
    GameActionCard,
    RunoffVote,
    RunoffVotingAttempt,
    Vote,
)


def add_votes(db, game, players, target_indexes):
    for voter, target_index in zip(players, target_indexes):
        db.add(
            Vote(
                game_id=game.id,
                round=game.current_round,
                voter_player_id=voter.id,
                target_player_id=players[target_index].id,
            )
        )

    db.commit()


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


def test_game_state_includes_bunker_capacity(
    client,
    make_game,
):
    game, host, players = make_game()

    state = get_state(client, "Ведущий")

    assert state["bunker_capacity"] == max(
        1,
        game.end_threshold,
    )


def test_voting_results_are_hidden_from_players(
    client, db_session, make_game
):
    game, host, players = make_game()

    add_votes(db_session, game, players, [1])

    host_state = get_state(client, "Ведущий")
    player_state = get_state(client, "Анна")

    assert host_state["votes_submitted"] == 1
    assert len(host_state["voting_results"]) == 3

    assert player_state["voting_results"] == []
    assert player_state["voting_results_revealed"] is False


def test_results_cannot_be_announced_early_without_force(
    client, db_session, make_game
):
    game, host, players = make_game()

    add_votes(db_session, game, players, [1])

    response = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 409

    response = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "force": True,
        },
    )

    assert response.status_code == 204

    player_state = get_state(client, "Анна")

    assert player_state["voting_results_revealed"] is True
    assert len(player_state["voting_results"]) == 3

    late_vote = client.post(
        "/api/games/vote",
        json={
            "code": "TEST01",
            "name": "Борис",
            "target_player_id": players[0].id,
        },
    )

    assert late_vote.status_code == 409


def test_keep_decision_does_not_eliminate_player(
    client, db_session, make_game
):
    game, host, players = make_game()

    add_votes(db_session, game, players, [1, 0, 0])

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

    state = get_state(client, "Ведущий")

    assert state["current_phase"] == "reveal"
    assert state["current_round"] == 2

    assert all(
        not player["is_eliminated"]
        for player in state["players"]
    )


def test_tie_break_eliminates_selected_leader(
    client, db_session, make_game
):
    game, host, players = make_game()

    # Каждый получает по одному голосу.
    add_votes(db_session, game, players, [1, 2, 0])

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
            "tie_break_player_id": players[0].id,
        },
    )

    assert response.status_code == 204

    state = get_state(client, "Ведущий")

    anna = next(
        player for player in state["players"]
        if player["name"] == "Анна"
    )

    assert anna["is_eliminated"] is True
    assert anna["eliminated_round"] == 1


def test_player_can_reveal_only_once_per_round(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal",
        round_number=2,
    )

    player = players[0]
    player.revealed_indices = [0]

    db_session.add(
        ActionLog(
            game_id=game.id,
            actor_player_id=player.id,
            action="category_revealed",
            details={
                "round": 2,
                "player_id": player.id,
                "category_key": "biology",
            },
        )
    )

    db_session.commit()

    response = client.post(
        "/api/games/reveal-category",
        json={
            "code": "TEST01",
            "name": player.name,
            "category_key": "extra",
        },
    )

    assert response.status_code == 409


def test_start_voting_uses_current_round_reveals(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="reveal",
        round_number=3,
    )

    # Игрок пропустил предыдущий раунд,
    # поэтому у него пока только две раскрытые категории.
    # Но в текущем раунде он уже сделал новое раскрытие.
    players[0].revealed_indices = [0, 2]

    players[1].revealed_indices = [0, 1, 2]
    players[2].revealed_indices = [0, 1, 2]

    for player in players:
        db_session.add(
            ActionLog(
                game_id=game.id,
                actor_player_id=player.id,
                action="category_revealed",
                details={
                    "round": 3,
                    "player_id": player.id,
                    "category_key": "physical_health",
                },
            )
        )

    db_session.commit()

    response = client.post(
        "/api/games/start-voting",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 204


def test_finished_game_reveals_all_character_fields(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="finished",
        status="finished",
    )

    for player in players:
        player.revealed_indices = [0]

    db_session.commit()

    state = get_state(client, "Анна")

    assert all(
        len(player["revealed_fields"]) == 8
        for player in state["players"]
    )


def test_host_closing_room_returns_closed_state_to_everyone(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="finished",
        status="finished",
    )

    response = client.post(
        "/api/games/close-room",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 204

    # Обычный игрок получает признак закрытой комнаты.
    state = get_state(client, "Анна")

    assert state["room_closed"] is True

    # Повторный запрос не создаёт вторую запись.
    response = client.post(
        "/api/games/close-room",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 204

    close_logs_count = db_session.scalar(
        select(func.count(ActionLog.id)).where(
            ActionLog.game_id == game.id,
            ActionLog.action == "game_room_closed",
        )
    )

    assert close_logs_count == 1


def test_only_host_can_close_finished_room(
    client, make_game
):
    game, host, players = make_game(
        phase="finished",
        status="finished",
    )

    response = client.post(
        "/api/games/close-room",
        json={
            "code": "TEST01",
            "name": "Анна",
        },
    )

    assert response.status_code == 403


def test_active_game_cannot_be_closed(
    client, make_game
):
    game, host, players = make_game()

    response = client.post(
        "/api/games/close-room",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 409

def prepare_first_tie(client, db_session, game, players):
    # Анна и Борис получают по одному голосу.
    # Вера воздерживается.
    add_votes(
        db_session,
        game,
        players[:2],
        [1, 0],
    )

    response = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "force": True,
        },
    )

    assert response.status_code == 204


def prepare_runoff(client, db_session, game, players):
    prepare_first_tie(
        client,
        db_session,
        game,
        players,
    )

    response = client.post(
        "/api/games/start-runoff-voting",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 204

    attempt = db_session.scalar(
        select(RunoffVotingAttempt).where(
            RunoffVotingAttempt.game_id == game.id,
            RunoffVotingAttempt.round == game.current_round,
        )
    )

    assert attempt is not None

    return attempt


def add_runoff_votes(db, attempt, players, target_indexes):
    for voter, target_index in zip(
        players,
        target_indexes,
    ):
        db.add(
            RunoffVote(
                runoff_attempt_id=attempt.id,
                voter_player_id=voter.id,
                target_player_id=players[target_index].id,
            )
        )

    db.commit()


def test_runoff_requires_announced_first_tie(
    client, db_session, make_game
):
    game, host, players = make_game()

    add_votes(
        db_session,
        game,
        players[:2],
        [1, 0],
    )

    # До объявления результатов переголосование недоступно.
    response = client.post(
        "/api/games/start-runoff-voting",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 409

    # Объявляем первую ничью.
    response = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "force": True,
        },
    )

    assert response.status_code == 204

    response = client.post(
        "/api/games/start-runoff-voting",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 204

    state = get_state(client, "Ведущий")

    assert state["voting_attempt"] == 2

    assert state["allowed_vote_target_ids"] == [
        players[0].id,
        players[1].id,
    ]

    assert state["votes_submitted"] == 0
    assert state["voting_results_revealed"] is False


def test_runoff_rejects_targets_outside_first_vote_leaders(
    client, db_session, make_game
):
    game, host, players = make_game()

    attempt = prepare_runoff(
        client,
        db_session,
        game,
        players,
    )

    # Вера не была лидером первого голосования.
    response = client.post(
        "/api/games/vote",
        json={
            "code": "TEST01",
            "name": players[0].name,
            "target_player_id": players[2].id,
        },
    )

    assert response.status_code == 409

    # Борис является разрешённой целью.
    response = client.post(
        "/api/games/vote",
        json={
            "code": "TEST01",
            "name": players[0].name,
            "target_player_id": players[1].id,
        },
    )

    assert response.status_code == 204

    # Повторный голос того же игрока запрещён.
    duplicate = client.post(
        "/api/games/vote",
        json={
            "code": "TEST01",
            "name": players[0].name,
            "target_player_id": players[1].id,
        },
    )

    assert duplicate.status_code == 409


def test_runoff_results_are_hidden_until_announced(
    client, db_session, make_game
):
    game, host, players = make_game()

    attempt = prepare_runoff(
        client,
        db_session,
        game,
        players,
    )

    add_runoff_votes(
        db_session,
        attempt,
        players,
        [1, 0, 1],
    )

    host_state = get_state(client, "Ведущий")
    player_state = get_state(client, "Анна")

    assert host_state["voting_attempt"] == 2
    assert host_state["votes_submitted"] == 3
    assert len(host_state["voting_results"]) == 3

    assert player_state["voting_results"] == []
    assert player_state["voting_results_revealed"] is False

    response = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 204

    player_state = get_state(client, "Анна")

    assert player_state["voting_results_revealed"] is True
    assert len(player_state["voting_results"]) == 3


def test_runoff_unique_leader_is_eliminated_without_tie_break(
    client, db_session, make_game
):
    game, host, players = make_game()

    attempt = prepare_runoff(
        client,
        db_session,
        game,
        players,
    )

    # Борис получает два голоса.
    add_runoff_votes(
        db_session,
        attempt,
        players,
        [1, 0, 1],
    )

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

    state = get_state(client, "Ведущий")

    eliminated = next(
        player for player in state["players"]
        if player["id"] == players[1].id
    )

    assert eliminated["is_eliminated"] is True
    assert eliminated["eliminated_round"] == 1

    assert state["current_round"] == 2


def test_second_tie_allows_host_to_choose_one_leader(
    client, db_session, make_game
):
    game, host, players = make_game()

    attempt = prepare_runoff(
        client,
        db_session,
        game,
        players,
    )

    # Повторная ничья между Анной и Борисом.
    add_runoff_votes(
        db_session,
        attempt,
        players[:2],
        [1, 0],
    )

    response = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "force": True,
        },
    )

    assert response.status_code == 204

    state = get_state(client, "Ведущий")

    assert state["runoff_available"] is False

    response = client.post(
        "/api/games/resolve-voting",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "decision": "eliminate",
            "tie_break_player_id": players[0].id,
        },
    )

    assert response.status_code == 204

    state = get_state(client, "Ведущий")

    eliminated = next(
        player for player in state["players"]
        if player["id"] == players[0].id
    )

    assert eliminated["is_eliminated"] is True


def test_first_tie_can_be_kept_without_runoff(
    client, db_session, make_game
):
    game, host, players = make_game()

    prepare_first_tie(
        client,
        db_session,
        game,
        players,
    )

    response = client.post(
        "/api/games/resolve-voting",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "decision": "keep",
        },
    )

    assert response.status_code == 204

    state = get_state(client, "Ведущий")

    assert state["current_round"] == 2

    assert all(
        not player["is_eliminated"]
        for player in state["players"]
    )


def test_second_tie_can_be_kept(
    client, db_session, make_game
):
    game, host, players = make_game()

    attempt = prepare_runoff(
        client,
        db_session,
        game,
        players,
    )

    add_runoff_votes(
        db_session,
        attempt,
        players[:2],
        [1, 0],
    )

    response = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "force": True,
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

    state = get_state(client, "Ведущий")

    assert state["current_round"] == 2

    assert all(
        not player["is_eliminated"]
        for player in state["players"]
    )


def test_runoff_cannot_be_started_twice(
    client, db_session, make_game
):
    game, host, players = make_game()

    prepare_runoff(
        client,
        db_session,
        game,
        players,
    )

    response = client.post(
        "/api/games/start-runoff-voting",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 409


def test_forced_runoff_announcement_closes_unsubmitted_votes(
    client, db_session, make_game
):
    game, host, players = make_game()

    attempt = prepare_runoff(
        client,
        db_session,
        game,
        players,
    )

    add_runoff_votes(
        db_session,
        attempt,
        players,
        [1],
    )

    # Без force результаты объявить нельзя.
    early_reveal = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert early_reveal.status_code == 409

    # Досрочное объявление возможно.
    forced_reveal = client.post(
        "/api/games/reveal-voting-results",
        json={
            "code": "TEST01",
            "name": "Ведущий",
            "force": True,
        },
    )

    assert forced_reveal.status_code == 204

    # Запоздавший голос принимать нельзя.
    late_vote = client.post(
        "/api/games/vote",
        json={
            "code": "TEST01",
            "name": players[1].name,
            "target_player_id": players[0].id,
        },
    )

    assert late_vote.status_code == 409

def test_assign_characters_creates_action_card_bank_and_reserve(
    client, db_session, make_game
):
    game, host, players = make_game(
        phase="apocalypse",
    )

    db_session.add_all([
        GameActionCard(
            game_id=game.id,
            title="Обмен категории",
            description="Обмен выбранной категории.",
            effect_type="exchange_any_category",
            max_copies=2,
        ),
        GameActionCard(
            game_id=game.id,
            title="Защита",
            description="Защищает от голосования.",
            effect_type="protect_from_vote",
            max_copies=2,
        ),
        GameActionCard(
            game_id=game.id,
            title="Запрет голоса",
            description="Запрещает голосовать против владельца.",
            effect_type="block_vote_against_owner",
            max_copies=2,
        ),
    ])

    db_session.commit()

    response = client.post(
        "/api/games/assign-characters",
        json={
            "code": "TEST01",
            "name": "Ведущий",
        },
    )

    assert response.status_code == 204

    instances = db_session.scalars(
        select(ActionCardInstance).where(
            ActionCardInstance.game_id == game.id
        )
    ).all()

    assert len(instances) == 6

    assigned = [
        instance for instance in instances
        if instance.owner_player_id is not None
    ]

    reserve = [
        instance for instance in instances
        if instance.owner_player_id is None
    ]

    assert len(assigned) == 3
    assert len(reserve) == 3

    assigned_types = {
        instance.definition.effect_type
        for instance in assigned
    }
    
    assert len(assigned_types) == 3

    player_state = get_state(client, "Анна")
    host_state = get_state(client, "Ведущий")

    assert len(player_state["current_player_action_cards"]) == 1
    assert host_state["action_card_reserve_count"] == 3
