import random

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import (
    ActionLog,
    CharacterCard,
    Game,
    Player,
    RunoffVote,
    RunoffVotingAttempt,
    Vote,
    utc_now,
    ActionCardInstance,
    GameEventCard,
    GameRoomCard,
    WorldCardProposal,
    WorldCardVote,
)
from schemas import (
    CastVoteRequest,
    GameJoinRequest,
    GameJoinResponse,
    GameLobbyRead,
    GameStateRead,
    LobbyPlayerRead,
    PlayerCharacterCardRead,
    ResolveVotingRequest,
    RevealCategoryRequest,
    VotingResultRead,
    RevealVotingResultsRequest,
    StartVotingRequest,
    PlayerActionCardRead,
    WorldCardVoteRequest,
    WorldCardProposalRead,
    WorldCardOptionRead,
    OpenedWorldCardRead,
    WorldCardVisibilityRequest,
)
from services.game_logic import (
    CHARACTER_FIELD_DEFINITIONS,
    _build_ending_text,
    _build_revealed_fields,
    _build_effective_character_card,
    build_character_card_snapshot,
    get_player_character_card_snapshot,
    get_opened_world_cards,
)
from services.locks import join_lock
from services.presence import _get_online_player_ids, mark_player_online
from services.action_cards import create_initial_action_card_bank
from services.action_card_effects import (
    get_pending_forced_reveal,
    is_player_protected,
    is_vote_blocked,
    expire_round_effects
)

router = APIRouter()


def _get_runoff_attempt(
    db: Session,
    game_id: int,
    round_number: int,
) -> RunoffVotingAttempt | None:
    return db.scalar(
        select(RunoffVotingAttempt).where(
            RunoffVotingAttempt.game_id == game_id,
            RunoffVotingAttempt.round == round_number,
        )
    )


def _voting_results_are_revealed(
    db: Session,
    game_id: int,
    round_number: int,
    runoff_attempt: RunoffVotingAttempt | None = None,
) -> bool:

    # Результаты повторного голосования имеют
    # собственный флаг состояния.
    if runoff_attempt is not None:
        return runoff_attempt.results_revealed

    logs = db.scalars(
        select(ActionLog).where(
            ActionLog.game_id == game_id,
            ActionLog.action == "voting_results_revealed",
        )
    ).all()

    return any(
        (log.details or {}).get("round") == round_number
        and (log.details or {}).get("attempt", 1) == 1
        for log in logs
    )


def _get_round_vote_summary(
    db: Session,
    game: Game,
    active_players: list[Player],
    runoff_attempt: RunoffVotingAttempt | None = None,
):
    active_player_ids = {
        player.id for player in active_players
    }

    if runoff_attempt is None:
        round_votes = db.scalars(
            select(Vote).where(
                Vote.game_id == game.id,
                Vote.round == game.current_round,
            )
        ).all()

        allowed_target_ids = active_player_ids

    else:
        round_votes = db.scalars(
            select(RunoffVote).where(
                RunoffVote.runoff_attempt_id == runoff_attempt.id,
            )
        ).all()

        allowed_target_ids = set(
            runoff_attempt.eligible_target_ids or []
        )

    valid_votes = []

    for vote in round_votes:
        if vote.voter_player_id not in active_player_ids:
            continue

        if (
            vote.target_player_id not in active_player_ids
            or vote.target_player_id == vote.voter_player_id
            or vote.target_player_id not in allowed_target_ids
        ):
            raise HTTPException(
                status_code=409,
                detail="Обнаружен некорректный голос",
            )

        valid_votes.append(vote)

    voted_player_ids = {
        vote.voter_player_id for vote in valid_votes
    }

    vote_counts = {
        player.id: 0 for player in active_players
    }

    for vote in valid_votes:
        vote_counts[vote.target_player_id] += 1

    return valid_votes, voted_player_ids, vote_counts


def _get_players_revealed_this_round(
    db: Session,
    game_id: int,
    round_number: int,
) -> set[int]:
    logs = db.scalars(
        select(ActionLog).where(
            ActionLog.game_id == game_id,
            ActionLog.action == "category_revealed",
        )
    ).all()

    return {
        details["player_id"]
        for log in logs
        if (
            (details := log.details or {}).get("round")
            == round_number
            and "player_id" in details
        )
    }


def _game_room_is_closed(
    db: Session,
    game_id: int,
) -> bool:
    return db.scalar(
        select(ActionLog.id).where(
            ActionLog.game_id == game_id,
            ActionLog.action == "game_room_closed",
        ).limit(1)
    ) is not None


def _get_pending_world_card_proposal(
    db: Session,
    game_id: int,
) -> WorldCardProposal | None:
    return db.scalar(
        select(WorldCardProposal).where(
            WorldCardProposal.game_id == game_id,
            WorldCardProposal.status == "pending",
        ).order_by(WorldCardProposal.id.desc())
    )


def _get_world_card_model(card_type: str):
    return GameEventCard if card_type == "event" else GameRoomCard


def _create_world_card_proposal(
    db: Session,
    game: Game,
    players: list[Player],
):
    eliminated_players = [
        player
        for player in players
        if not player.is_host and player.is_eliminated
    ]

    # Голосовать некому.
    if not eliminated_players:
        return None

    # Первый выбор относится ко второму раунду:
    # 2 — событие, 3 — помещение, 4 — событие и т.д.
    if game.current_round < 2:
        return None

    card_type = (
        "event"
        if game.current_round % 2 == 0
        else "room"
    )

    model = _get_world_card_model(card_type)

    opened_ids = set(
        db.scalars(
            select(WorldCardProposal.chosen_card_id).where(
                WorldCardProposal.game_id == game.id,
                WorldCardProposal.card_type == card_type,
                WorldCardProposal.status == "resolved",
                WorldCardProposal.chosen_card_id.is_not(None),
            )
        ).all()
    )

    deck_cards = db.scalars(
        select(model).where(model.game_id == game.id)
    ).all()

    available_cards = [
        card
        for card in deck_cards
        if card.id not in opened_ids
    ]

    # Для голосования нужны ровно два доступных варианта или больше.
    if len(available_cards) < 2:
        return None

    candidates = random.sample(available_cards, 2)

    proposal = WorldCardProposal(
        game_id=game.id,
        target_round=game.current_round,
        card_type=card_type,
        candidate_card_ids=[
            card.id for card in candidates
        ],
        status="pending",
    )

    db.add(proposal)
    db.flush()

    return proposal


