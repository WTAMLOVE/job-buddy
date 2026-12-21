from fastapi import APIRouter

from ...core import config
from ...schemas.prompts import PromptUpdate
from ...services.prompts import OUTPUT_REQUIREMENTS, PromptKind, prompt_document, save_prompt

router = APIRouter(prefix="/prompts", tags=["提示词管理"])


@router.get("")
async def get_prompts():
    return {
        "system": prompt_document(config.DATA, "system"),
        "rules": prompt_document(config.DATA, "rules"),
        "output_requirements": OUTPUT_REQUIREMENTS,
    }


@router.put("/{kind}")
async def update_prompt(kind: PromptKind, payload: PromptUpdate):
    return save_prompt(config.DATA, kind, payload.content, payload.revision)
