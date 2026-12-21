import hashlib
import json
import os
import shutil
import time
from copy import deepcopy
from uuid import uuid4

from fastapi import HTTPException

from ..schemas.models import DefaultModel, ModelInput, ModelUpdate, ProviderInput
from .model_discovery import discover
from .providers import GenerationError, api_base_url


def model_id(provider_id, model):
    return provider_id + ":" + hashlib.sha256(model.encode()).hexdigest()[:24]


class ModelService:
    def __init__(self, db, legacy):
        self.db = db
        self.refreshing = set()
        db.execute("CREATE TABLE IF NOT EXISTS ai_configuration (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        row = db.execute("SELECT value FROM ai_configuration WHERE id=1").fetchone()
        if row:
            self.state = json.loads(row[0])
        else:
            self.state = {"providers": {}, "models": {}, "settings": {"model_id": None, "reasoning_effort": None}}
            codex = {"name": "Codex CLI", "kind": "codex", "enabled": True,
                     "base_url": "", "key_env": "", "json_mode": True}
            self.state["providers"]["codex"] = codex
            codex_model = legacy.get("codex_model") or ""
            selected = self._add_model("codex", codex_model, codex_model or "Codex 默认模型",
                                       source="legacy" if codex_model else "manual")
            settings = legacy.get("openai")
            if settings:
                kind = "deepseek" if "api.deepseek.com" in settings["base_url"] else "openai"
                self.state["providers"][kind] = {
                    "name": "DeepSeek" if kind == "deepseek" else "OpenAI 兼容 API", "kind": kind,
                    "enabled": legacy["provider"] == "openai" or bool(os.getenv(settings["key_env"])),
                    "base_url": settings["base_url"], "key_env": settings["key_env"], "json_mode": settings.get("json_mode", True)}
                api_model = self._add_model(kind, settings["model"], settings["model"], source="legacy")
                if legacy["provider"] == "openai":
                    selected = api_model
            self.state["settings"]["model_id"] = selected
            self.save()

    def save(self):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO ai_configuration VALUES (1, ?)",
                            (json.dumps(self.state, ensure_ascii=False),))

    def _add_model(self, provider_id, model, name, **extra):
        mid = model_id(provider_id, model)
        self.state["models"][mid] = {"provider_id": provider_id, "model": model, "name": name,
                                    "enabled": True, "efforts": [], "default_effort": None,
                                    "source": "manual", "available": True} | extra
        return mid

    def provider(self, pid):
        item = self.state["providers"].get(pid)
        if item is None:
            raise HTTPException(404, "服务商不存在")
        return item

    def model(self, mid):
        item = self.state["models"].get(mid)
        if item is None:
            raise HTTPException(404, "模型不存在")
        return item

    def providers(self):
        return [{"id": pid, **item,
                 "credential_ready": bool(shutil.which("codex")) if item["kind"] == "codex" else bool(os.getenv(item["key_env"])),
                 "refreshing": pid in self.refreshing} for pid, item in self.state["providers"].items()]

    def models(self, enabled_only=False):
        result = []
        for mid, item in self.state["models"].items():
            provider = self.provider(item["provider_id"])
            if enabled_only and not (provider["enabled"] and item["enabled"] and item["available"]):
                continue
            result.append({"id": mid, **item, "provider_name": provider["name"], "kind": provider["kind"],
                           "provider_enabled": provider["enabled"]})
        return result

    def put_provider(self, payload: ProviderInput, pid=None):
        item = payload.model_dump()
        if item["kind"] == "codex":
            item.update(base_url="", key_env="")
        else:
            try:
                item["base_url"] = api_base_url(item["base_url"])
            except (GenerationError, ValueError) as exc:
                raise HTTPException(422, "API 地址无效或未使用 HTTPS") from exc
        if pid:
            old = self.provider(pid)
            if old["kind"] != item["kind"]:
                raise HTTPException(422, "不能修改服务商类型")
            if (old["base_url"], old["key_env"]) == (item["base_url"], item["key_env"]):
                for key in ("refreshed_at", "refresh_error"):
                    if key in old:
                        item[key] = old[key]
            elif old["kind"] != "codex":
                for model in self.state["models"].values():
                    if model["provider_id"] == pid and model["source"] == "discovered":
                        model["available"] = False
        else:
            pid = uuid4().hex
        self.state["providers"][pid] = item
        if item["kind"] == "codex" and not any(m["provider_id"] == pid for m in self.state["models"].values()):
            self._add_model(pid, "", "Codex 默认模型")
        self.reconcile_default()
        self.save()
        return next(p for p in self.providers() if p["id"] == pid)

    def delete_provider(self, pid):
        self.provider(pid)
        del self.state["providers"][pid]
        self.state["models"] = {mid: item for mid, item in self.state["models"].items() if item["provider_id"] != pid}
        self.reconcile_default()
        self.save()

    def add_model(self, payload: ModelInput):
        self.provider(payload.provider_id)
        mid = model_id(payload.provider_id, payload.model)
        if mid in self.state["models"]:
            raise HTTPException(409, "已有同名模型")
        self.state["models"][mid] = payload.model_dump() | {"source": "manual", "available": True}
        self.save()
        return next(m for m in self.models() if m["id"] == mid)

    def update_model(self, mid, payload: ModelUpdate):
        self.model(mid).update(payload.model_dump())
        self.reconcile_default()
        self.save()
        return next(m for m in self.models() if m["id"] == mid)

    def delete_model(self, mid):
        self.model(mid)
        del self.state["models"][mid]
        self.reconcile_default()
        self.save()

    def settings(self):
        return self.state["settings"].copy()

    def options(self, mid):
        model = self.model(mid)
        provider = self.provider(model["provider_id"])
        if not (model["enabled"] and model["available"] and provider["enabled"]):
            raise HTTPException(400, "所选模型不可用，请刷新配置并重新选择")
        return model, provider

    def reconcile_default(self):
        current = self.settings()
        if current["model_id"]:
            try:
                model, _ = self.options(current["model_id"])
            except HTTPException:
                self.state["settings"] = {"model_id": None, "reasoning_effort": None}
            else:
                if current["reasoning_effort"] not in model["efforts"]:
                    self.state["settings"]["reasoning_effort"] = model["default_effort"]

    def set_default(self, payload: DefaultModel):
        data = payload.model_dump()
        if data["model_id"]:
            model, _ = self.options(data["model_id"])
            if data["reasoning_effort"] is not None and data["reasoning_effort"] not in model["efforts"]:
                raise HTTPException(422, "所选模型不支持该思考级别")
            if data["reasoning_effort"] is None:
                data["reasoning_effort"] = model["default_effort"]
        elif data["reasoning_effort"] is not None:
            raise HTTPException(422, "请先选择模型")
        self.state["settings"] = data
        self.save()
        return self.settings()

    async def refresh(self, pid, *, test=False):
        provider = deepcopy(self.provider(pid))
        if pid in self.refreshing:
            raise HTTPException(409, "服务商正在查询模型")
        self.refreshing.add(pid)
        try:
            discovered = await discover(provider, self.key_envs())
            if self.state["providers"].get(pid) != provider:
                raise HTTPException(409, "服务商已修改，请重新刷新")
            # 先校验完整响应，再更新缓存，避免部分无效数据覆盖旧目录。
            discovered = [ModelInput(provider_id=pid, **item).model_dump(exclude={"provider_id", "enabled"})
                          for item in discovered]
            if test:
                return {"count": len(discovered)}
            found = set()
            for item in discovered:
                mid = model_id(pid, item["model"])
                found.add(mid)
                old = self.state["models"].get(mid)
                if old is None:
                    self._add_model(pid, **item, source="discovered")
                elif old["source"] in {"legacy", "discovered"}:
                    old.update(efforts=item["efforts"], default_effort=item["default_effort"],
                               available=True, source="discovered")
            for mid, item in self.state["models"].items():
                if item["provider_id"] == pid and item["source"] == "discovered":
                    item["available"] = mid in found
            self.state["providers"][pid].update(refreshed_at=int(time.time()), refresh_error=None)
            self.reconcile_default()
            self.save()
            return {"count": len(discovered), "refreshed_at": self.provider(pid)["refreshed_at"]}
        except HTTPException:
            raise
        except Exception as exc:
            message = str(exc) if isinstance(exc, GenerationError) else "模型列表获取失败，请检查网络、凭证或 CLI 版本"
            if not test and self.state["providers"].get(pid) == provider:
                self.state["providers"][pid]["refresh_error"] = message
                self.save()
            raise HTTPException(502, message) from exc
        finally:
            self.refreshing.discard(pid)

    def key_envs(self):
        return sorted({item["key_env"] for item in self.state["providers"].values() if item["key_env"]})

    def resolve(self, mid, effort, timeout, *, use_default_effort=True):
        settings = self.settings()
        mid = mid or settings["model_id"]
        if not mid:
            raise HTTPException(400, "请在模型管理中设置默认模型或选择一个模型")
        model, provider = self.options(mid)
        if effort is None and use_default_effort:
            effort = settings["reasoning_effort"] if mid == settings["model_id"] else model["default_effort"]
        if effort is not None and effort not in model["efforts"]:
            raise HTTPException(422, "所选模型不支持该思考级别")
        config = {"provider": provider["kind"], "provider_id": model["provider_id"], "model_id": mid,
                  "model": model["model"], "reasoning_effort": effort, "timeout_seconds": timeout}
        if provider["kind"] == "codex":
            config["key_envs"] = self.key_envs()
        else:
            config["openai"] = {key: provider[key] for key in ("base_url", "key_env", "json_mode")} | {"model": model["model"]}
        return config
