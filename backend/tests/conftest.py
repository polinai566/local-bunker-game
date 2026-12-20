import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, get_db
from models import CharacterCard, Game, Player, utc_now
from auth import require_admin
from routers.gameplay import router as gameplay_router
from routers.games_admin import router as games_admin_router
from routers.action_cards import router as action_cards_router
from routers.action_card_templates import router as action_card_templates_router
from routers.character_cards import router as character_cards_router
from routers.world_card_templates import router as world_card_templates_router
from routers.admin import router as admin_router

test_app = FastAPI()
test_app.include_router(gameplay_router)
test_app.include_router(action_cards_router)
test_app.include_router(action_card_templates_router)
test_app.include_router(character_cards_router)
test_app.include_router(games_admin_router)
test_app.include_router(world_card_templates_router)
test_app.include_router(admin_router)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    test_app.dependency_overrides[get_db] = override_get_db

    with TestClient(test_app) as test_client:
        yield test_client

    test_app.dependency_overrides.clear()


@pytest.fixture
def make_game(db_session):
    def factory(
        phase="voting",
        status="active",
        round_number=1,
    ):
        cards = []

        for index in range(1, 4):
            card = CharacterCard(
                label=f"Персонаж {index}",
                biology="Мужчина, 30 лет",
                profession="Врач",
                physical_health="Здоров",
                mental_health="Стабильное",
                character="Спокойный",
                baggage="Аптечка",
                hobby="Рыбалка",
                extra="Нет",
            )

            db_session.add(card)
            cards.append(card)

        db_session.flush()

        game = Game(
            code="TEST01",
            apocalypse_text="Тестовый апокалипсис",
            num_players=3,
            end_threshold=1,
            status=status,
            current_phase=phase,
            current_round=round_number,
            character_card_ids=[card.id for card in cards],
            endings=[],
            started_at=utc_now(),
            finished_at=(
                utc_now() if status == "finished" else None
            ),
        )

        db_session.add(game)
        db_session.flush()

        host = Player(
            game_id=game.id,
            name="Ведущий",
            is_host=True,
            character_card_id=None,
        )

        players = [
            Player(
                game_id=game.id,
                name=name,
                is_host=False,
                character_card_id=cards[index].id,
                revealed_indices=[],
                is_eliminated=False,
            )
            for index, name in enumerate(
                ["Анна", "Борис", "Вера"]
            )
        ]

        db_session.add(host)
        db_session.add_all(players)
        db_session.commit()

        return game, host, players

    return factory


@pytest.fixture
def admin_client(client):
    test_app.dependency_overrides[require_admin] = (
        lambda: "test-admin"
    )

    yield client

    test_app.dependency_overrides.pop(require_admin, None)
