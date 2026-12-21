"""Single-turn text generation. No automatic provider fallback."""
import asyncio
import json
import os
import shutil
import signal
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from .prompts import default_system_prompt


class Result(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    recommended: str
    short: str
    technical: str
    highlights: list[str]
    gaps: list[str]

    @field_validator("recommended", "short", "technical")
    @classmethod
    def check_message(cls, value):
        if not 1 <= len(value) <= 180:
            raise ValueError("invalid message length")
        return value

    @field_validator("highlights", "gaps")
    @classmethod
    def check_items(cls, values):
        if len(values) > 5 or any(len(item) > 150 for item in values):
            raise ValueError("invalid evidence")
        return values


class GenerationError(Exception):
    """Only safe, user-facing error messages."""



def codex_environment(key_envs=()):
    env = os.environ.copy()
    for key in ("OPENAI_API_KEY", "CODEX_API_KEY", *key_envs):
        env.pop(key, None)
    return env


async def codex(config, payload):
    exe = shutil.which("codex")
    if not exe:
        raise GenerationError("找不到 codex，请检查 CLI 安装及 PATH")
    env = codex_environment(config.get("key_envs", []))
    with tempfile.TemporaryDirectory(prefix="jobbuddy-") as directory:
        schema = Path(directory, "schema.json")
        output = Path(directory, "answer.json")
        schema.write_text(json.dumps(Result.model_json_schema()), encoding="utf-8")
        args = [exe, "exec", "--skip-git-repo-check", "--ignore-user-config",
                "--ephemeral", "--sandbox", "read-only", "--output-schema",
                schema.name, "-o", output.name]
        if config.get("model"):
            args.extend(["--model", config["model"]])
        if config.get("reasoning_effort"):
            args.extend(["-c", f'model_reasoning_effort={json.dumps(config["reasoning_effort"])}'])
        proc = await asyncio.create_subprocess_exec(
            *args, "-", cwd=directory, env=env, start_new_session=True,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        try:
            await proc.communicate(((config.get("system_prompt") or default_system_prompt()) + "\n" + payload).encode())
        finally:
            if proc.returncode is None:
                # Codex 启动器可能派生额外进程，取消时一起终止。
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                await proc.wait()
        if proc.returncode or not output.exists():
            raise GenerationError("Codex 调用失败，请检查 CLI 版本、登录、模型或额度")
        return output.read_text(encoding="utf-8-sig")


def api_base_url(value):
    base = value.rstrip("/")
    url = urlsplit(base)
    local = url.scheme == "http" and url.hostname in {"127.0.0.1", "localhost", "::1"}
    if (not local and url.scheme != "https") or not url.hostname or url.username or url.query or url.fragment:
        raise GenerationError("请检查 API 地址，远程服务必须使用 HTTPS")
    return base


async def compatible(config, payload):
    settings = config["openai"]
    base = api_base_url(settings["base_url"])
    key = os.getenv(settings["key_env"])
    if not key:
        raise GenerationError("未设置 API Key 环境变量，请设置后重启服务")
    body = {"model": settings["model"], "messages": [
        {"role": "system", "content": config.get("system_prompt") or default_system_prompt()}, {"role": "user", "content": payload}]}
    effort = config.get("reasoning_effort")
    if effort is not None:
        if config["provider"] == "deepseek":
            body["thinking"] = {"type": "disabled" if effort == "none" else "enabled"}
            if effort != "none":
                body["reasoning_effort"] = effort
        else:
            body["reasoning_effort"] = effort
    if settings.get("json_mode"):
        body["response_format"] = {"type": "json_object"}
    async with httpx.AsyncClient(timeout=config["timeout_seconds"], trust_env=False) as client:
        response = await client.post(base + "/chat/completions", json=body,
                                     headers={"Authorization": "Bearer " + key})
    if not response.is_success:
        raise GenerationError(f"API 返回 HTTP {response.status_code}，请检查配置、余额或限流")
    try:
        return response.json()["choices"][0]["message"]["content"]
    except (ValueError, IndexError, KeyError, TypeError):
        raise GenerationError("API 未返回有效的 Chat Completions 结果") from None


PROVIDERS = {"codex": codex, "deepseek": compatible, "openai": compatible}


async def generate(config, payload):
    raw = await PROVIDERS[config["provider"]](config, payload)
    try:
        return Result.model_validate_json(raw).model_dump()
    except (ValidationError, TypeError):
        raise GenerationError("模型输出未通过 JSON 格式或长度校验，请手动重试") from None
