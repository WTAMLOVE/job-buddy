from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProviderInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["codex", "deepseek", "openai"]
    enabled: bool = True
    base_url: str = ""
    key_env: str = Field(default="", pattern=r"^([A-Za-z_][A-Za-z0-9_]*)?$")
    json_mode: bool = True

    @model_validator(mode="after")
    def check_api(self):
        if self.kind != "codex" and (not self.base_url or not self.key_env):
            raise ValueError("API 服务需要地址和密钥环境变量")
        return self


class ModelInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    provider_id: str
    model: str = Field(min_length=1, max_length=250)
    name: str = Field(min_length=1, max_length=100)
    enabled: bool = True
    efforts: list[str] = Field(default_factory=list, max_length=20)
    default_effort: str | None = None

    @model_validator(mode="after")
    def check_effort(self):
        if any(not level or len(level) > 30 for level in self.efforts):
            raise ValueError("思考级别无效")
        if len(set(self.efforts)) != len(self.efforts):
            raise ValueError("思考级别不能重复")
        if self.default_effort is not None and self.default_effort not in self.efforts:
            raise ValueError("默认思考级别必须在支持列表中")
        return self


class ModelUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    enabled: bool
    efforts: list[str] = Field(default_factory=list, max_length=20)
    default_effort: str | None = None

    @model_validator(mode="after")
    def check_effort(self):
        if (any(not level or len(level) > 30 for level in self.efforts)
                or len(set(self.efforts)) != len(self.efforts)
                or (self.default_effort is not None and self.default_effort not in self.efforts)):
            raise ValueError("思考级别或默认级别无效")
        return self


class DefaultModel(BaseModel):
    model_id: str | None = None
    reasoning_effort: str | None = None