@router.post(
    "/api/games/join",
    response_model=GameJoinResponse,
)
def join_game(
    data: GameJoinRequest,
    db: Session = Depends(get_db),
):
    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == data.code.upper())
        )

        if game is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Игра с таким кодом не найдена",
            )

        if game.status == "draft":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Игра ещё не активирована",
            )

        if game.status == "finished" or game.current_phase == "finished":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Игра уже завершена",
            )

        if game.status != "active":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Игра недоступна для подключения",
            )

        player_name = data.name.strip()
        normalized_name = player_name.casefold()

        players = db.scalars(
            select(Player).where(Player.game_id == game.id)
        ).all()

        # Ведущий входит через уже существующую запись.
        if normalized_name == "ведущий":
            player = next(
                (item for item in players if item.is_host),
                None,
            )

            if player is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="В игре не найдена запись ведущего",
                )

            return GameJoinResponse(
                player_id=player.id,
                name=player.name,
                is_host=True,
                game_code=game.code,
                reconnected=True,
            )

        # Сначала ищем существующего игрока.
        # Это важно: реконнект работает даже при заполненных местах.
        existing_player = next(
            (
                item for item in players
                if not item.is_host
                and item.name.casefold() == normalized_name
            ),
            None,
        )

        if existing_player is not None:
            return GameJoinResponse(
                player_id=existing_player.id,
                name=existing_player.name,
                is_host=False,
                game_code=game.code,
                reconnected=True,
            )

        # Новые игроки могут войти только в Lobby.
        if game.current_phase != "lobby":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Игра уже началась, новые игроки не могут подключиться",
            )

        # Считаем только обычных игроков.
        regular_players_count = sum(
            1 for item in players if not item.is_host
        )

        if regular_players_count >= game.num_players:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="В игре больше нет свободных мест",
            )

        # Создаём нового игрока.
        player = Player(
            game_id=game.id,
            name=player_name,
        )

        db.add(player)
        db.commit()
        db.refresh(player)

        return GameJoinResponse(
            player_id=player.id,
            name=player.name,
            is_host=False,
            game_code=game.code,
            reconnected=False,
        )


