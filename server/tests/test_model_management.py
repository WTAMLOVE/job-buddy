import asyncio
import importlib
import json
import sqlite3
import tempfile
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx

from app.main import app
from app.services import models, providers, generation
from app.core import config, database
from app.schemas.models import ProviderInput
from fastapi import HTTPException
profile_service = importlib.import_module("app.services.profiles")

class ModelManagementTests(IsolatedAsyncioTestCase):
    async def test_catalog_cache_and_migration(self):
        with tempfile.TemporaryDirectory() as d:
            data = Path(d)
            (data / "profiles").mkdir()
            (data / "profiles" / "test.md").write_text("# Python 开发")
            (data / "rules.md").write_text("简短")
            (data / "config.toml").write_text((config.ROOT / "examples/config.toml").read_text())
            db = sqlite3.connect(data / "history.db")
            db.execute("CREATE TABLE history(id INTEGER PRIMARY KEY, fingerprint TEXT, job_id TEXT, title TEXT, profile TEXT, provider TEXT, created INTEGER, result TEXT)")
            db.execute("INSERT INTO history VALUES (1,'legacy','legacy','Legacy','test','codex',0,'{}')")
            db.commit()
            db.close()
            calls = []
            discover_calls = []
            async def fake_discover(provider, *_):
                discover_calls.append(provider["kind"])
                if provider["kind"] == "codex":
                    return [{"model":"gpt-test","name":"GPT Test","efforts":["low","high"],"default_effort":"low"}]
                if provider["kind"] == "deepseek":
                    return [{"model":"deepseek-test","name":"DeepSeek Test","efforts":["none","low","high"],"default_effort":"low"}]
                raise providers.GenerationError("mock error")
            async def fake_generate(cfg, payload):
                calls.append(cfg.copy())
                assert "model_id" not in json.loads(payload)["岗位"]
                return {"recommended":"你好","short":"你好","technical":"你好","highlights":[],"gaps":[]}
            with patch.object(config,"DATA",data), patch.object(config,"PROFILES",data/"profiles"), patch.object(database,"DATA",data), patch.object(profile_service,"PROFILES",data/"profiles"), patch.object(generation,"DATA",data), patch.object(models,"discover",fake_discover), patch.object(generation,"generate",fake_generate):
                async with app.router.lifespan_context(app):
                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://127.0.0.1/api/v1/") as c:
                        async def get(path):
                            r=await c.get(path); assert r.status_code==200, r.text; return r.json()
                        async def post(path, body=None, status=200):
                            r=await c.post(path,json=body); assert r.status_code==status, r.text; return r.json()
                        async def put(path, body, status=200):
                            r=await c.put(path,json=body); assert r.status_code==status, r.text; return r.json()
                        assert (await get("settings"))["model_id"]
                        assert (await get("history?job_id=legacy"))[0]["model"] is None
                        assert await get("models?enabled_only=true")
                        assert not discover_calls
                        await post("providers/codex/refresh")
                        assert discover_calls==["codex"]
                        assert await get("models")
                        assert len(discover_calls)==1
                        gpt=next(m for m in await get("models") if m["model"]=="gpt-test")
                        deep=await post("providers",{"name":"Deep","kind":"deepseek","base_url":"https://api.deepseek.com","key_env":"TEST_DEEP_KEY"},201)
                        await post("providers/"+deep["id"]+"/refresh")
                        deepmod=next(m for m in await get("models") if m["model"]=="deepseek-test")
                        await put("settings",{"model_id":gpt["id"],"reasoning_effort":"low"})
                        await put("settings",{"model_id":gpt["id"],"reasoning_effort":"bad"},422)
                        job={"job_id":"1","title":"Backend","description":"Backend Python development","profile":"test"}
                        async def submit(**extra):
                            task=await post("generations",job|extra)
                            for _ in range(100):
                                task=await get("tasks/"+task["task_id"])
                                if task["status"]=="completed": return task
                                await asyncio.sleep(.01)
                            raise AssertionError(task)
                        assert (await submit())["model"]=="gpt-test"
                        assert (await submit())["cached"]
                        assert not (await submit(model_id=gpt["id"],reasoning_effort="high"))["cached"]
                        assert not (await submit(model_id=deepmod["id"],reasoning_effort="none"))["cached"]
                        assert (await submit(model_id=deepmod["id"],reasoning_effort="none"))["cached"]
                        assert len(calls)==3 and calls[-1]["provider"]=="deepseek"
                        assert len(await get("history?job_id=1"))==3
                        explicit_default = await submit(model_id=gpt["id"], reasoning_effort=None)
                        self.assertIsNone(explicit_default["reasoning_effort"])
                        gate = app.state.generation.gate
                        await gate.acquire()
                        try:
                            queued = await post("generations", job | {"force_refresh": True})
                            await put("settings", {"model_id": deepmod["id"], "reasoning_effort": "none"})
                        finally:
                            gate.release()
                        for _ in range(100):
                            state = await get("tasks/" + queued["task_id"])
                            if state["status"] == "completed":
                                break
                            await asyncio.sleep(.01)
                        self.assertEqual(state["status"], "completed")
                        self.assertEqual(calls[-1]["model"], "gpt-test")
                        self.assertEqual(calls[-1]["reasoning_effort"], "low")
                        await put("settings", {"model_id": gpt["id"], "reasoning_effort": "low"})
                        await post("generations",job|{"model_id":gpt["id"],"reasoning_effort":"bad"},422)
                        async def failed(*_): raise providers.GenerationError("fake unavailable")
                        with patch.object(models,"discover",failed):
                            await post("providers/codex/refresh",status=502)
                        assert gpt["id"] in [m["id"] for m in await get("models")]
                        await put("models/"+gpt["id"],{"name":"Edited","enabled":False,"efforts":["low","high"],"default_effort":"low"})
                        assert (await get("settings"))["model_id"] is None
                        await post("generations",job,status=400)
                        await put("settings",{"model_id":deepmod["id"],"reasoning_effort":"none"})
                        manual=await post("models",{"provider_id":deep["id"],"model":"org/custom","name":"Manual","efforts":["low"],"default_effort":"low"},201)
                        assert (await c.delete("models/"+manual["id"])).status_code==204
                        assert (await get("settings"))["model_id"]==deepmod["id"]
                async with app.router.lifespan_context(app):
                    assert app.state.models.settings()["model_id"]==deepmod["id"]
                    assert not any(m["id"]==gpt["id"] for m in app.state.models.models(True))
        print("Backend APIs, migration, cache, history, failure preservation and restart OK")

    async def test_refresh_does_not_overwrite_concurrent_edit(self):
        db = sqlite3.connect(":memory:")
        try:
            catalog = models.ModelService(db, {"provider": "codex"})
            started = asyncio.Event()
            finish = asyncio.Event()

            async def discover(*_):
                started.set()
                await finish.wait()
                return [{"model": "test", "name": "Test", "efforts": [], "default_effort": None}]

            with patch.object(models, "discover", discover):
                refresh = asyncio.create_task(catalog.refresh("codex"))
                await started.wait()
                catalog.put_provider(ProviderInput(name="Renamed", kind="codex"), "codex")
                with self.assertRaises(HTTPException) as duplicate:
                    await catalog.refresh("codex")
                self.assertEqual(duplicate.exception.status_code, 409)
                finish.set()
                with self.assertRaises(HTTPException) as concurrent:
                    await refresh
                self.assertEqual(concurrent.exception.status_code, 409)
                self.assertEqual(catalog.provider("codex")["name"], "Renamed")
                self.assertFalse(any(m["model"] == "test" for m in catalog.models()))
        finally:
            db.close()
