from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException, Response, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from auth import (
    create_admin_session,
    get_admin_password,
    require_admin,
    revoke_admin_session,
)
from database import Base, engine, get_db
from models import CharacterCard
from schemas import (
    AdminLoginRequest,
    AdminLoginResponse,
    CharacterCardCreate,
    CharacterCardRead,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_admin_password()
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Local Bunker Game API",
    lifespan=lifespan,
)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}


@app.get("/api/health/db")
def database_health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))

    return {
        "status": "ok",
        "database": "connected",
    }


@app.post("/api/admin/login", response_model=AdminLoginResponse)
def admin_login(data: AdminLoginRequest):
    token = create_admin_session(data.password)

    return AdminLoginResponse(access_token=token)


@app.get("/api/admin/session")
def admin_session_check(
    _: str = Depends(require_admin),
):
    return {"authenticated": True}


@app.post(
    "/api/admin/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
def admin_logout(
    token: str = Depends(require_admin),
):
    revoke_admin_session(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get(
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


@app.post(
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


@app.delete(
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
