import asyncio
import hashlib
import json
import time
from uuid import uuid4

import httpx
from fastapi import HTTPException

from ..core.config import DATA
from ..schemas.generation import GenerationRequest
from .profiles import profiles
from .prompts import prompt_document, system_prompt
from .providers import GenerationError, generate


class GenerationService:
    def __init__(self, config, db, models):
        self.config = config
        self.db = db
        self.models = models
        self.tasks = {}
        self.pending = {}
        self.gate = asyncio.Semaphore(1)

    async def close(self):
        running = list(self.pending.values())
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)

    async def worker(self, state, payload, request, fingerprint, cfg):
        try:
            async with self.gate:
                state["status"] = "running"
                start = time.monotonic()
                async with asyncio.timeout(cfg["timeout_seconds"]):
                    result = await generate(cfg, payload)
                with self.db as db:
                    db.execute("""INSERT INTO history
                        (fingerprint,job_id,title,profile,provider,created,result,model_id,model,reasoning_effort,provider_id)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (fingerprint, request.job_id, request.title,
                        request.profile, cfg["provider"], int(time.time()), json.dumps(result, ensure_ascii=False),
                        cfg["model_id"], cfg["model"], cfg["reasoning_effort"], cfg["provider_id"]))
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


    async def submit(self, request: GenerationRequest):
        profile = profiles().get(request.profile)
        if not profile:
            raise HTTPException(400, "简历不存在，请刷新资料列表")
        content = profile.read_text(encoding="utf-8-sig").strip()
        if not content or content.startswith("请先替换此模板"):
            raise HTTPException(400, "请先填写 data/profiles 下的个人资料并移除模板首行")
        payload = json.dumps({"资料": content, "偏好": prompt_document(DATA, "rules")["content"],
                              "岗位": request.model_dump(exclude={"force_refresh", "job_id", "profile", "model_id", "reasoning_effort"})}, ensure_ascii=False)
        if len(payload) > 60000:
            raise HTTPException(400, "输入过长，请精简个人资料或岗位描述")
        cfg = self.models.resolve(
            request.model_id, request.reasoning_effort, self.config["timeout_seconds"],
            use_default_effort="reasoning_effort" not in request.model_fields_set,
        )
        cfg["system_prompt"] = system_prompt(prompt_document(DATA, "system")["content"])
        fingerprint_config = {key: value for key, value in cfg.items() if key != "key_envs"}
        key = hashlib.sha256(json.dumps([fingerprint_config, request.profile, request.job_id, payload], sort_keys=True).encode()).hexdigest()
        if key in self.pending:
            return self.tasks[self.pending[key].get_name()]
        state = dict(task_id=uuid4().hex, job_id=request.job_id, status="queued", cached=False,
                     **{field: cfg[field] for field in ("provider", "provider_id", "model_id", "model", "reasoning_effort")})
        if not request.force_refresh:
            row = self.db.execute("SELECT result FROM history WHERE fingerprint=? ORDER BY id DESC LIMIT 1",
                                       (key,)).fetchone()
            if row:
                state.update(status="completed", cached=True, result=json.loads(row[0]))
        if not state["cached"] and len(self.pending) >= 10:
            raise HTTPException(429, "队列已满，请稍后再试")
        if len(self.tasks) >= 150:
            del self.tasks[next(k for k, v in self.tasks.items() if v["status"] not in {"queued", "running"})]
        self.tasks[state["task_id"]] = state
        if not state["cached"]:
            task = asyncio.create_task(self.worker(state, payload, request, key, cfg), name=state["task_id"])
            self.pending[key] = task
            task.add_done_callback(lambda _: self.pending.pop(key, None))
        return state


    async def status(self, task_id: str):
        if task_id in self.tasks:
            return self.tasks[task_id]
        raise HTTPException(404, "任务已过期，请重新获取")


    async def cancel(self, task_id: str):
        state = await self.status(task_id)
        for task in self.pending.values():
            if task.get_name() == task_id and task.cancel():
                state.update(status="cancelled")
        return state


    async def history(self, job_id: str):
        rows = self.db.execute("""SELECT title,profile,provider,created,result,model_id,model,reasoning_effort,provider_id FROM history
            WHERE job_id=? ORDER BY id DESC LIMIT 20""", (job_id,))
        return [dict(row) | {"result": json.loads(row["result"])} for row in rows]
