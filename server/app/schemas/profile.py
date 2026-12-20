from pydantic import BaseModel, Field, field_validator


class ProfileInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    content: str = Field(max_length=60000)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str):
        if value != value.strip(" .") or len(value.encode()) > 240 or any(
            char in '<>:"/\\|?*' or not char.isprintable() for char in value
        ):
            raise ValueError("简历名称无效")
        return value

    @field_validator("content")
    @classmethod
    def valid_content(cls, value: str):
        if not value.strip():
            raise ValueError("请填写简历正文")
        return value


class ProfileUpdate(ProfileInput):
    revision: str
