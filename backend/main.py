from contextlib import asynccontextmanager

from fastapi import FastAPI
from migrations import run_sqlite_snapshot_migrations

from auth import get_admin_password
from database import Base, engine
from routers.admin import router as admin_router
from routers.character_cards import router as character_cards_router
from routers.gameplay import router as gameplay_router
from routers.games_admin import router as games_admin_router
from routers.health import router as health_router
from routers.action_cards import router as action_cards_router
from routers.action_card_templates import router as action_card_templates_router
from routers.world_card_templates import router as world_card_templates_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    get_admin_password()
    Base.metadata.create_all(bind=engine)
    run_sqlite_snapshot_migrations(engine)
    yield


app = FastAPI(
    title="Local Bunker Game API",
    lifespan=lifespan,
)

app.include_router(health_router)
app.include_router(admin_router)
app.include_router(character_cards_router)
app.include_router(games_admin_router)
app.include_router(gameplay_router)
app.include_router(action_cards_router)
app.include_router(action_card_templates_router)
app.include_router(world_card_templates_router)
