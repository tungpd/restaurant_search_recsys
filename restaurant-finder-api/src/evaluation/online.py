"""
Local online-evaluation configuration manager.

Stores continuous evaluation policies in a local JSON registry.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.config import settings
from src.evaluation.client import BUILTIN_EVALUATORS, EvaluationClient


ONLINE_EVALUATORS = BUILTIN_EVALUATORS.copy()
_CONFIG_PATH = Path("evaluation_results/online_configs.json")


def _load_configs() -> dict:
    if not _CONFIG_PATH.exists():
        return {"configs": []}
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"configs": []}


def _save_configs(payload: dict) -> None:
    _CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    _CONFIG_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")


@dataclass
class OnlineEvalConfig:
    config_id: str
    config_name: str
    agent_id: str
    sampling_rate: int
    evaluators: list[str]
    status: str
    created_at: Optional[datetime] = None


class OnlineEvaluationManager:
    def __init__(self, region: Optional[str] = None):
        _ = region
        self._eval_client = EvaluationClient()

    async def setup_online_evaluation(
        self,
        agent_id: str,
        config_name: Optional[str] = None,
        sampling_rate: int = 10,
        evaluators: Optional[list[str]] = None,
        include_custom: bool = True,
        description: Optional[str] = None,
    ) -> OnlineEvalConfig:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        config_name = config_name or f"restaurant_finder_eval_{timestamp}"
        eval_list = evaluators or ONLINE_EVALUATORS.copy()
        if include_custom:
            eval_list.extend(self._eval_client.create_all_custom_evaluators().values())

        config = {
            "config_id": f"local-config-{timestamp}",
            "config_name": config_name,
            "agent_id": agent_id,
            "sampling_rate": int(sampling_rate),
            "evaluators": eval_list,
            "status": "ENABLED",
            "description": description or "Local online evaluation config",
            "created_at": datetime.now().isoformat(),
        }

        payload = _load_configs()
        payload.setdefault("configs", []).append(config)
        _save_configs(payload)

        return OnlineEvalConfig(
            config_id=config["config_id"],
            config_name=config["config_name"],
            agent_id=config["agent_id"],
            sampling_rate=config["sampling_rate"],
            evaluators=config["evaluators"],
            status=config["status"],
            created_at=datetime.fromisoformat(config["created_at"]),
        )

    def get_configuration(self, config_id: str) -> dict:
        for config in _load_configs().get("configs", []):
            if config.get("config_id") == config_id:
                return config
        raise ValueError(f"Configuration not found: {config_id}")

    def list_configurations(self) -> list[dict]:
        return _load_configs().get("configs", [])

    def delete_configuration(self, config_id: str) -> bool:
        payload = _load_configs()
        before = len(payload.get("configs", []))
        payload["configs"] = [c for c in payload.get("configs", []) if c.get("config_id") != config_id]
        _save_configs(payload)
        return len(payload["configs"]) < before

    def pause_configuration(self, config_id: str) -> bool:
        payload = _load_configs()
        for config in payload.get("configs", []):
            if config.get("config_id") == config_id:
                config["status"] = "PAUSED"
                _save_configs(payload)
                return True
        return False

    def resume_configuration(self, config_id: str) -> bool:
        payload = _load_configs()
        for config in payload.get("configs", []):
            if config.get("config_id") == config_id:
                config["status"] = "ENABLED"
                _save_configs(payload)
                return True
        return False


async def setup_online_evaluation(
    agent_id: Optional[str] = None,
    sampling_rate: int = 10,
    evaluators: Optional[list[str]] = None,
    include_custom: bool = True,
) -> OnlineEvalConfig:
    manager = OnlineEvaluationManager()
    return await manager.setup_online_evaluation(
        agent_id=agent_id or settings.AGENT_ID or "local-agent",
        sampling_rate=sampling_rate,
        evaluators=evaluators,
        include_custom=include_custom,
    )


def print_config_details(config: dict) -> None:
    print("\n" + "-" * 50)
    print(f"Config ID:     {config.get('config_id', 'N/A')}")
    print(f"Config Name:   {config.get('config_name', 'N/A')}")
    print(f"Agent ID:      {config.get('agent_id', 'N/A')}")
    print(f"Status:        {config.get('status', 'N/A')}")
    print(f"Sampling Rate: {config.get('sampling_rate', 'N/A')}%")
    print(f"Evaluators:    {len(config.get('evaluators', []))}")


async def main():
    parser = argparse.ArgumentParser(description="Manage local online evaluation configs")
    parser.add_argument("--agent-id", default=None)
    parser.add_argument("--sampling-rate", type=int, default=10)
    parser.add_argument("--config-name", default=None)
    parser.add_argument("--no-custom", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--get", metavar="CONFIG_ID")
    parser.add_argument("--delete", metavar="CONFIG_ID")
    parser.add_argument("--pause", metavar="CONFIG_ID")
    parser.add_argument("--resume", metavar="CONFIG_ID")
    args = parser.parse_args()

    manager = OnlineEvaluationManager()

    if args.list:
        for config in manager.list_configurations():
            print_config_details(config)
        return
    if args.get:
        print_config_details(manager.get_configuration(args.get))
        return
    if args.delete:
        print("deleted" if manager.delete_configuration(args.delete) else "not found")
        return
    if args.pause:
        print("paused" if manager.pause_configuration(args.pause) else "not found")
        return
    if args.resume:
        print("resumed" if manager.resume_configuration(args.resume) else "not found")
        return

    config = await manager.setup_online_evaluation(
        agent_id=args.agent_id or settings.AGENT_ID or "local-agent",
        config_name=args.config_name,
        sampling_rate=args.sampling_rate,
        include_custom=not args.no_custom,
    )
    print(f"Created local config: {config.config_id}")


if __name__ == "__main__":
    asyncio.run(main())
