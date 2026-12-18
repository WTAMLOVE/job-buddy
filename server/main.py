import asyncio
import hashlib
import json
import secrets
import shutil
import sqlite3
import time
import tomllib
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import httpx
import uvicorn
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from providers import GenerationError, PROVIDERS, SYSTEM, generate

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PROFILES = DATA / "profiles"
TOKEN = DATA / "pairing.txt"
tasks = {}
pending = {}
gate = asyncio.Semaphore(1)


def profiles():
    return {p.stem: p for p in PROFILES.glob("*.md") if p.is_file() and not p.is_symlink()}


@asynccontextmanager
async def lifespan(app):
    PROFILES.mkdir(parents=True, exist_ok=True)
    for target in [DATA / "config.toml", DATA / "rules.md", PROFILES / "default.md"]:
        if not target.exists():
            shutil.copyfile(ROOT / "examples" / target.name, target)
    if not TOKEN.exists():
        TOKEN.write_text(secrets.token_urlsafe(32), encoding="ascii")
    app.state.token = TOKEN.read_text(encoding="ascii").strip()
    if len(app.state.token) < 32:
        raise ValueError("配对令牌无效")
    config = tomllib.loads((DATA / "config.toml").read_text(encoding="utf-8-sig"))
    if config["provider"] not in PROVIDERS or not 1 <= config["timeout_seconds"] <= 300:
        raise ValueError("检查 provider 和 timeout_seconds")
    app.state.config = config
    db = sqlite3.connect(DATA / "history.db")
    db.row_factory = sqlite3.Row
    app.state.db = db
    db.execute("""CREATE TABLE IF NOT EXISTS history(
        id INTEGER PRIMARY KEY, fingerprint TEXT, job_id TEXT, title TEXT,
        profile TEXT, provider TEXT, created INTEGER, result TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS lookup ON history(fingerprint)")
    print(f"JobBuddy 配对令牌文件 {TOKEN}")
    try:
        yield
    finally:
        running = list(pending.values())
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)
        db.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


async def authorize(authorization: str = Header(default="")):
    if not secrets.compare_digest(authorization.encode(), ("Bearer " + app.state.token).encode()):
        raise HTTPException(401, "请在油猴菜单重新配对")


api = APIRouter(prefix="/api/v1", dependencies=[Depends(authorize)])


class Request(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    job_id: str = Field(min_length=1, max_length=500)
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(default="", max_length=200)
    description: str = Field(min_length=10, max_length=16000)
    profile: str = Field(max_length=250)
    force_refresh: bool = False


@api.get("/health")
async def health():
    cfg = app.state.config
    return {"provider": cfg["provider"], "profiles": sorted(profiles()),
            "model": cfg.get("codex_model") if cfg["provider"] == "codex" else cfg["openai"]["model"]}


async def worker(state, payload, request, fingerprint):
    try:
        async with gate:
            state["status"] = "running"
            start = time.monotonic()
            cfg = app.state.config
            async with asyncio.timeout(cfg["timeout_seconds"]):
                result = await generate(cfg, payload)
            with app.state.db as db:
                db.execute("""INSERT INTO history
                    (fingerprint,job_id,title,profile,provider,created,result)
                    VALUES(?,?,?,?,?,?,?)""", (fingerprint, request.job_id, request.title,
                    request.profile, cfg["provider"], int(time.time()), json.dumps(result, ensure_ascii=False)))
            state.update(status="completed", result=result, elapsed_ms=int((time.monotonic()-start)*1000))
    except GenerationError as exc:
        state.update(status="failed", error=str(exc))
    except (TimeoutError, httpx.TimeoutException):
        state.update(status="failed", error="生成超时，请检查网络或调整超时设置")
    except asyncio.CancelledError:
        state.update(status="cancelled")
        raise
    except Exception:
        state.update(status="failed", error="生成失败，请检查本地配置、网络及磁盘权限")


@api.post("/generations")
async def submit(request: Request):
    profile = profiles().get(request.profile)
    if not profile:
        raise HTTPException(400, "简历不存在，请刷新资料列表")
    content = profile.read_text(encoding="utf-8-sig").strip()
    if not content or content.startswith("请先替换此模板"):
        raise HTTPException(400, "请先填写 data/profiles 下的个人资料并移除模板首行")
    payload = json.dumps({"资料": content, "偏好": (DATA / "rules.md").read_text(encoding="utf-8-sig"),
                          "岗位": request.model_dump(exclude={"force_refresh", "job_id", "profile"})}, ensure_ascii=False)
    if len(payload) > 60000:
        raise HTTPException(400, "输入过长，请精简个人资料或岗位描述")
    cfg = app.state.config
    key = hashlib.sha256(json.dumps([SYSTEM, cfg, request.profile, request.job_id, payload]).encode()).hexdigest()
    if key in pending:
        return tasks[pending[key].get_name()]
    state = dict(task_id=uuid4().hex, job_id=request.job_id, status="queued", cached=False)
    if not request.force_refresh:
        row = app.state.db.execute("SELECT result FROM history WHERE fingerprint=? ORDER BY id DESC LIMIT 1",
                                   (key,)).fetchone()
        if row:
            state.update(status="completed", cached=True, result=json.loads(row[0]))
    if not state["cached"] and len(pending) >= 10:
        raise HTTPException(429, "队列已满，请稍后再试")
    if len(tasks) >= 150:
        del tasks[next(k for k, v in tasks.items() if v["status"] not in {"queued", "running"})]
    tasks[state["task_id"]] = state
    if not state["cached"]:
        task = asyncio.create_task(worker(state, payload, request, key), name=state["task_id"])
        pending[key] = task
        task.add_done_callback(lambda _: pending.pop(key, None))
    return state


@api.get("/tasks/{task_id}")
async def status(task_id: str):
    if task_id in tasks:
        return tasks[task_id]
    raise HTTPException(404, "任务已过期，请重新获取")


@api.delete("/tasks/{task_id}")
async def cancel(task_id: str):
    state = await status(task_id)
    for task in pending.values():
        if task.get_name() == task_id and task.cancel():
            state.update(status="cancelled")
    return state


@api.get("/history")
async def history(job_id: str):
    rows = app.state.db.execute("""SELECT title,profile,provider,created,result FROM history
        WHERE job_id=? ORDER BY id DESC LIMIT 20""", (job_id,))
    return [dict(row) | {"result": json.loads(row["result"])} for row in rows]


app.include_router(api)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=18765, access_log=False)
