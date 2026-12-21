import asyncio
import importlib
import json
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx

from app.core import config, database
from app.main import app
from app.services import generation
from app.services.prompts import OUTPUT_REQUIREMENTS

profile_service = importlib.import_module("app.services.profiles")


class PromptManagementTests(IsolatedAsyncioTestCase):
    async def test_prompt_edits_apply_to_new_tasks_and_invalidate_cache(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            data = Path(directory)
            profiles = data / "profiles"
            profiles.mkdir()
            (profiles / "test.md").write_text("# 开发经历", encoding="utf-8")
            (data / "rules.md").write_text("既有偏好", encoding="utf-8")

            captured = []

            async def fake_generate(cfg, payload):
                captured.append((cfg["system_prompt"], json.loads(payload)["偏好"]))
                return {"recommended": "你好", "short": "你好", "technical": "你好",
                        "highlights": [], "gaps": []}

            for module, field, value in (
                (config, "DATA", data),
                (config, "PROFILES", profiles),
                (database, "DATA", data),
                (profile_service, "PROFILES", profiles),
                (generation, "DATA", data),
                (generation, "generate", fake_generate),
            ):
                stack.enter_context(patch.object(module, field, value))

            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                             base_url="http://127.0.0.1/api/v1/") as client:
                    original = (await client.get("prompts")).json()
                    self.assertEqual(original["rules"]["content"], "既有偏好")
                    self.assertEqual(original["output_requirements"], OUTPUT_REQUIREMENTS)
                    self.assertEqual(original["system"]["content"], original["system"]["default"])
                    job = {"job_id": "prompt-test", "title": "开发", "profile": "test",
                           "description": "负责 Python 服务开发及维护"}

                    async def submit(**extra):
                        response = await client.post("generations", json=job | extra)
                        self.assertEqual(response.status_code, 200, response.text)
                        return response.json()

                    async def wait(task):
                        for _ in range(100):
                            task = (await client.get("tasks/" + task["task_id"])).json()
                            if task["status"] == "completed":
                                return task
                            await asyncio.sleep(.01)
                        self.fail(str(task))

                    async def edit(kind, content, revision, expected=200):
                        response = await client.put("prompts/" + kind, json={
                            "content": content, "revision": revision,
                        })
                        self.assertEqual(response.status_code, expected, response.text)
                        return response.json()

                    first = await wait(await submit())
                    self.assertFalse(first["cached"])
                    self.assertTrue((await wait(await submit()))["cached"])
                    await edit("system", "", original["system"]["revision"], 422)

                    # Queue a task with the old prompt, then edit both documents.
                    gate = app.state.generation.gate
                    await gate.acquire()
                    try:
                        queued = await submit(force_refresh=True)
                        revised = await edit("system", "自定义生成提示词", original["system"]["revision"])
                        await edit("system", "旧草稿", original["system"]["revision"], 409)
                        await edit("rules", "自定义表达偏好", original["rules"]["revision"])
                    finally:
                        gate.release()
                    await wait(queued)
                    self.assertEqual(captured[-1], captured[0])

                    self.assertFalse((await wait(await submit()))["cached"])
                    self.assertEqual(captured[-1], ("自定义生成提示词\n\n" + OUTPUT_REQUIREMENTS, "自定义表达偏好"))
                    self.assertTrue((await wait(await submit()))["cached"])

                    await edit("system", original["system"]["default"], revised["revision"])
                    self.assertFalse((await wait(await submit()))["cached"])
                    self.assertEqual((data / "prompt.md").read_text(), original["system"]["default"])

            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                             base_url="http://127.0.0.1/api/v1/") as client:
                    self.assertEqual((await client.get("prompts")).json()["rules"]["content"], "自定义表达偏好")
