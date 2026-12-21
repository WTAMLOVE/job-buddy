from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api.v1 import generation, models, profiles, prompts
from .core.config import ROOT, load_config
from .core.database import open_database
from .core.listen import listen_settings
from .services.generation import GenerationService
from .services.models import ModelService


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = load_config()
    db = open_database()
    app.state.models = ModelService(db, config)
    service = GenerationService(config, db, app.state.models)
    app.state.generation = service
    try:
        yield
    finally:
        await service.close()
        db.close()


app = FastAPI(title="JobBuddy", lifespan=lifespan)
host, _ = listen_settings("server")
allowed_hosts = ["127.0.0.1", "localhost", "[::1]"]
if host in {"0.0.0.0", "::"}:
    allowed_hosts = ["*"]
elif host not in allowed_hosts:
    allowed_hosts.append(host)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
app.include_router(generation.router, prefix="/api/v1")
app.include_router(profiles.router, prefix="/api/v1")
app.include_router(models.router, prefix="/api/v1")
app.include_router(prompts.router, prefix="/api/v1")

dist = ROOT / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
