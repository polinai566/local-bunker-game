from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import require_admin
from database import get_db
from models import CharacterCard, Game
from schemas import CharacterCardCreate, CharacterCardRead, CharacterCardsImport

router = APIRouter()


@router.get(
    "/api/character-cards",
    response_model=list[CharacterCardRead],
)
def get_character_cards(
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return db.scalars(
        select(CharacterCard).order_by(CharacterCard.id)
    ).all()


@router.post("/api/character-cards/import")
def import_character_cards(
    data: CharacterCardsImport,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    normalized_cards = []

    for imported_card in data.cards:
        card_id = imported_card["id"]

        if data.version == 1:
            biology_parts = [
                imported_card["gender"].strip(),
                imported_card["age"].strip(),
            ]

            biology = ", ".join(
                part for part in biology_parts if part
            )

            card_values = {
                "label": imported_card["label"],
                "biology": biology,
                "profession": imported_card["profession"],
                "physical_health": imported_card["physical_health"],
                "mental_health": imported_card["mental_health"],
                "character": imported_card["character"],
                "baggage": imported_card["baggage"],
                "hobby": "Не указано",
                "extra": imported_card["extra"],
            }
        else:
            card_values = {
                key: value
                for key, value in imported_card.items()
                if key != "id"
            }

        normalized_cards.append((card_id, card_values))

    card_ids = [
        card_id for card_id, _ in normalized_cards
    ]

    existing_cards = (
        db.scalars(
            select(CharacterCard).where(
                CharacterCard.id.in_(card_ids)
            )
        ).all()
        if card_ids
        else []
    )

    existing_by_id = {
        card.id: card for card in existing_cards
    }

    new_cards = []
    skipped_count = 0

    for card_id, card_values in normalized_cards:
        existing_card = existing_by_id.get(card_id)

        if existing_card is not None:
            existing_values = {
                field: getattr(existing_card, field)
                for field in card_values
            }

            if existing_values != card_values:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Карточка с ID {card_id} уже существует, "
                        "но её содержимое отличается."
                    ),
                )

            skipped_count += 1
            continue

        new_cards.append(
            CharacterCard(
                id=card_id,
                **card_values,
            )
        )

    db.add_all(new_cards)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Не удалось импортировать карточки: конфликт ID.",
        ) from exc

    return {
        "created": len(new_cards),
        "skipped": skipped_count,
    }


@router.post(
    "/api/character-cards",
    response_model=CharacterCardRead,
    status_code=status.HTTP_201_CREATED,
)
def create_character_card(
    card_data: CharacterCardCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    card = CharacterCard(**card_data.model_dump())

    db.add(card)
    db.commit()
    db.refresh(card)

    return card


@router.delete(
    "/api/character-cards/{card_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_character_card(
    card_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    card = db.get(CharacterCard, card_id)

    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Карточка не найдена",
        )

    games = db.scalars(select(Game)).all()

    if any(card_id in (game.character_card_ids or []) for game in games):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Нельзя удалить карточку, которая используется в игре",
        )

    try:
        db.delete(card)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Нельзя удалить карточку, которая используется игроком",
        ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)
