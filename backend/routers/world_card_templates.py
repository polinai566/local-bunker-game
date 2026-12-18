from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import require_admin
from database import get_db
from models import EventCardTemplate, RoomCardTemplate

from schemas import (
    WorldCardTemplateCreate,
    WorldCardTemplateRead,
    EventCardTemplatesImport,
    RoomCardTemplatesImport,
)


router = APIRouter()


def _get_templates(db: Session, model):
    return db.scalars(
        select(model).order_by(model.id)
    ).all()


def _create_template(db: Session, model, data):
    template = model(**data.model_dump())

    db.add(template)
    db.commit()
    db.refresh(template)

    return template


def _update_template(
    db: Session,
    model,
    template_id: int,
    data,
    entity_name: str,
):
    template = db.get(model, template_id)

    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{entity_name} не найден",
        )

    for field, value in data.model_dump().items():
        setattr(template, field, value)

    db.commit()
    db.refresh(template)

    return template


def _delete_template(
    db: Session,
    model,
    template_id: int,
    entity_name: str,
):
    template = db.get(model, template_id)

    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{entity_name} не найден",
        )

    db.delete(template)
    db.commit()

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )


def _import_templates(
    db: Session,
    model,
    cards,
    entity_name: str,
):
    imported_ids = [
        card.id for card in cards
    ]

    existing_templates = (
        db.scalars(
            select(model).where(
                model.id.in_(imported_ids)
            )
        ).all()
        if imported_ids
        else []
    )

    existing_by_id = {
        template.id: template
        for template in existing_templates
    }

    new_templates = []
    skipped_count = 0

    for imported in cards:
        values = imported.model_dump(
            exclude={"id"}
        )

        existing = existing_by_id.get(imported.id)

        if existing is not None:
            existing_values = {
                field: getattr(existing, field)
                for field in values
            }

            if existing_values != values:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"{entity_name} с ID {imported.id} "
                        "уже существует, но его содержимое "
                        "отличается."
                    ),
                )

            skipped_count += 1
            continue

        new_templates.append(
            model(
                id=imported.id,
                **values,
            )
        )

    db.add_all(new_templates)

    try:
        db.commit()

    except IntegrityError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Не удалось импортировать {entity_name}: "
                "конфликт ID."
            ),
        ) from exc

    return {
        "created": len(new_templates),
        "skipped": skipped_count,
    }


# =====================================================
# EVENT CARDS
# =====================================================

@router.get(
    "/api/event-card-templates",
    response_model=list[WorldCardTemplateRead],
)
def get_event_card_templates(
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return _get_templates(
        db,
        EventCardTemplate,
    )


@router.post(
    "/api/event-card-templates",
    response_model=WorldCardTemplateRead,
    status_code=status.HTTP_201_CREATED,
)
def create_event_card_template(
    data: WorldCardTemplateCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return _create_template(
        db,
        EventCardTemplate,
        data,
    )


@router.put(
    "/api/event-card-templates/{template_id}",
    response_model=WorldCardTemplateRead,
)
def update_event_card_template(
    template_id: int,
    data: WorldCardTemplateCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return _update_template(
        db,
        EventCardTemplate,
        template_id,
        data,
        "Карта события",
    )


@router.delete(
    "/api/event-card-templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_event_card_template(
    template_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return _delete_template(
        db,
        EventCardTemplate,
        template_id,
        "Карта события",
    )


@router.post("/api/event-card-templates/import")
def import_event_card_templates(
    data: EventCardTemplatesImport,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return _import_templates(
        db,
        EventCardTemplate,
        data.cards,
        "карта события",
    )


# =====================================================
# ROOM CARDS
# =====================================================

@router.get(
    "/api/room-card-templates",
    response_model=list[WorldCardTemplateRead],
)
def get_room_card_templates(
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return _get_templates(
        db,
        RoomCardTemplate,
    )


@router.post(
    "/api/room-card-templates",
    response_model=WorldCardTemplateRead,
    status_code=status.HTTP_201_CREATED,
)
def create_room_card_template(
    data: WorldCardTemplateCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return _create_template(
        db,
        RoomCardTemplate,
        data,
    )


@router.put(
    "/api/room-card-templates/{template_id}",
    response_model=WorldCardTemplateRead,
)
def update_room_card_template(
    template_id: int,
    data: WorldCardTemplateCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return _update_template(
        db,
        RoomCardTemplate,
        template_id,
        data,
        "Карта помещения",
    )


@router.delete(
    "/api/room-card-templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_room_card_template(
    template_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return _delete_template(
        db,
        RoomCardTemplate,
        template_id,
        "Карта помещения",
    )


@router.post("/api/room-card-templates/import")
def import_room_card_templates(
    data: RoomCardTemplatesImport,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return _import_templates(
        db,
        RoomCardTemplate,
        data.cards,
        "карта помещения",
    )
