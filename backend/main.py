import time
import random

from contextlib import asynccontextmanager
from copy import deepcopy
from threading import Lock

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
from models import CharacterCard, Game, Player, Vote, utc_now
from schemas import (
    AdminLoginRequest,
    AdminLoginResponse,
    CharacterCardCreate,
    CharacterCardRead,
    CharacterCardsImport,
    GameCreate,
    GameRead,
    GameDuplicateRequest,
    GameJoinRequest,
    GameJoinResponse,
    LobbyPlayerRead,
    PlayerCharacterCardRead,
    GameLobbyRead,
    GameStateRead,
    RevealCategoryRequest,
    RevealedCardFieldRead,
    CastVoteRequest,
    ResolveVotingRequest,
    VotingResultRead,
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


join_lock = Lock()

_presence_lock = Lock()

PRESENCE_TIMEOUT_SECONDS = 10

CHARACTER_FIELD_DEFINITIONS = [
    ("biology", "Биология"),
    ("profession", "Профессия"),
    ("physical_health", "Физическое здоровье"),
    ("mental_health", "Психологическое здоровье"),
    ("character", "Характер"),
    ("baggage", "Багаж"),
    ("hobby", "Хобби"),
    ("extra", "Дополнительная информация"),
]

_player_last_seen: dict[tuple[int, int], float] = {}


def _cleanup_expired_presence(now: float) -> None:
    expired_keys = [
        key
        for key, last_seen in _player_last_seen.items()
        if now - last_seen >= PRESENCE_TIMEOUT_SECONDS
    ]

    for key in expired_keys:
        del _player_last_seen[key]


def _get_online_player_ids(game_id: int) -> set[int]:
    now = time.monotonic()

    with _presence_lock:
        _cleanup_expired_presence(now)

        return {
            player_id
            for stored_game_id, player_id in _player_last_seen
            if stored_game_id == game_id
        }


def _build_revealed_fields(player: Player):
    if player.character_card is None:
        return []

    revealed_indices = set(player.revealed_indices or [])

    return [
        RevealedCardFieldRead(
            key=key,
            label=label,
            value=getattr(player.character_card, key),
        )
        for index, (key, label) in enumerate(
            CHARACTER_FIELD_DEFINITIONS
        )
        if index in revealed_indices
    ]


def _build_ending_text(game: Game, players: list[Player]) -> str:
    survivor_card_ids = {
        player.character_card_id
        for player in players
        if not player.is_eliminated
        and player.character_card_id is not None
    }

    eliminated_card_ids = {
        player.character_card_id
        for player in players
        if player.is_eliminated
        and player.character_card_id is not None
    }

    for ending in game.endings or []:
        must_include = set(
            ending.get("must_include_card_ids", [])
        )
        must_exclude = set(
            ending.get("must_exclude_card_ids", [])
        )

        if (
            must_include.issubset(survivor_card_ids)
            and must_exclude.issubset(eliminated_card_ids)
        ):
            return ending["text"]

    survivor_names = [
        player.name
        for player in players
        if not player.is_eliminated
    ]

    return (
        "Порог завершения достигнут. "
        f"В бункере остаются: {', '.join(survivor_names) or 'никого'}. "
        "Ни одна из настроенных концовок не подошла."
    )


# Health checks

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


# Admin authentication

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


# Character cards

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


@app.post("/api/character-cards/import")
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


# Games

@app.post(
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


@app.post(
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

    if game.status != "active" or game.current_phase == "finished":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Игра сейчас недоступна",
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

    now = time.monotonic()

    with _presence_lock:
        _cleanup_expired_presence(now)
        _player_last_seen[(game.id, player.id)] = now

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get(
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


@app.post(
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

        if game.num_players < 2:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Для игры необходимо минимум два игрока",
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


@app.post(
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

        existing_card_ids = set(
            db.scalars(
                select(CharacterCard.id).where(
                    CharacterCard.id.in_(card_ids)
                )
            ).all()
        )

        if existing_card_ids != set(card_ids):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Некоторые выбранные карточки больше не существуют",
            )

        random.shuffle(card_ids)

        for player, card_id in zip(regular_players, card_ids):
            player.character_card_id = card_id
            player.revealed_indices = []

        game.current_phase = "character_intro"

        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post(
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


@app.post(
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

        if current_player.character_card is None:
            raise HTTPException(
                status_code=409,
                detail="Карточка персонажа не назначена",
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

        if len(revealed_indices) >= game.current_round:
            raise HTTPException(
                status_code=409,
                detail="Вы уже раскрыли характеристику в этом раунде",
            )

        current_player.revealed_indices = [
            *revealed_indices,
            category_index,
        ]

        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post(
    "/api/games/start-voting",
    status_code=status.HTTP_204_NO_CONTENT,
)
def start_voting(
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
                status_code=404,
                detail="Игра не найдена",
            )

        if game.status != "active" or game.current_phase != "reveal":
            raise HTTPException(
                status_code=409,
                detail="Сейчас нельзя завершить раскрытие",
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

        if not current_player.is_host:
            raise HTTPException(
                status_code=403,
                detail="Только ведущий может начать голосование",
            )

        active_players = [
            player
            for player in players
            if not player.is_host and not player.is_eliminated
        ]

        if not active_players or any(
            len(player.revealed_indices or []) < game.current_round
            for player in active_players
        ):
            raise HTTPException(
                status_code=409,
                detail="Не все игроки раскрыли характеристику этого раунда",
            )

        game.current_phase = "voting"

        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post(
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
            raise HTTPException(
                status_code=404,
                detail="Игра не найдена",
            )

        if (
            game.status != "active"
            or game.current_phase != "voting"
        ):
            raise HTTPException(
                status_code=409,
                detail="Сейчас голосование недоступно",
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
                detail="Ведущий не участвует в голосовании",
            )

        if current_player.is_eliminated:
            raise HTTPException(
                status_code=409,
                detail="Выбывший игрок не может голосовать",
            )

        active_players = [
            player
            for player in players
            if not player.is_host and not player.is_eliminated
        ]

        if len(active_players) < 2:
            raise HTTPException(
                status_code=409,
                detail="Для голосования нужны минимум два активных игрока",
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
                status_code=404,
                detail="Игрок для голосования не найден",
            )

        if target_player.id == current_player.id:
            raise HTTPException(
                status_code=400,
                detail="Нельзя голосовать за себя",
            )

        if target_player.is_host or target_player.is_eliminated:
            raise HTTPException(
                status_code=409,
                detail="Нельзя голосовать за этого участника",
            )

        existing_vote = db.scalar(
            select(Vote).where(
                Vote.game_id == game.id,
                Vote.round == game.current_round,
                Vote.voter_player_id == current_player.id,
            )
        )

        if existing_vote is not None:
            raise HTTPException(
                status_code=409,
                detail="Вы уже проголосовали в этом раунде",
            )

        db.add(
            Vote(
                game_id=game.id,
                round=game.current_round,
                voter_player_id=current_player.id,
                target_player_id=target_player.id,
            )
        )

        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Вы уже проголосовали в этом раунде",
            ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post(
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
            raise HTTPException(
                status_code=404,
                detail="Игра не найдена",
            )

        if (
            game.status != "active"
            or game.current_phase != "voting"
        ):
            raise HTTPException(
                status_code=409,
                detail="Сейчас нельзя подвести итоги голосования",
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

        if not current_player.is_host:
            raise HTTPException(
                status_code=403,
                detail="Только ведущий может объявить результат",
            )

        active_players = [
            player
            for player in players
            if not player.is_host and not player.is_eliminated
        ]

        if len(active_players) < 2:
            raise HTTPException(
                status_code=409,
                detail="Недостаточно активных игроков для голосования",
            )

        active_player_ids = {
            player.id for player in active_players
        }

        round_votes = db.scalars(
            select(Vote).where(
                Vote.game_id == game.id,
                Vote.round == game.current_round,
            )
        ).all()

        votes_by_voter = {}

        for vote in round_votes:
            if vote.voter_player_id not in active_player_ids:
                continue

            if (
                vote.target_player_id not in active_player_ids
                or vote.target_player_id == vote.voter_player_id
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Обнаружен некорректный голос",
                )

            votes_by_voter[vote.voter_player_id] = vote

        if len(votes_by_voter) != len(active_players):
            raise HTTPException(
                status_code=409,
                detail="Ещё не все активные игроки проголосовали",
            )

        vote_counts = {
            player.id: 0
            for player in active_players
        }

        for vote in votes_by_voter.values():
            vote_counts[vote.target_player_id] += 1

        highest_vote_count = max(vote_counts.values())

        leading_player_ids = [
            player_id
            for player_id, count in vote_counts.items()
            if count == highest_vote_count
        ]

        if len(leading_player_ids) == 1:
            eliminated_player_id = leading_player_ids[0]

            if (
                data.tie_break_player_id is not None
                and data.tie_break_player_id != eliminated_player_id
            ):
                raise HTTPException(
                    status_code=422,
                    detail="Для этого голосования выбор при ничьей не нужен",
                )
        else:
            if data.tie_break_player_id not in leading_player_ids:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Ничья. Ведущий должен выбрать одного "
                        "из игроков с наибольшим количеством голосов"
                    ),
                )

            eliminated_player_id = data.tie_break_player_id

        eliminated_player = next(
            player
            for player in active_players
            if player.id == eliminated_player_id
        )

        eliminated_player.is_eliminated = True
        eliminated_player.eliminated_round = game.current_round

        remaining_players = [
            player
            for player in active_players
            if player.id != eliminated_player_id
        ]

        finish_threshold = max(1, game.end_threshold)

        if len(remaining_players) <= finish_threshold:
            game.ending_text = _build_ending_text(game, players)
            game.status = "finished"
            game.current_phase = "finished"
            game.finished_at = utc_now()
        else:
            game.current_round += 1
            game.current_phase = "reveal"

        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get(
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
            player.character_card is not None
            for player in regular_players
        )
    )

    active_players = [
        player
        for player in regular_players
        if not player.is_eliminated
    ]

    all_players_revealed = (
        game.current_phase == "reveal"
        and bool(active_players)
        and all(
            len(player.revealed_indices or []) >= game.current_round
            for player in active_players
        )
    )

    current_player_has_voted = False
    votes_submitted = 0
    votes_required = 0
    voting_complete = False
    voting_results = []

    if game.current_phase == "voting":
        active_player_ids = {
            player.id for player in active_players
        }

        votes_required = len(active_player_ids)

        round_votes = db.scalars(
            select(Vote).where(
                Vote.game_id == game.id,
                Vote.round == game.current_round,
            )
        ).all()

        valid_votes = [
            vote
            for vote in round_votes
            if (
                vote.voter_player_id in active_player_ids
                and vote.target_player_id in active_player_ids
            )
        ]

        voted_player_ids = {
            vote.voter_player_id
            for vote in valid_votes
        }

        votes_submitted = len(voted_player_ids)

        current_player_has_voted = (
            current_player.id in voted_player_ids
        )

        voting_complete = (
            votes_required > 0
            and votes_submitted == votes_required
        )

        if voting_complete:
            vote_counts = {
                player.id: 0
                for player in active_players
            }

            for vote in valid_votes:
                vote_counts[vote.target_player_id] += 1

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

    return GameStateRead(
        code=game.code,
        status=game.status,
        current_phase=game.current_phase,
        current_round=game.current_round,
        num_players=game.num_players,
        joined_players_count=len(regular_players),
        all_players_revealed=all_players_revealed,

        players=[
            LobbyPlayerRead(
                id=player.id,
                name=player.name,
                is_online=player.id in online_player_ids,
                is_eliminated=player.is_eliminated,
                eliminated_round=player.eliminated_round,

                character_card_label=(
                    player.character_card.label
                    if all_cards_assigned
                    and player.character_card is not None
                    else None
                ),

                revealed_fields=_build_revealed_fields(player),
            )
            for player in regular_players
        ],

        current_player_name=current_player.name,
        current_player_is_host=current_player.is_host,

        apocalypse_text=(
            game.apocalypse_text if can_see_apocalypse else None
        ),

        character_card=(
            current_player.character_card
            if all_cards_assigned and not current_player.is_host
            else None
        ),

        character_assignments=(
            [
                PlayerCharacterCardRead(
                    player_name=player.name,
                    character_card=player.character_card,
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
        voting_results=voting_results,

        last_eliminated_player_name=(
            last_eliminated_player.name
            if last_eliminated_player is not None
            else None
        ),

        ending_text=game.ending_text,
    )


@app.get(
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


@app.post(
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


@app.post(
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


@app.post(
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


@app.post(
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


@app.delete(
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
