from pydantic import BaseModel, ConfigDict, Field


class GenerationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    job_id: str = Field(min_length=1, max_length=500)
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(default="", max_length=200)
    description: str = Field(min_length=10, max_length=16000)
    profile: str = Field(max_length=250)
    force_refresh: bool = False
    model_id: str | None = Field(default=None, min_length=1, max_length=250)
    reasoning_effort: str | None = Field(default=None, min_length=1, max_length=30)
