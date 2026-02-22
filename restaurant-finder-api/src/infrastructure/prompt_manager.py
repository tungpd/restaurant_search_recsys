"""
Local prompt manager for OSS deployments.

Provides a backward-compatible API surface backed by a local JSON registry so
callers can keep using Prompt / PromptManager without cloud dependencies.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loguru import logger


_PROMPT_STORE_PATH = Path("./data/prompts_registry.json")


def _load_store() -> dict[str, Any]:
    if not _PROMPT_STORE_PATH.exists():
        return {"prompts": {}}
    try:
        return json.loads(_PROMPT_STORE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"prompts": {}}


def _save_store(store: dict[str, Any]) -> None:
    _PROMPT_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _PROMPT_STORE_PATH.write_text(json.dumps(store, indent=2), encoding="utf-8")


@dataclass
class Prompt:
    name: str
    prompt: str

    @property
    def variables(self) -> list[str]:
        pattern = r"\{\{(\w+)\}\}"
        seen = set()
        variables = []
        for var in re.findall(pattern, self.prompt):
            if var in seen:
                continue
            seen.add(var)
            variables.append(var)
        return variables

    @property
    def metadata(self) -> dict | None:
        # Backed by the local prompt registry.
        manager = PromptManager()
        return manager.get_prompt(self.name)

    def format(self, **kwargs) -> str:
        missing = set(self.variables) - set(kwargs.keys())
        if missing:
            raise ValueError(f"Missing required variables: {missing}")

        rendered = self.prompt
        for key, value in kwargs.items():
            rendered = rendered.replace(f"{{{{{key}}}}}", str(value))
        return rendered


class PromptManager:
    """
    Local JSON-backed prompt registry.
    """

    @staticmethod
    def extract_variables(prompt_text: str) -> list[dict]:
        pattern = r"\{\{(\w+)\}\}"
        seen = set()
        result = []
        for var in re.findall(pattern, prompt_text):
            if var in seen:
                continue
            seen.add(var)
            result.append({"name": var})
        return result

    def get_or_create_prompt(self, name: str, prompt_text: str, description: str = "") -> dict:
        store = _load_store()
        prompts = store.setdefault("prompts", {})
        existing = prompts.get(name)

        if existing and existing.get("prompt_text") == prompt_text:
            return existing

        version = int(existing.get("version", 0)) + 1 if existing else 1
        record = {
            "id": name,
            "arn": f"local://prompt/{name}",
            "version": version,
            "name": name,
            "description": description or f"Local prompt: {name}",
            "prompt_text": prompt_text,
            "variables": [v["name"] for v in self.extract_variables(prompt_text)],
        }
        prompts[name] = record
        _save_store(store)
        logger.info(f"Stored local prompt '{name}' version={version}")
        return record

    def get_prompt(self, name: str) -> dict | None:
        return _load_store().get("prompts", {}).get(name)

    def delete_prompt(self, prompt_id: str) -> bool:
        store = _load_store()
        prompts = store.get("prompts", {})
        if prompt_id not in prompts:
            return False
        prompts.pop(prompt_id, None)
        _save_store(store)
        return True
