import json
import os
import tempfile
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx

from app.services import model_discovery, providers


class ProviderTests(IsolatedAsyncioTestCase):
    async def test_codex_discovery_and_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            cli = Path(directory) / "codex"
            cli.write_text(r'''#!/usr/bin/python3
import json, os, sys
from pathlib import Path
assert "FAKE_MODEL_KEY" not in os.environ
if "app-server" in sys.argv:
    for line in sys.stdin:
        req = json.loads(line)
        if req["method"] == "initialize":
            print(json.dumps({"id": req["id"], "result": {}}), flush=True)
        elif req["method"] == "model/list":
            page = req["params"].get("cursor")
            item = {"model": "gpt-2" if page else "gpt-1", "displayName": "GPT",
                    "supportedReasoningEfforts": [{"reasoningEffort": "low"}, {"reasoningEffort": "high"}],
                    "defaultReasoningEffort": "low"}
            print(json.dumps({"id": req["id"], "result": {"data": [item], "nextCursor": None if page else "2"}}), flush=True)
else:
    assert sys.argv[sys.argv.index("--model")+1] == "gpt-1"
    assert 'model_reasoning_effort="high"' in sys.argv
    assert sys.stdin.read().startswith("custom prompt\n")
    Path(sys.argv[sys.argv.index("-o")+1]).write_text('{"recommended":"ok","short":"ok","technical":"ok","highlights":[],"gaps":[]}')
''')
            cli.chmod(0o700)
            with patch.dict(os.environ, {"FAKE_MODEL_KEY": "fake"}), patch("shutil.which", return_value=str(cli)):
                result = await model_discovery.discover_codex(["FAKE_MODEL_KEY"])
                self.assertEqual([m["model"] for m in result], ["gpt-1", "gpt-2"])
                self.assertEqual(result[0]["efforts"], ["low", "high"])
                data = await providers.generate({"provider": "codex", "model": "gpt-1",
                                                 "reasoning_effort": "high", "key_envs": ["FAKE_MODEL_KEY"],
                                                 "system_prompt": "custom prompt"}, "test")
                self.assertEqual(data["recommended"], "ok")

    async def test_deepseek_discovery_and_thinking_parameters(self):
        seen = []
        def respond(request):
            self.assertEqual(request.headers["Authorization"], "Bearer fake")
            if request.url.path == "/models":
                return httpx.Response(200, json={"data": [{"id": "deepseek-test",
                    "effort": {"supported_levels": ["low", "high"], "default_level": "high"}}]})
            body = json.loads(request.content)
            seen.append(body)
            return httpx.Response(200, json={"choices": [{"message": {"content":
                '{"recommended":"ok","short":"ok","technical":"ok","highlights":[],"gaps":[]}'}}]})

        client = httpx.AsyncClient
        def mock_client(**kwargs):
            return client(transport=httpx.MockTransport(respond), **kwargs)
        provider = {"kind": "deepseek", "base_url": "https://example.com", "key_env": "FAKE_MODEL_KEY"}
        with patch.dict(os.environ, {"FAKE_MODEL_KEY": "fake"}), patch("httpx.AsyncClient", mock_client):
            models = await model_discovery.discover_api(provider)
            self.assertEqual(models[0]["efforts"], ["none", "low", "high"])
            config = {"provider": "deepseek", "openai": provider | {"model": "deepseek-test", "json_mode": True},
                      "timeout_seconds": 5, "system_prompt": "custom prompt"}
            await providers.generate(config | {"reasoning_effort": "none"}, "test")
            await providers.generate(config | {"reasoning_effort": "high"}, "test")
            await providers.generate(config | {"provider": "openai", "reasoning_effort": "low"}, "test")
            self.assertEqual(seen[0]["thinking"], {"type": "disabled"})
            self.assertNotIn("reasoning_effort", seen[0])
            self.assertEqual(seen[1]["thinking"], {"type": "enabled"})
            self.assertEqual(seen[1]["reasoning_effort"], "high")
            self.assertNotIn("thinking", seen[2])
            self.assertEqual(seen[2]["reasoning_effort"], "low")
            self.assertTrue(all(body["messages"][0]["content"] == "custom prompt" for body in seen))
