from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import require_admin
from database import get_db
from models import ActionCardTemplate
from schemas import (
    ActionCardTemplateCreate,
    ActionCardTemplateRead,
    ActionCardTemplatesImport,
)

router = APIRouter()


@router.get(
    "/api/action-card-templates",
    response_model=list[ActionCardTemplateRead],
)
def get_action_card_templates(
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    return db.scalars(
        select(ActionCardTemplate).order_by(
            ActionCardTemplate.id
        )
    ).all()


@router.post(
    "/api/action-card-templates",
    response_model=ActionCardTemplateRead,
    status_code=status.HTTP_201_CREATED,
)
def create_action_card_template(
    data: ActionCardTemplateCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    template = ActionCardTemplate(**data.model_dump())

    db.add(template)
    db.commit()
    db.refresh(template)

    return template


@router.put(
    "/api/action-card-templates/{template_id}",
    response_model=ActionCardTemplateRead,
)
def update_action_card_template(
    template_id: int,
    data: ActionCardTemplateCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    template = db.get(ActionCardTemplate, template_id)

    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Шаблон ActionCard не найден",
        )

    for field, value in data.model_dump().items():
        setattr(template, field, value)

    db.commit()
    db.refresh(template)

    return template


@router.delete(
    "/api/action-card-templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_action_card_template(
    template_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    template = db.get(ActionCardTemplate, template_id)

    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Шаблон ActionCard не найден",
        )

    db.delete(template)
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/api/action-card-templates/import")
def import_action_card_templates(
    data: ActionCardTemplatesImport,
    db: Session = Depends(get_db),
    _: str = Depends(require_admin),
):
    imported_ids = [
        template.id
        for template in data.templates
    ]

    existing_templates = (
        db.scalars(
            select(ActionCardTemplate).where(
                ActionCardTemplate.id.in_(imported_ids)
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

    for imported in data.templates:
        values = imported.model_dump(exclude={"id"})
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
                        f"Шаблон с ID {imported.id} уже существует, "
                        "но его содержимое отличается."
                    ),
                )

            skipped_count += 1
            continue

        new_templates.append(
            ActionCardTemplate(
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
            detail="Не удалось импортировать шаблоны: конфликт ID.",
        ) from exc

    return {
        "created": len(new_templates),
        "skipped": skipped_count,
    }
