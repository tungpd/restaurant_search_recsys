"""
Open-source browser toolkit facade.

This module provides browser tooling with a lightweight HTTP + HTML parser
implementation that supports the subset of tool calls used by the explorer/research
agents:
- navigate_browser
- wait_for_element
- extract_text
- extract_hyperlinks
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

import httpx
from bs4 import BeautifulSoup
from loguru import logger

from src.config import settings


@dataclass
class _SessionState:
    url: str = ""
    html: str = ""
    text: str = ""
    links: list[str] = field(default_factory=list)


class _LocalTool:
    def __init__(self, name: str, handler):
        self.name = name
        self._handler = handler

    async def ainvoke(self, payload: dict[str, Any] | None = None, config: dict | None = None):
        return await self._handler(payload or {}, config or {})

    def bind(self, config: dict[str, Any]):
        async def _bound_handler(payload: dict[str, Any], _: dict[str, Any]):
            return await self._handler(payload, config)

        return _LocalTool(self.name, _bound_handler)


_sessions: dict[str, _SessionState] = {}
_session_lock = asyncio.Lock()
_http_client: httpx.AsyncClient | None = None
_tools: dict[str, _LocalTool] | None = None


def _get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(
                timeout=settings.SEARCH_API_TIMEOUT_SECONDS,
                connect=settings.SEARCH_API_CONNECT_TIMEOUT_SECONDS,
            ),
            limits=httpx.Limits(
                max_connections=max(1, settings.HTTP_MAX_CONNECTIONS),
                max_keepalive_connections=max(1, settings.HTTP_MAX_KEEPALIVE_CONNECTIONS),
            ),
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                )
            },
            follow_redirects=True,
        )
    return _http_client


def _thread_id_from_config(config: dict[str, Any]) -> str:
    configurable = (config or {}).get("configurable", {})
    return str(configurable.get("thread_id", "default-thread"))


async def _get_or_create_session(thread_id: str) -> _SessionState:
    async with _session_lock:
        if thread_id not in _sessions:
            _sessions[thread_id] = _SessionState()
        return _sessions[thread_id]


def _extract_links(soup: BeautifulSoup) -> list[str]:
    links: list[str] = []
    for tag in soup.find_all("a", href=True):
        href = str(tag.get("href", "")).strip()
        if not href:
            continue
        if href.startswith("#") or href.startswith("javascript:"):
            continue
        links.append(href)

    # Preserve order while deduplicating
    seen = set()
    deduped: list[str] = []
    for link in links:
        if link in seen:
            continue
        seen.add(link)
        deduped.append(link)
    return deduped


async def _navigate_browser(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    url = str(payload.get("url", "")).strip()
    if not url:
        raise ValueError("navigate_browser requires 'url'")

    thread_id = _thread_id_from_config(config)
    session = await _get_or_create_session(thread_id)

    logger.debug(f"[browser:{thread_id}] navigate -> {url}")
    response = await _get_http_client().get(url)
    response.raise_for_status()

    html = response.text
    soup = BeautifulSoup(html, "html.parser")

    session.url = str(response.url)
    session.html = html
    session.text = soup.get_text(" ", strip=True)
    session.links = _extract_links(soup)

    return {"url": session.url, "status_code": response.status_code}


async def _wait_for_element(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    selector = str(payload.get("selector", "")).strip()
    if not selector:
        raise ValueError("wait_for_element requires 'selector'")

    thread_id = _thread_id_from_config(config)
    session = await _get_or_create_session(thread_id)

    if not session.html:
        raise RuntimeError("No page loaded for current browser session")

    soup = BeautifulSoup(session.html, "html.parser")
    matched = bool(soup.select(selector))
    if not matched:
        raise TimeoutError(f"Selector not found: {selector}")
    return {"selector": selector, "state": "visible"}


async def _extract_text(payload: dict[str, Any], config: dict[str, Any]) -> str:
    _ = payload
    thread_id = _thread_id_from_config(config)
    session = await _get_or_create_session(thread_id)
    return session.text[:15000]


async def _extract_hyperlinks(payload: dict[str, Any], config: dict[str, Any]) -> list[str]:
    _ = payload
    thread_id = _thread_id_from_config(config)
    session = await _get_or_create_session(thread_id)
    return session.links[:100]


def _build_tools() -> dict[str, _LocalTool]:
    return {
        "navigate_browser": _LocalTool("navigate_browser", _navigate_browser),
        "wait_for_element": _LocalTool("wait_for_element", _wait_for_element),
        "extract_text": _LocalTool("extract_text", _extract_text),
        "extract_hyperlinks": _LocalTool("extract_hyperlinks", _extract_hyperlinks),
    }


def get_browser_toolkit():
    """
    Compatibility shim with previous API.
    """
    return get_browser_tools_by_name()


def get_browser_tools() -> list[_LocalTool]:
    return list(get_browser_tools_by_name().values())


def get_browser_tools_with_config(thread_id: str) -> list[_LocalTool]:
    config = {"configurable": {"thread_id": thread_id}}
    return [tool.bind(config) for tool in get_browser_tools()]


def get_browser_tools_by_name() -> dict[str, _LocalTool]:
    global _tools
    if _tools is None:
        _tools = _build_tools()
        logger.info("Initialized local OSS browser tool facade")
    return _tools


async def cleanup_browser_sessions() -> None:
    global _http_client
    _sessions.clear()
    if _http_client is not None:
        await _http_client.aclose()
        _http_client = None
