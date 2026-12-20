from fastapi import APIRouter, Request

from ...schemas.generation import GenerationRequest
from ...services.profiles import profiles

router = APIRouter()


@router.get("/health")
async def health(request: Request):
    cfg = request.app.state.generation.config
    return {"provider": cfg["provider"], "profiles": sorted(profiles()),
            "model": cfg.get("codex_model") if cfg["provider"] == "codex" else cfg["openai"]["model"]}


@router.post("/generations")
async def submit(payload: GenerationRequest, request: Request):
    return await request.app.state.generation.submit(payload)


@router.get("/tasks/{task_id}")
async def status(task_id: str, request: Request):
    return await request.app.state.generation.status(task_id)


@router.delete("/tasks/{task_id}")
async def cancel(task_id: str, request: Request):
    return await request.app.state.generation.cancel(task_id)


@router.get("/history")
async def history(job_id: str, request: Request):
    return await request.app.state.generation.history(job_id)
