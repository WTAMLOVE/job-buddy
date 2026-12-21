from fastapi import APIRouter, Request

from ...schemas.generation import GenerationRequest
from ...services.profiles import profiles

router = APIRouter()


@router.get("/health")
async def health(request: Request):
    catalog = request.app.state.models
    mid = catalog.settings()["model_id"]
    model = catalog.model(mid) if mid else None
    return {"provider": catalog.provider(model["provider_id"])["kind"] if model else None,
            "profiles": sorted(profiles()), "model": model["model"] if model else None}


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
