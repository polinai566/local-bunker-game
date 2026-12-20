from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
    status,
)
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from auth import (
    create_admin_session,
    require_admin,
    revoke_admin_session,
)
from database import get_db
from models import (
    ActionCardReplacementCard,
    ActionCardTemplate,
    CharacterCard,
    EventCardTemplate,
    Game,
    Player,
    RoomCardTemplate,
)
from schemas import AdminLoginRequest, AdminLoginResponse

router = APIRouter()


@router.post("/api/admin/login", response_model=AdminLoginResponse)
def admin_login(data: AdminLoginRequest):
    token = create_admin_session(data.password)

    return AdminLoginResponse(access_token=token)


@router.get("/api/admin/session")
def admin_session_check(
    _: str = Depends(require_admin),
):
    return {"authenticated": True}


@router.post(
    "/api/admin/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
def admin_logout(
    token: str = Depends(require_admin),
):
    revoke_admin_session(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/admin/clear-card-libraries",
    status_code=status.HTTP_204_NO_CONTENT,
)
def clear_card_libraries(
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    character_card_ids = set(
        db.scalars(
            select(CharacterCard.id)
        ).all()
    )

    # Проверяем, используются ли карточки персонажей
    # в настройках существующих игр.
    game_card_ids = {
        card_id
        for game in db.scalars(
            select(Game)
        ).all()
        for card_id in (game.character_card_ids or [])
    }

    # Проверяем карточки, уже назначенные игрокам.
    player_card_ids = set(
        db.scalars(
            select(Player.character_card_id).where(
                Player.character_card_id.is_not(None)
            )
        ).all()
    )

    # Проверяем карточки, добавленные в качестве
    # источников для эффектов замены характеристик.
    replacement_card_ids = set(
        db.scalars(
            select(ActionCardReplacementCard.character_card_id)
        ).all()
    )

    used_card_ids = character_card_ids & (
        game_card_ids
        | player_card_ids
        | replacement_card_ids
    )

    if used_card_ids:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Очистка отменена: карточки персонажей "
                "используются в существующих играх. "
                "Сначала удалите или перенастройте игры, "
                "в которых они используются."
            ),
        )

    # Удаляем шаблоны всех четырёх библиотек.
    db.execute(delete(ActionCardTemplate))
    db.execute(delete(EventCardTemplate))
    db.execute(delete(RoomCardTemplate))
    db.execute(delete(CharacterCard))

    db.commit()

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )
