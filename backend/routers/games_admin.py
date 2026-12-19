from copy import deepcopy

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import require_admin
from database import get_db
from models import (
    ActionLog,
    ActionCardReplacementCard,
    CharacterCard,
    Game,
    GameActionCard,
    GameEventCard,
    GameRoomCard,
    Player,
    WorldCardProposal,
    utc_now,
)
from schemas import GameCreate, GameDuplicateRequest, GameRead
from services.game_logic import (
    _build_ending_text,
    get_opened_world_cards,
)

router = APIRouter()


@router.get(
    "/api/games",
    response_model=list[GameRead],
)
def get_games(
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return db.scalars(
        select(Game).order_by(Game.created_at.desc(), Game.id.desc())
    ).all()


def _build_action_card_models(configs):
    return [
        GameActionCard(
            title=card.title,
            description=card.description,
            effect_type=card.effect_type,
            category_key=card.category_key,
            max_copies=card.max_copies,
            require_same_visibility=card.require_same_visibility,
            replacement_cards=[
                ActionCardReplacementCard(
                    character_card_id=card_id,
                )
                for card_id in card.replacement_card_ids
            ],
        )
        for card in configs
    ]


def _build_world_card_models(configs, model):
    return [
        model(
            source_template_id=card.source_template_id,
            title=card.title,
            description=card.description,
        )
        for card in configs
    ]


@router.post(
    "/api/games",
    response_model=GameRead,
    status_code=status.HTTP_201_CREATED,
)
def create_game(
    game_data: GameCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    selected_ids = set(game_data.character_card_ids)

    replacement_ids = {
        card_id
        for card in game_data.action_cards
        for card_id in card.replacement_card_ids
    }

    all_referenced_ids = selected_ids | replacement_ids

    existing_ids = set(
        db.scalars(
            select(CharacterCard.id).where(
                CharacterCard.id.in_(all_referenced_ids)
            )
        ).all()
    )

    missing_ids = all_referenced_ids - existing_ids

    if missing_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Карточки не найдены: {sorted(missing_ids)}",
        )

    game = Game(
        code=game_data.code.upper(),
        apocalypse_text=game_data.apocalypse_text,
        num_players=game_data.num_players,
        end_threshold=game_data.end_threshold,
        character_card_ids=game_data.character_card_ids,
        action_cards=_build_action_card_models(
            game_data.action_cards
        ),
        event_cards=_build_world_card_models(
            game_data.event_cards,
            GameEventCard,
        ),
        room_cards=_build_world_card_models(
            game_data.room_cards,
            GameRoomCard,
        ),
        endings=[
            ending.model_dump()
            for ending in game_data.endings
        ],
    )

    game.players.append(
        Player(
            name="Ведущий",
            is_host=True,
        )
    )

    db.add(game)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Игра с таким кодом уже существует",
        ) from exc

    db.refresh(game)

    return game


@router.put(
    "/api/games/{game_id}",
    response_model=GameRead,
)
def update_game(
    game_id: int,
    game_data: GameCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    game = db.get(Game, game_id)

    if game is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игра не найдена",
        )

    if game.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Редактировать можно только черновики игр",
        )

    # Дополнительная защита от изменения игры, в которой уже появились обычные участники.
    joined_player_id = db.scalar(
        select(Player.id)
        .where(
            Player.game_id == game.id,
            Player.is_host.is_(False),
        )
        .limit(1)
    )

    if joined_player_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Нельзя изменить игру после подключения игроков",
        )

    selected_ids = set(game_data.character_card_ids)

    replacement_ids = {
        card_id
        for card in game_data.action_cards
        for card_id in card.replacement_card_ids
    }

    all_referenced_ids = selected_ids | replacement_ids

    existing_ids = set(
        db.scalars(
            select(CharacterCard.id).where(
                CharacterCard.id.in_(all_referenced_ids)
            )
        ).all()
    )

    missing_ids = all_referenced_ids - existing_ids

    if missing_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Карточки не найдены: {sorted(missing_ids)}",
        )

    game.code = game_data.code.upper()
    game.apocalypse_text = game_data.apocalypse_text
    game.num_players = game_data.num_players
    game.end_threshold = game_data.end_threshold
    game.character_card_ids = game_data.character_card_ids

    game.endings = [
        ending.model_dump()
        for ending in game_data.endings
    ]

    game.action_cards = _build_action_card_models(
        game_data.action_cards
    )

    game.event_cards = _build_world_card_models(
        game_data.event_cards,
        GameEventCard,
    )

    game.room_cards = _build_world_card_models(
        game_data.room_cards,
        GameRoomCard,
    )

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Игра с таким кодом уже существует",
        ) from exc

    db.refresh(game)

    return game


