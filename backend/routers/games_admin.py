from copy import deepcopy

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import require_admin
from database import get_db
from models import CharacterCard, Game, Player, utc_now
from schemas import GameCreate, GameDuplicateRequest, GameRead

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

    existing_ids = set(
        db.scalars(
            select(CharacterCard.id).where(
                CharacterCard.id.in_(selected_ids)
            )
        ).all()
    )

    missing_ids = selected_ids - existing_ids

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
