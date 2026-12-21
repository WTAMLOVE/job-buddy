from pydantic import BaseModel, ConfigDict, Field


class PromptUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(max_length=60000)
    revision: str = Field(min_length=1, max_length=64)