@router.post(
    "/api/games/{game_id}/duplicate",
    response_model=GameRead,
    status_code=status.HTTP_201_CREATED,
)
def duplicate_game(
    game_id: int,
    data: GameDuplicateRequest,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    original = db.get(Game, game_id)

    if original is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Исходная игра не найдена",
        )

    new_game = Game(
        code=data.code.upper(),
        apocalypse_text=original.apocalypse_text,
        num_players=original.num_players,
        end_threshold=original.end_threshold,
        character_card_ids=deepcopy(original.character_card_ids),
        endings=deepcopy(original.endings),

        status="draft",
        current_round=0,
        current_phase="lobby",
        ending_text=None,
        started_at=None,
        finished_at=None,

        action_cards=[
            GameActionCard(
                title=card.title,
                description=card.description,
                effect_type=card.effect_type,
                category_key=card.category_key,
                max_copies=card.max_copies,
                require_same_visibility=card.require_same_visibility,
                replacement_cards=[
                    ActionCardReplacementCard(
                        character_card_id=item.character_card_id,
                        character_card_snapshot=deepcopy(
                            item.character_card_snapshot
                        ),
                    )
                    for item in card.replacement_cards
                ],
            )
            for card in original.action_cards
        ],

        event_cards=[
            GameEventCard(
                source_template_id=card.source_template_id,
                title=card.title,
                description=card.description,
            )
            for card in original.event_cards
        ],

        room_cards=[
            GameRoomCard(
                source_template_id=card.source_template_id,
                title=card.title,
                description=card.description,
            )
            for card in original.room_cards
        ],
    )

    new_game.players.append(
        Player(
            name="Ведущий",
            is_host=True,
        )
    )

    db.add(new_game)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Игра с таким кодом уже существует",
        ) from exc

    db.refresh(new_game)

    return new_game


@router.post(
    "/api/games/{game_id}/activate",
    response_model=GameRead,
)
def activate_game(
    game_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    game = db.get(Game, game_id)

    if game is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игра не найдена",
        )

    if game.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Активировать можно только игру со статусом draft",
        )

    active_game = db.scalar(
        select(Game).where(Game.status == "active")
    )

    if active_game is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Другая игра уже активна",
        )

    game.status = "active"
    db.commit()
    db.refresh(game)

    return game


@router.post(
    "/api/games/{game_id}/finish",
    response_model=GameRead,
)
def finish_game(
    game_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    game = db.get(Game, game_id)

    if game is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игра не найдена",
        )

    if game.status == "finished":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Игра уже завершена",
        )

    # При принудительном завершении активной партии обязательно рассчитываем итоговую концовку.
    if game.status == "active":
        players = db.scalars(
            select(Player)
            .where(Player.game_id == game.id)
            .order_by(Player.id)
        ).all()

        game.ending_text = _build_ending_text(
            game,
            players,
            get_opened_world_cards(db, game.id),
        )

        host = next(
            (
                player
                for player in players
                if player.is_host
            ),
            None,
        )

        # Закрываем все ожидающие голосования за мировые карты.
        pending_proposals = db.scalars(
            select(WorldCardProposal).where(
                WorldCardProposal.game_id == game.id,
                WorldCardProposal.status == "pending",
            )
        ).all()

        for proposal in pending_proposals:
            proposal.status = "resolved"
            proposal.resolved_at = utc_now()

            db.add(
                ActionLog(
                    game_id=game.id,
                    actor_player_id=(
                        host.id if host is not None else None
                    ),
                    action="world_card_vote_cancelled",
                    details={
                        "card_type": proposal.card_type,
                        "round": proposal.target_round,
                        "candidate_card_ids": (
                            proposal.candidate_card_ids
                        ),
                        "reason": "game_finished",
                    },
                )
            )

    game.status = "finished"
    game.current_phase = "finished"
    game.finished_at = utc_now()

    db.commit()
    db.refresh(game)

    return game


@router.delete(
    "/api/games/{game_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_game(
    game_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    game = db.get(Game, game_id)

    if game is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игра не найдена",
        )

    db.delete(game)
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
