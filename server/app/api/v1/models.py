from fastapi import APIRouter, Request

from ...schemas.models import DefaultModel, ModelInput, ModelUpdate, ProviderInput

router = APIRouter(tags=["AI 模型管理"])


@router.get("/providers")
async def providers(request: Request):
    return request.app.state.models.providers()


@router.post("/providers", status_code=201)
async def create_provider(payload: ProviderInput, request: Request):
    return request.app.state.models.put_provider(payload)


@router.put("/providers/{provider_id}")
async def update_provider(provider_id: str, payload: ProviderInput, request: Request):
    return request.app.state.models.put_provider(payload, provider_id)


@router.delete("/providers/{provider_id}", status_code=204)
async def delete_provider(provider_id: str, request: Request):
    request.app.state.models.delete_provider(provider_id)


@router.post("/providers/{provider_id}/refresh")
async def refresh(provider_id: str, request: Request):
    return await request.app.state.models.refresh(provider_id)


@router.post("/providers/{provider_id}/test")
async def test_provider(provider_id: str, request: Request):
    return await request.app.state.models.refresh(provider_id, test=True)


@router.get("/models")
async def models(request: Request, enabled_only: bool = False):
    return request.app.state.models.models(enabled_only)


@router.post("/models", status_code=201)
async def add_model(payload: ModelInput, request: Request):
    return request.app.state.models.add_model(payload)


@router.put("/models/{model_id}")
async def update_model(model_id: str, payload: ModelUpdate, request: Request):
    return request.app.state.models.update_model(model_id, payload)


@router.delete("/models/{model_id}", status_code=204)
async def delete_model(model_id: str, request: Request):
    request.app.state.models.delete_model(model_id)


@router.get("/settings")
async def settings(request: Request):
    return request.app.state.models.settings()


@router.put("/settings")
async def update_settings(payload: DefaultModel, request: Request):
    return request.app.state.models.set_default(payload)
