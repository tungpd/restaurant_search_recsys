"""Lightweight tool registry to align with layered architecture.

The orchestrator can register tools by category and toggle inclusion via flags.
"""

from typing import Any, Dict, List, Optional

from loguru import logger


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: List[Any] = []
        self._metadata: List[Dict[str, Any]] = []

    def register(self, tool: Any, *, category: str = "core", enabled: bool = True, description: str | None = None) -> None:
        if not enabled:
            logger.info(f"Skipping disabled tool '{getattr(tool, '__name__', 'unknown')}' in category '{category}'")
            return
        self._tools.append(tool)
        self._metadata.append({
            "name": getattr(tool, "name", getattr(tool, "__name__", "unknown")),
            "category": category,
            "description": description or getattr(tool, "description", ""),
        })
        logger.debug(f"Registered tool '{self._metadata[-1]['name']}' in category '{category}'")

    def list_tools(self) -> List[Any]:
        return list(self._tools)

    def list_metadata(self) -> List[Dict[str, Any]]:
        return list(self._metadata)

    def summary(self) -> Dict[str, Any]:
        return {
            "total": len(self._tools),
            "categories": sorted({meta.get("category", "core") for meta in self._metadata}),
        }