@router.post(
    "/api/games/heartbeat",
    status_code=status.HTTP_204_NO_CONTENT,
)
def player_heartbeat(
    data: GameJoinRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    game = db.scalar(
        select(Game).where(Game.code == normalized_code)
    )

    if game is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игра с таким кодом не найдена",
        )

    if game.status != "active" or game.current_phase != "lobby":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Heartbeat доступен только в Lobby",
        )

    players = db.scalars(
        select(Player).where(Player.game_id == game.id)
    ).all()

    player = next(
        (
            item for item in players
            if item.name.casefold() == normalized_name
        ),
        None,
    )

    if player is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игрок не найден",
        )

    mark_player_online(game.id, player.id)

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/start",
    status_code=status.HTTP_204_NO_CONTENT,
)
def start_game(
    data: GameJoinRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Игра с таким кодом не найдена",
            )

        if game.status != "active":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Игра не активна",
            )

        if game.current_phase != "lobby":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Начать игру можно только из Lobby",
            )

        players = db.scalars(
            select(Player).where(Player.game_id == game.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Игрок не найден",
            )

        if not current_player.is_host:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Только ведущий может начать игру",
            )

        regular_players = [
            player for player in players if not player.is_host
        ]

        if game.num_players < 3:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Для игры необходимо минимум три игрока",
            )

        if len(regular_players) != game.num_players:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Для начала игры нужны все участники: "
                    f"{len(regular_players)} / {game.num_players}"
                ),
            )

        online_player_ids = _get_online_player_ids(game.id)

        if current_player.id not in online_player_ids:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ведущий не в сети",
            )

        offline_players = [
            player.name
            for player in regular_players
            if player.id not in online_player_ids
        ]

        if offline_players:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Не все игроки находятся в сети: "
                    + ", ".join(offline_players)
                ),
            )

        game.current_phase = "apocalypse"
        game.started_at = utc_now()

        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/assign-characters",
    status_code=status.HTTP_204_NO_CONTENT,
)
def assign_characters(
    data: GameJoinRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Игра не найдена",
            )

        if game.status != "active":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Игра не активна",
            )

        if game.current_phase != "apocalypse":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Распределить карточки можно только после Apocalypse",
            )

        players = db.scalars(
            select(Player)
            .where(Player.game_id == game.id)
            .order_by(Player.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Игрок не найден",
            )

        if not current_player.is_host:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Только ведущий может распределить карточки",
            )

        regular_players = [
            player for player in players if not player.is_host
        ]

        if len(regular_players) != game.num_players:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Количество игроков не совпадает с настройками игры",
            )

        card_ids = list(game.character_card_ids or [])

        if (
            len(card_ids) != game.num_players
            or len(set(card_ids)) != game.num_players
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Некорректный список карточек игры",
            )

        cards_by_id = {
            card.id: card
            for card in db.scalars(
                select(CharacterCard).where(
                    CharacterCard.id.in_(card_ids)
                )
            ).all()
        }
        
        if set(cards_by_id) != set(card_ids):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Некоторые выбранные карточки больше не существуют",
            )

        random.shuffle(card_ids)

        for player, card_id in zip(regular_players, card_ids):
            player.character_card_id = card_id

            player.character_card_snapshot = (
                build_character_card_snapshot(cards_by_id[card_id])
            )

            player.revealed_indices = []

        try:
            create_initial_action_card_bank(
                db,
                game,
                regular_players,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc

        game.current_phase = "character_intro"

        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/start-reveal",
    status_code=status.HTTP_204_NO_CONTENT,
)
def start_reveal(
    data: GameJoinRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Игра не найдена",
            )

        if game.status != "active":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Игра не активна",
            )

        if game.current_phase != "character_intro":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Начать Reveal можно только после ознакомления с персонажами",
            )

        players = db.scalars(
            select(Player)
            .where(Player.game_id == game.id)
            .order_by(Player.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Игрок не найден",
            )

        if not current_player.is_host:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Только ведущий может начать Reveal",
            )

        regular_players = [
            player for player in players if not player.is_host
        ]

        assigned_card_ids = [
            player.character_card_id
            for player in regular_players
        ]

        if (
            len(regular_players) != game.num_players
            or any(card_id is None for card_id in assigned_card_ids)
            or len(set(assigned_card_ids)) != game.num_players
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Не всем игрокам назначены уникальные карточки",
            )

        game.current_phase = "reveal"
        game.current_round = 1

        for player in regular_players:
            player.revealed_indices = []

        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/reveal-category",
    status_code=status.HTTP_204_NO_CONTENT,
)
def reveal_category(
    data: RevealCategoryRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(
                status_code=404,
                detail="Игра не найдена",
            )

        if game.status != "active" or game.current_phase != "reveal":
            raise HTTPException(
                status_code=409,
                detail="Сейчас нельзя раскрывать характеристики",
            )

        if _get_pending_world_card_proposal(db, game.id):
            raise HTTPException(
                409,
                "Сначала выбывшие должны выбрать следующую карту",
            )

        players = db.scalars(
            select(Player)
            .where(Player.game_id == game.id)
            .order_by(Player.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(
                status_code=404,
                detail="Игрок не найден",
            )

        if current_player.is_host:
            raise HTTPException(
                status_code=403,
                detail="Ведущий не раскрывает характеристики",
            )

        if current_player.is_eliminated:
            raise HTTPException(
                status_code=409,
                detail="Выбывший игрок не может раскрывать характеристики",
            )

        if get_player_character_card_snapshot(current_player) is None:
            raise HTTPException(
                status_code=409,
                detail="Карточка персонажа не назначена",
            )

        forced_effect = get_pending_forced_reveal(
            db,
            current_player.id,
            game.current_round,
        )

        if (
            forced_effect is not None
            and forced_effect.category_key != data.category_key
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "В этом раунде необходимо раскрыть категорию, указанную в эффекте ActionCard"
                ),
            )

        category_index = next(
            index
            for index, (key, _) in enumerate(
                CHARACTER_FIELD_DEFINITIONS
            )
            if key == data.category_key
        )

        revealed_indices = list(
            current_player.revealed_indices or []
        )

        if category_index in revealed_indices:
            raise HTTPException(
                status_code=409,
                detail="Эта характеристика уже раскрыта",
            )

        if len(revealed_indices) >= len(CHARACTER_FIELD_DEFINITIONS):
            raise HTTPException(
                status_code=409,
                detail="Все характеристики персонажа уже раскрыты",
            )

        revealed_this_round = _get_players_revealed_this_round(
            db,
            game.id,
            game.current_round,
        )

        if current_player.id in revealed_this_round:
            raise HTTPException(
                status_code=409,
                detail="Вы уже раскрыли характеристику в этом раунде",
            )

        current_player.revealed_indices = [
            *revealed_indices,
            category_index,
        ]

        db.add(
            ActionLog(
                game_id=game.id,
                actor_player_id=current_player.id,
                action="category_revealed",
                details={
                    "round": game.current_round,
                    "player_id": current_player.id,
                    "category_key": data.category_key,
                },
            )
        )

        if forced_effect is not None:
            forced_effect.is_active = False
            forced_effect.is_resolved = True

        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/start-voting",
    status_code=status.HTTP_204_NO_CONTENT,
)
def start_voting(
    data: StartVotingRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(404, "Игра не найдена")

        if game.status != "active" or game.current_phase != "reveal":
            raise HTTPException(409, "Сейчас нельзя начать голосование")

        if _get_pending_world_card_proposal(db, game.id):
            raise HTTPException(
                409,
                "Сначала выбывшие должны выбрать следующую карту",
            )

        players = db.scalars(
            select(Player)
            .where(Player.game_id == game.id)
            .order_by(Player.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(404, "Игрок не найден")

        if not current_player.is_host:
            raise HTTPException(403, "Только ведущий может начать голосование")

        active_players = [
            player for player in players
            if not player.is_host and not player.is_eliminated
        ]

        if not active_players:
            raise HTTPException(409, "Нет активных игроков")

        players_revealed_this_round = (
            _get_players_revealed_this_round(
                db,
                game.id,
                game.current_round,
            )
        )

        not_ready = [
            player
            for player in active_players
            if player.id not in players_revealed_this_round
        ]

        if not_ready and not data.force:
            raise HTTPException(
                409,
                "Не все игроки раскрыли характеристику этого раунда",
            )

        game.current_phase = "voting"
        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/start-runoff-voting",
    status_code=status.HTTP_204_NO_CONTENT,
)
def start_runoff_voting(
    data: GameJoinRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(404, "Игра не найдена")

        if game.status != "active" or game.current_phase != "voting":
            raise HTTPException(
                409,
                "Сейчас нельзя запустить переголосование",
            )

        players = db.scalars(
            select(Player)
            .where(Player.game_id == game.id)
            .order_by(Player.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(404, "Игрок не найден")

        if not current_player.is_host:
            raise HTTPException(
                403,
                "Только ведущий может запустить переголосование",
            )

        existing_attempt = _get_runoff_attempt(
            db, game.id, game.current_round
        )

        if existing_attempt is not None:
            raise HTTPException(
                409,
                "Повторное голосование уже проводилось",
            )

        if not _voting_results_are_revealed(
            db, game.id, game.current_round
        ):
            raise HTTPException(
                409,
                "Сначала необходимо объявить результаты первого голосования",
            )

        active_players = [
            player for player in players
            if not player.is_host and not player.is_eliminated
        ]

        _, _, vote_counts = _get_round_vote_summary(
            db, game, active_players
        )

        highest_vote_count = max(
            vote_counts.values(),
            default=0,
        )

        if highest_vote_count == 0:
            raise HTTPException(
                409,
                "Переголосование невозможно: в первом голосовании нет голосов",
            )

        leading_player_ids = sorted(
            player_id
            for player_id, count in vote_counts.items()
            if count == highest_vote_count
        )

        if len(leading_player_ids) < 2:
            raise HTTPException(
                409,
                "Переголосование возможно только при ничьей",
            )

        attempt = RunoffVotingAttempt(
            game_id=game.id,
            round=game.current_round,
            eligible_target_ids=leading_player_ids,
        )

        db.add(attempt)

        db.add(
            ActionLog(
                game_id=game.id,
                actor_player_id=current_player.id,
                action="runoff_voting_started",
                details={
                    "round": game.current_round,
                    "eligible_target_ids": leading_player_ids,
                },
            )
        )

        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()

            raise HTTPException(
                409,
                "Повторное голосование уже было запущено",
            ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/vote",
    status_code=status.HTTP_204_NO_CONTENT,
)
def cast_vote(
    data: CastVoteRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(404, "Игра не найдена")

        if game.status != "active" or game.current_phase != "voting":
            raise HTTPException(409, "Сейчас голосование недоступно")

        players = db.scalars(
            select(Player)
            .where(Player.game_id == game.id)
            .order_by(Player.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(404, "Игрок не найден")

        if current_player.is_host:
            raise HTTPException(
                403,
                "Ведущий не участвует в голосовании",
            )

        if current_player.is_eliminated:
            raise HTTPException(
                409,
                "Выбывший игрок не может голосовать",
            )

        runoff_attempt = _get_runoff_attempt(
            db, game.id, game.current_round
        )

        if _voting_results_are_revealed(
            db,
            game.id,
            game.current_round,
            runoff_attempt,
        ):
            raise HTTPException(
                409,
                "Результаты уже объявлены, голосование закрыто",
            )

        active_players = [
            player for player in players
            if not player.is_host and not player.is_eliminated
        ]

        if len(active_players) < 2:
            raise HTTPException(
                409,
                "Для голосования нужны минимум два активных игрока",
            )

        target_player = next(
            (
                player for player in players
                if player.id == data.target_player_id
            ),
            None,
        )

        if target_player is None:
            raise HTTPException(
                404,
                "Игрок для голосования не найден",
            )

        if target_player.id == current_player.id:
            raise HTTPException(400, "Нельзя голосовать за себя")

        if target_player.is_host or target_player.is_eliminated:
            raise HTTPException(
                409,
                "Нельзя голосовать за этого участника",
            )

        # При переголосовании разрешены только первоначальные лидеры.
        if (
            runoff_attempt is not None
            and target_player.id not in set(
                runoff_attempt.eligible_target_ids or []
            )
        ):
            raise HTTPException(
                409,
                "При переголосовании можно выбирать только лидеров первого голосования",
            )

        if is_player_protected(
            db,
            game.id,
            target_player.id,
            game.current_round,
        ):
            raise HTTPException(
                409,
                "Этот игрок защищён от голосования в текущем раунде",
            )

        if is_vote_blocked(
            db,
            game.id,
            current_player.id,
            target_player.id,
        ):
            raise HTTPException(
                409,
                "Вы не можете голосовать против владельца этой ActionCard",
            )

        if runoff_attempt is None:
            existing_vote = db.scalar(
                select(Vote).where(
                    Vote.game_id == game.id,
                    Vote.round == game.current_round,
                    Vote.voter_player_id == current_player.id,
                )
            )

            new_vote = Vote(
                game_id=game.id,
                round=game.current_round,
                voter_player_id=current_player.id,
                target_player_id=target_player.id,
            )

        else:
            existing_vote = db.scalar(
                select(RunoffVote).where(
                    RunoffVote.runoff_attempt_id == runoff_attempt.id,
                    RunoffVote.voter_player_id == current_player.id,
                )
            )

            new_vote = RunoffVote(
                runoff_attempt_id=runoff_attempt.id,
                voter_player_id=current_player.id,
                target_player_id=target_player.id,
            )

        if existing_vote is not None:
            raise HTTPException(
                409,
                "Вы уже проголосовали в этой попытке голосования",
            )

        db.add(new_vote)

        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()

            raise HTTPException(
                409,
                "Вы уже проголосовали в этой попытке голосования",
            ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/reveal-voting-results",
    status_code=status.HTTP_204_NO_CONTENT,
)
def reveal_voting_results(
    data: RevealVotingResultsRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(404, "Игра не найдена")

        if game.status != "active" or game.current_phase != "voting":
            raise HTTPException(
                409,
                "Сейчас нельзя объявить результаты",
            )

        players = db.scalars(
            select(Player).where(Player.game_id == game.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(404, "Игрок не найден")

        if not current_player.is_host:
            raise HTTPException(
                403,
                "Только ведущий может объявить результаты",
            )

        runoff_attempt = _get_runoff_attempt(
            db, game.id, game.current_round
        )

        if _voting_results_are_revealed(
            db,
            game.id,
            game.current_round,
            runoff_attempt,
        ):
            raise HTTPException(409, "Результаты уже объявлены")

        active_players = [
            player for player in players
            if not player.is_host and not player.is_eliminated
        ]

        _, voted_player_ids, _ = _get_round_vote_summary(
            db,
            game,
            active_players,
            runoff_attempt,
        )

        voting_complete = (
            bool(active_players)
            and len(voted_player_ids) == len(active_players)
        )

        if not voting_complete and not data.force:
            raise HTTPException(
                409,
                "Ещё не все игроки проголосовали",
            )

        if runoff_attempt is not None:
            runoff_attempt.results_revealed = True
            action_name = "runoff_voting_results_revealed"
            attempt_number = 2
        else:
            action_name = "voting_results_revealed"
            attempt_number = 1

        db.add(
            ActionLog(
                game_id=game.id,
                actor_player_id=current_player.id,
                action=action_name,
                details={
                    "round": game.current_round,
                    "attempt": attempt_number,
                    "forced": data.force,
                    "votes_submitted": len(voted_player_ids),
                    "votes_required": len(active_players),
                },
            )
        )

        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/resolve-voting",
    status_code=status.HTTP_204_NO_CONTENT,
)
def resolve_voting(
    data: ResolveVotingRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(404, "Игра не найдена")

        if game.status != "active" or game.current_phase != "voting":
            raise HTTPException(409, "Сейчас нельзя подвести итоги")

        players = db.scalars(
            select(Player)
            .where(Player.game_id == game.id)
            .order_by(Player.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(404, "Игрок не найден")

        if not current_player.is_host:
            raise HTTPException(
                403,
                "Только ведущий может принять решение",
            )

        runoff_attempt = _get_runoff_attempt(
            db, game.id, game.current_round
        )

        if not _voting_results_are_revealed(
            db,
            game.id,
            game.current_round,
            runoff_attempt,
        ):
            raise HTTPException(
                409,
                "Сначала необходимо объявить результаты текущей попытки голосования",
            )

        active_players = [
            player for player in players
            if not player.is_host and not player.is_eliminated
        ]

        if len(active_players) < 2:
            raise HTTPException(
                409,
                "Недостаточно активных игроков",
            )

        _, _, vote_counts = _get_round_vote_summary(
            db,
            game,
            active_players,
            runoff_attempt,
        )

        attempt_number = 2 if runoff_attempt is not None else 1
        resolved_round = game.current_round

        if data.decision == "keep":
            db.add(
                ActionLog(
                    game_id=game.id,
                    actor_player_id=current_player.id,
                    action="voting_result_kept",
                    details={
                        "round": game.current_round,
                        "attempt": attempt_number,
                    },
                )
            )

            game.current_round += 1
            game.current_phase = "reveal"

        else:
            highest_vote_count = max(
                vote_counts.values(),
                default=0,
            )

            if highest_vote_count == 0:
                raise HTTPException(
                    409,
                    "Нет голосов, поэтому исключить игрока нельзя",
                )

            eligible_target_ids = (
                set(runoff_attempt.eligible_target_ids or [])
                if runoff_attempt is not None
                else {player.id for player in active_players}
            )

            leading_player_ids = sorted(
                player_id
                for player_id in eligible_target_ids
                if vote_counts.get(player_id, 0)
                == highest_vote_count
            )

            if len(leading_player_ids) == 1:
                eliminated_player_id = leading_player_ids[0]

                if (
                    data.tie_break_player_id is not None
                    and data.tie_break_player_id
                    != eliminated_player_id
                ):
                    raise HTTPException(
                        422,
                        "Неверный выбор игрока",
                    )

            else:
                if (
                    data.tie_break_player_id
                    not in leading_player_ids
                ):
                    raise HTTPException(
                        409,
                        "При ничьей выберите одного из лидеров текущего голосования",
                    )

                eliminated_player_id = data.tie_break_player_id

            eliminated_player = next(
                player for player in active_players
                if player.id == eliminated_player_id
            )

            eliminated_player.is_eliminated = True
            eliminated_player.eliminated_round = game.current_round

            db.add(
                ActionLog(
                    game_id=game.id,
                    actor_player_id=current_player.id,
                    action="player_eliminated",
                    details={
                        "round": game.current_round,
                        "attempt": attempt_number,
                        "player_id": eliminated_player.id,
                        "player_name": eliminated_player.name,
                    },
                )
            )

            remaining_players = [
                player for player in active_players
                if player.id != eliminated_player_id
            ]

            finish_threshold = max(1, game.end_threshold)

            if len(remaining_players) <= finish_threshold:
                game.ending_text = _build_ending_text(
                    game,
                    players,
                    get_opened_world_cards(db, game.id),
                )
                game.status = "finished"
                game.current_phase = "finished"
                game.finished_at = utc_now()

            else:
                game.current_round += 1
                game.current_phase = "reveal"

        if (
            game.status == "active"
            and game.current_phase == "reveal"
        ):
            _create_world_card_proposal(
                db,
                game,
                players,
            )

        expire_round_effects(
            db,
            game.id,
            resolved_round,
        )

        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/world-card-vote",
    status_code=status.HTTP_204_NO_CONTENT,
)
def cast_world_card_vote(
    data: WorldCardVoteRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(404, "Игра не найдена")

        if game.status != "active" or game.current_phase != "reveal":
            raise HTTPException(
                409,
                "Сейчас нельзя голосовать за следующую карту",
            )

        proposal = _get_pending_world_card_proposal(
            db,
            game.id,
        )

        if proposal is None:
            raise HTTPException(
                409,
                "Сейчас нет открытого выбора карты",
            )

        players = db.scalars(
            select(Player).where(Player.game_id == game.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(404, "Игрок не найден")

        if current_player.is_host or not current_player.is_eliminated:
            raise HTTPException(
                403,
                "Голосовать за карту могут только выбывшие игроки",
            )

        if data.card_id not in proposal.candidate_card_ids:
            raise HTTPException(
                422,
                "Можно выбрать только один из двух предложенных вариантов",
            )

        existing_vote = db.scalar(
            select(WorldCardVote).where(
                WorldCardVote.proposal_id == proposal.id,
                WorldCardVote.player_id == current_player.id,
            )
        )

        if existing_vote is not None:
            raise HTTPException(
                409,
                "Вы уже проголосовали за следующую карту",
            )

        db.add(
            WorldCardVote(
                proposal_id=proposal.id,
                player_id=current_player.id,
                card_id=data.card_id,
            )
        )

        try:
            db.flush()

            eliminated_ids = {
                player.id
                for player in players
                if not player.is_host and player.is_eliminated
            }

            votes = db.scalars(
                select(WorldCardVote).where(
                    WorldCardVote.proposal_id == proposal.id
                )
            ).all()

            submitted_ids = {
                vote.player_id for vote in votes
            }

            # Результат открывается автоматически после последнего голоса.
            if eliminated_ids.issubset(submitted_ids):
                vote_counts = {
                    card_id: 0
                    for card_id in proposal.candidate_card_ids
                }

                for vote in votes:
                    vote_counts[vote.card_id] += 1

                highest_count = max(vote_counts.values())

                leaders = [
                    card_id
                    for card_id, count in vote_counts.items()
                    if count == highest_count
                ]

                # При ничьей выбор случайный.
                chosen_card_id = random.choice(leaders)

                model = _get_world_card_model(
                    proposal.card_type
                )

                chosen_card = db.scalar(
                    select(model).where(
                        model.id == chosen_card_id,
                        model.game_id == game.id,
                    )
                )

                if chosen_card is None:
                    raise HTTPException(
                        409,
                        "Выбранная карта больше не найдена",
                    )

                proposal.chosen_card_id = chosen_card_id
                proposal.status = "resolved"
                proposal.resolved_at = utc_now()

                db.add(
                    ActionLog(
                        game_id=game.id,
                        actor_player_id=current_player.id,
                        action="world_card_opened",
                        details={
                            "card_type": proposal.card_type,
                            "card_id": chosen_card.id,
                            "title": chosen_card.title,
                            "description": chosen_card.description,
                            "round": proposal.target_round,
                            "votes": {
                                str(card_id): count
                                for card_id, count in vote_counts.items()
                            },
                            "random_tie_break": len(leaders) > 1,
                        },
                    )
                )

            db.commit()

        except IntegrityError as exc:
            db.rollback()

            raise HTTPException(
                409,
                "Вы уже проголосовали за следующую карту",
            ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/games/skip-world-card-vote",
    status_code=status.HTTP_204_NO_CONTENT,
)
def skip_world_card_vote(
    data: GameJoinRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(
                Game.code == normalized_code
            )
        )

        if game is None:
            raise HTTPException(
                404,
                "Игра не найдена",
            )

        if (
            game.status != "active"
            or game.current_phase != "reveal"
        ):
            raise HTTPException(
                409,
                "Сейчас нельзя пропустить голосование за карту",
            )

        proposal = _get_pending_world_card_proposal(
            db,
            game.id,
        )

        if proposal is None:
            raise HTTPException(
                409,
                "Сейчас нет открытого выбора карты",
            )

        players = db.scalars(
            select(Player).where(
                Player.game_id == game.id
            )
        ).all()

        current_player = next(
            (
                player
                for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(
                404,
                "Игрок не найден",
            )

        if not current_player.is_host:
            raise HTTPException(
                403,
                "Пропустить голосование может только ведущий",
            )

        # Закрываем предложение, но не открываем ни одну карту.
        proposal.status = "resolved"
        proposal.resolved_at = utc_now()

        db.add(
            ActionLog(
                game_id=game.id,
                actor_player_id=current_player.id,
                action="world_card_vote_skipped",
                details={
                    "card_type": proposal.card_type,
                    "round": proposal.target_round,
                    "candidate_card_ids": (
                        proposal.candidate_card_ids
                    ),
                },
            )
        )

        db.commit()

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )


@router.post(
    "/api/games/world-card-visibility",
    status_code=status.HTTP_204_NO_CONTENT,
)
def set_world_card_visibility(
    data: WorldCardVisibilityRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(
                404,
                "Игра не найдена",
            )

        if game.status not in {"active", "finished"}:
            raise HTTPException(
                409,
                "Управлять видимостью карт можно только в активной или завершённой игре",
            )

        if _game_room_is_closed(db, game.id):
            raise HTTPException(
                409,
                "Игровая комната уже закрыта",
            )

        players = db.scalars(
            select(Player).where(
                Player.game_id == game.id
            )
        ).all()

        current_player = next(
            (
                player
                for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(
                404,
                "Игрок не найден",
            )

        if not current_player.is_host:
            raise HTTPException(
                403,
                "Только ведущий может менять видимость открытых карт",
            )

        proposal = db.scalar(
            select(WorldCardProposal).where(
                WorldCardProposal.game_id == game.id,
                WorldCardProposal.card_type == data.card_type,
                WorldCardProposal.status == "resolved",
                WorldCardProposal.chosen_card_id == data.card_id,
            )
        )

        if proposal is None:
            raise HTTPException(
                404,
                "Открытая карта не найдена",
            )

        proposal.is_hidden = data.is_hidden

        db.add(
            ActionLog(
                game_id=game.id,
                actor_player_id=current_player.id,
                action="world_card_visibility_changed",
                details={
                    "card_type": data.card_type,
                    "card_id": data.card_id,
                    "is_hidden": data.is_hidden,
                },
            )
        )

        db.commit()

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )


@router.post(
    "/api/games/close-room",
    status_code=status.HTTP_204_NO_CONTENT,
)
def close_game_room(
    data: GameJoinRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(404, "Игра не найдена")

        if (
            game.status != "finished"
            or game.current_phase != "finished"
        ):
            raise HTTPException(
                409,
                "Закрыть комнату можно только после завершения игры",
            )

        players = db.scalars(
            select(Player).where(Player.game_id == game.id)
        ).all()

        current_player = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if current_player is None:
            raise HTTPException(404, "Игрок не найден")

        if not current_player.is_host:
            raise HTTPException(
                403,
                "Только ведущий может закрыть комнату",
            )

        if not _game_room_is_closed(db, game.id):
            db.add(
                ActionLog(
                    game_id=game.id,
                    actor_player_id=current_player.id,
                    action="game_room_closed",
                    details={
                        "closed": True,
                    },
                )
            )

            db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get(
    "/api/games/state",
    response_model=GameStateRead,
)
def get_game_state(
    code: str,
    player_name: str,
    db: Session = Depends(get_db),
):
    normalized_code = code.strip().upper()
    normalized_name = player_name.strip().casefold()

    if not normalized_code or not normalized_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Необходимо указать код игры и имя игрока",
        )

    game = db.scalar(
        select(Game).where(Game.code == normalized_code)
    )

    if game is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игра с таким кодом не найдена",
        )

    if game.status == "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Игра ещё не активирована",
        )

    players = db.scalars(
        select(Player)
        .where(Player.game_id == game.id)
        .order_by(Player.id)
    ).all()

    current_player = next(
        (
            player for player in players
            if player.name.casefold() == normalized_name
        ),
        None,
    )

    if current_player is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игрок не найден",
        )

    current_player_action_cards = []
    action_card_reserve_count = 0

    if current_player.is_host:
        action_card_reserve_count = len(
            db.scalars(
                select(ActionCardInstance.id).where(
                    ActionCardInstance.game_id == game.id,
                    ActionCardInstance.owner_player_id.is_(None),
                    ActionCardInstance.is_used.is_(False),
                )
            ).all()
        )
    else:
        owned_instances = db.scalars(
            select(ActionCardInstance)
            .where(
                ActionCardInstance.game_id == game.id,
                ActionCardInstance.owner_player_id == current_player.id,
            )
            .order_by(ActionCardInstance.id)
        ).all()

        current_player_action_cards = [
            PlayerActionCardRead(
                id=instance.id,
                title=instance.definition.title,
                description=instance.definition.description,
                effect_type=instance.definition.effect_type,
                category_key=instance.definition.category_key,
                is_used=instance.is_used,
                require_same_visibility=(
                    instance.definition.require_same_visibility
                ),
            )
            for instance in owned_instances
        ]

    current_player_forced_reveal_category = None

    if (
        game.current_phase == "reveal"
        and not current_player.is_host
        and not current_player.is_eliminated
    ):
        forced_effect = get_pending_forced_reveal(
            db,
            current_player.id,
            game.current_round,
        )

        if forced_effect is not None:
            current_player_forced_reveal_category = (
                forced_effect.category_key
            )

    online_player_ids = _get_online_player_ids(game.id)

    regular_players = [
        player for player in players if not player.is_host
    ]

    can_see_apocalypse = (
        current_player.is_host or game.started_at is not None
    )

    all_cards_assigned = (
        len(regular_players) == game.num_players
        and all(
            get_player_character_card_snapshot(player) is not None
            for player in regular_players
        )
    )

    active_players = [
        player
        for player in regular_players
        if not player.is_eliminated
    ]

    players_revealed_this_round = (
        _get_players_revealed_this_round(
            db,
            game.id,
            game.current_round,
        )
        if game.current_phase == "reveal"
        else set()
    )

    all_players_revealed = (
        game.current_phase == "reveal"
        and bool(active_players)
        and (
            game.current_round > len(CHARACTER_FIELD_DEFINITIONS)
            or all(
                player.id in players_revealed_this_round
                for player in active_players
            )
        )
    )

    current_player_has_voted = False
    votes_submitted = 0
    votes_required = 0
    voting_complete = False
    voting_results_revealed = False
    voting_results = []

    voting_attempt = 1
    runoff_available = False
    allowed_vote_target_ids = []

    if game.current_phase == "voting":
        active_player_ids = {
            player.id for player in active_players
        }

        votes_required = len(active_player_ids)

        runoff_attempt = _get_runoff_attempt(
            db,
            game.id,
            game.current_round,
        )

        voting_attempt = (
            2 if runoff_attempt is not None else 1
        )

        allowed_vote_target_ids = sorted(
            set(runoff_attempt.eligible_target_ids or [])
            if runoff_attempt is not None
            else active_player_ids
        )

        voting_results_revealed = _voting_results_are_revealed(
            db,
            game.id,
            game.current_round,
            runoff_attempt,
        )

        _, voted_player_ids, vote_counts = _get_round_vote_summary(
            db,
            game,
            active_players,
            runoff_attempt,
        )

        votes_submitted = len(voted_player_ids)

        current_player_has_voted = (
            current_player.id in voted_player_ids
        )

        voting_complete = (
            votes_required > 0
            and votes_submitted == votes_required
        )

        highest_vote_count = max(
            vote_counts.values(),
            default=0,
        )

        leading_player_ids = [
            player_id
            for player_id, count in vote_counts.items()
            if (
                count == highest_vote_count
                and highest_vote_count > 0
            )
        ]

        runoff_available = (
            runoff_attempt is None
            and voting_results_revealed
            and len(leading_player_ids) > 1
        )

        if current_player.is_host or voting_results_revealed:
            sorted_players = sorted(
                active_players,
                key=lambda player: (
                    -vote_counts[player.id],
                    player.name.casefold(),
                ),
            )

            voting_results = [
                VotingResultRead(
                    player_id=player.id,
                    player_name=player.name,
                    vote_count=vote_counts[player.id],
                )
                for player in sorted_players
            ]

    last_eliminated_player = max(
        (
            player
            for player in regular_players
            if player.eliminated_round is not None
        ),
        key=lambda player: player.eliminated_round,
        default=None,
    )

    pending_world_proposal = (
        _get_pending_world_card_proposal(db, game.id)
    )

    world_card_proposal_read = None

    if pending_world_proposal is not None:
        eliminated_ids = {
            player.id
            for player in regular_players
            if player.is_eliminated
        }

        proposal_votes = db.scalars(
            select(WorldCardVote).where(
                WorldCardVote.proposal_id
                == pending_world_proposal.id
            )
        ).all()

        voted_ids = {
            vote.player_id for vote in proposal_votes
        }

        options = []

        # Названия вариантов доступны только выбывшим.
        if current_player.is_eliminated and not current_player.is_host:
            model = _get_world_card_model(
                pending_world_proposal.card_type
            )

            cards_by_id = {
                card.id: card
                for card in db.scalars(
                    select(model).where(
                        model.game_id == game.id,
                        model.id.in_(
                            pending_world_proposal.candidate_card_ids
                        ),
                    )
                ).all()
            }

            options = [
                WorldCardOptionRead(
                    id=card_id,
                    title=cards_by_id[card_id].title,
                )
                for card_id in pending_world_proposal.candidate_card_ids
                if card_id in cards_by_id
            ]

        world_card_proposal_read = WorldCardProposalRead(
            id=pending_world_proposal.id,
            target_round=pending_world_proposal.target_round,
            card_type=pending_world_proposal.card_type,
            options=options,
            votes_submitted=len(voted_ids),
            votes_required=len(eliminated_ids),
            current_player_has_voted=(
                current_player.id in voted_ids
            ),
            current_player_can_vote=(
                not current_player.is_host
                and current_player.is_eliminated
                and current_player.id not in voted_ids
            ),
        )

    opened_world_cards = get_opened_world_cards(
        db,
        game.id,
        include_hidden=current_player.is_host,
    )

    return GameStateRead(
        code=game.code,
        status=game.status,
        room_closed=_game_room_is_closed(db, game.id),
        current_phase=game.current_phase,
        current_round=game.current_round,
        num_players=game.num_players,
        joined_players_count=len(regular_players),
        bunker_capacity=max(1, game.end_threshold),
        all_players_revealed=all_players_revealed,

        players=[
            LobbyPlayerRead(
                id=player.id,
                name=player.name,
                is_online=player.id in online_player_ids,
                is_eliminated=player.is_eliminated,
                eliminated_round=player.eliminated_round,

                character_card_label=(
                    get_player_character_card_snapshot(player)["label"]
                    if all_cards_assigned
                    else None
                ),

                has_revealed_this_round=(
                    player.id in players_revealed_this_round
                ),

                revealed_fields=_build_revealed_fields(
                    player,
                    reveal_all=game.current_phase == "finished",
                ),
            )
            for player in regular_players
        ],

        current_player_name=current_player.name,
        current_player_is_host=current_player.is_host,

        apocalypse_text=(
            game.apocalypse_text if can_see_apocalypse else None
        ),

        character_card=(
            _build_effective_character_card(current_player)
            if all_cards_assigned and not current_player.is_host
            else None
        ),

        character_assignments=(
            [
                PlayerCharacterCardRead(
                    player_name=player.name,
                    character_card=_build_effective_character_card(player),
                )
                for player in regular_players
            ]
            if all_cards_assigned and current_player.is_host
            else None
        ),

        current_player_has_voted=current_player_has_voted,
        votes_submitted=votes_submitted,
        votes_required=votes_required,
        voting_complete=voting_complete,
        voting_results_revealed=voting_results_revealed,
        voting_results=voting_results,

        voting_attempt=voting_attempt,
        runoff_available=runoff_available,
        allowed_vote_target_ids=allowed_vote_target_ids,

        last_eliminated_player_name=(
            last_eliminated_player.name
            if last_eliminated_player is not None
            else None
        ),

        ending_text=game.ending_text,
        current_player_action_cards=current_player_action_cards,
        action_card_reserve_count=action_card_reserve_count,
        current_player_forced_reveal_category=(
            current_player_forced_reveal_category
        ),

        world_card_proposal=world_card_proposal_read,
        opened_world_cards=opened_world_cards,
    )


@router.get(
    "/api/games/lobby",
    response_model=GameLobbyRead,
)
def get_game_lobby(
    code: str,
    player_name: str,
    db: Session = Depends(get_db),
):
    normalized_code = code.strip().upper()
    normalized_name = player_name.strip().casefold()

    if not normalized_code or not normalized_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Необходимо указать код игры и имя игрока",
        )

    game = db.scalar(
        select(Game).where(Game.code == normalized_code)
    )

    if game is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игра с таким кодом не найдена",
        )

    if game.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Игра сейчас недоступна",
        )

    if game.current_phase != "lobby":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Игра уже покинула комнату ожидания",
        )

    players = db.scalars(
        select(Player)
        .where(Player.game_id == game.id)
        .order_by(Player.id)
    ).all()

    current_player = next(
        (
            player for player in players
            if player.name.casefold() == normalized_name
        ),
        None,
    )

    if current_player is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игрок не найден. Сначала подключитесь к игре.",
        )

    online_player_ids = _get_online_player_ids(game.id)

    regular_players = [
        player for player in players if not player.is_host
    ]

    return GameLobbyRead(
        code=game.code,
        num_players=game.num_players,
        joined_players_count=len(regular_players),
        players=[
            LobbyPlayerRead(
                id=player.id,
                name=player.name,
                is_online=player.id in online_player_ids,
                is_eliminated=player.is_eliminated,
                eliminated_round=player.eliminated_round,
            )
            for player in regular_players
        ],
        current_player_name=current_player.name,
        current_player_is_host=current_player.is_host,
    )
