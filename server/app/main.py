from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api.v1 import generation, profiles
from .core.config import ROOT, load_config
from .core.database import open_database
from .services.generation import GenerationService


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = load_config()
    db = open_database()
    service = GenerationService(config, db)
    app.state.generation = service
    try:
        yield
    finally:
        await service.close()
        db.close()


app = FastAPI(title="JobBuddy", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"])
app.include_router(generation.router, prefix="/api/v1")
app.include_router(profiles.router, prefix="/api/v1")

dist = ROOT / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
