import asyncio
import json
import os
import shutil
import signal

import httpx

from .providers import GenerationError, api_base_url


async def discover_codex():
    exe = shutil.which("codex")
    if not exe:
        raise GenerationError("找不到 Codex CLI")
    env = os.environ.copy()
    for key in ("OPENAI_API_KEY", "CODEX_API_KEY"):
        env.pop(key, None)
    proc = await asyncio.create_subprocess_exec(
        exe, "app-server", "-c", 'model_provider="openai"',
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, env=env, start_new_session=True)

    async def send(message):
        proc.stdin.write((json.dumps(message) + "\n").encode())
        await proc.stdin.drain()

    async def call(request_id, method, params):
        await send({"id": request_id, "method": method, "params": params})
        while line := await proc.stdout.readline():
            result = json.loads(line)
            if result.get("id") != request_id:
                continue
            if "error" in result:
                raise GenerationError(f"Codex {method} 请求失败")
            return result["result"]
        raise GenerationError("Codex 模型列表进程已退出")

    try:
        async with asyncio.timeout(30):
            await call(1, "initialize", {
                "clientInfo": {"name": "jobbuddy", "version": "1.0.0"},
            })
            await send({"method": "initialized"})
            models = []
            cursor = None
            request_id = 2
            while True:
                params = {"limit": 100, "includeHidden": False}
                if cursor:
                    params["cursor"] = cursor
                result = await call(request_id, "model/list", params)
                for item in result["data"]:
                    if item.get("hidden") or "text" not in item.get("inputModalities", ["text"]):
                        continue
                    efforts = [entry["reasoningEffort"] for entry in item.get("supportedReasoningEfforts", [])]
                    default = item.get("defaultReasoningEffort")
                    models.append({"model": item["model"], "name": item.get("displayName") or item["model"],
                                   "efforts": efforts, "default_effort": default if default in efforts else None})
                cursor = result.get("nextCursor")
                if not cursor:
                    return models
                request_id += 1
    finally:
        if proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await proc.wait()


async def discover_api(provider):
    key = os.getenv(provider["key_env"])
    if not key:
        raise GenerationError("未设置 API Key 环境变量")
    async with httpx.AsyncClient(timeout=20, trust_env=False) as client:
        response = await client.get(api_base_url(provider["base_url"]) + "/models",
                                    headers={"Authorization": "Bearer " + key})
    if not response.is_success:
        raise GenerationError(f"模型列表接口返回 HTTP {response.status_code}")
    models = []
    for item in response.json()["data"]:
        if "text" not in item.get("output_modalities", ["text"]):
            continue
        efforts = []
        default = None
        if provider["kind"] == "deepseek":
            capability = item.get("effort") or {}
            efforts = ["none", *capability.get("supported_levels", [])]
            default = capability.get("default_level")
            if default not in efforts:
                default = None
        models.append({"model": item["id"], "name": item.get("name") or item["id"],
                       "efforts": efforts, "default_effort": default})
    return models


async def discover(provider):
    if provider["kind"] == "codex":
        return await discover_codex()
    return await discover_api(provider)
