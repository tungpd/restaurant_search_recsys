"""
FastAPI entrypoint for the Restaurant Finder Agent.

Exposes a `/invocations` endpoint that streams SSE responses using the
existing LangGraph orchestrator + guardrail pipeline.
"""

import asyncio
from typing import AsyncGenerator, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse, JSONResponse
from loguru import logger
from pydantic import BaseModel, Field

from src.application.orchestrator.workflow.agents.restaurant_data_agent import (
    close_restaurant_data_resources,
)
from src.config import settings
from src.domain.identity import sanitize_actor_id
from src.infrastructure.browser import cleanup_browser_sessions
from src.infrastructure.memory import get_memory_provider
from src.infrastructure.observability import get_observability_manager

from src.infrastructure.startup import initialize_infrastructure
from src.infrastructure.streaming import stream_response

app = FastAPI(title="Restaurant Finder API", version="oss")
MemoryCategory = Literal["preferences", "facts", "summaries"]


class InvocationRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=max(32, settings.API_MAX_PROMPT_CHARS))
    customer_name: str = Field(default="Guest", max_length=120)
    conversation_id: str | None = Field(default=None, max_length=200)


class MemoryTotals(BaseModel):
    preferences: int = 0
    facts: int = 0
    summaries: int = 0


class MemoryItem(BaseModel):
    id: int
    category: MemoryCategory
    content: str
    created_at: str
    session_id: str
    source: Literal["current_session", "same_user"]


class MemoryBuckets(BaseModel):
    preferences: list[MemoryItem] = Field(default_factory=list)
    facts: list[MemoryItem] = Field(default_factory=list)
    summaries: list[MemoryItem] = Field(default_factory=list)


class MemorySnapshotResponse(BaseModel):
    actor_id: str
    conversation_id: str
    limit_per_category: int
    totals: MemoryTotals
    memories: MemoryBuckets


@app.on_event("startup")
async def startup_event() -> None:
    logger.info("Application startup initiated (FastAPI mode)")
    results = await initialize_infrastructure()
    logger.info(
        "Startup complete - Observability: {obs}, Guardrails: {gr}".format(
            obs=results.get("observability", {}).get("status", "unknown"),
            gr=results.get("guardrails", {}).get("status", "unknown"),
        )
    )


@app.on_event("shutdown")
async def shutdown_event() -> None:
    logger.info("Application shutdown initiated")
    try:
        memory = get_memory_provider()
        close_fn = getattr(memory, "close", None)
        if callable(close_fn):
            close_fn()
    except Exception as exc:
        logger.warning(f"Failed to close memory provider cleanly: {exc}")

    try:
        await close_restaurant_data_resources()
    except Exception as exc:
        logger.warning(f"Failed to close restaurant data resources cleanly: {exc}")

    try:
        await cleanup_browser_sessions()
    except Exception as exc:
        logger.warning(f"Failed to close browser resources cleanly: {exc}")

    try:
        get_observability_manager().add_span_event("service.shutdown")
    except Exception:
        pass


async def _sse_event_stream(gen: AsyncGenerator[str, None]):
    heartbeat_seconds = max(1, int(settings.API_STREAM_HEARTBEAT_SECONDS))
    iterator = gen.__aiter__()
    try:
        while True:
            try:
                chunk = await asyncio.wait_for(iterator.__anext__(), timeout=heartbeat_seconds)
                # Each chunk is already formatted as `data: ...\n\n`
                yield chunk
            except asyncio.TimeoutError:
                # SSE heartbeat to keep load balancers and clients from timing out idle streams.
                yield ": keep-alive\n\n"
            except StopAsyncIteration:
                break
    finally:
        if hasattr(iterator, "aclose"):
            await iterator.aclose()


@app.post("/invocations")
async def invoke(payload: InvocationRequest):
    user_input = payload.prompt.strip()
    if not user_input:
        raise HTTPException(status_code=400, detail="Missing prompt")

    customer_name = payload.customer_name
    conversation_id = payload.conversation_id

    try:
        gen = stream_response(
            user_input=user_input,
            customer_name=customer_name,
            conversation_id=conversation_id,
        )
        return StreamingResponse(
            _sse_event_stream(gen),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    except asyncio.CancelledError:
        logger.info("Invocation cancelled due to client disconnect")
        raise
    except Exception as e:
        logger.error(f"Invocation failed: {type(e).__name__}: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/memory", response_model=MemorySnapshotResponse)
async def get_memory_snapshot(
    customer_name: str = Query(..., min_length=1, max_length=120),
    conversation_id: str = Query(..., min_length=1, max_length=200),
    limit_per_category: int = Query(10, ge=1, le=50),
):
    actor_id = sanitize_actor_id(customer_name)
    categories: tuple[MemoryCategory, ...] = ("preferences", "facts", "summaries")
    memory = get_memory_provider()

    try:
        raw_snapshot = memory.list_memories_for_ui(
            actor_id=actor_id,
            session_id=conversation_id,
            limit_per_category=limit_per_category,
            categories=categories,
        )
    except Exception as e:
        logger.error(f"Memory snapshot retrieval failed: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="Failed to load memory snapshot") from e

    totals: dict[str, int] = {}
    memories: dict[str, list[MemoryItem]] = {}

    for category in categories:
        category_data = raw_snapshot.get(category, {})
        totals[category] = int(category_data.get("total", 0))
        limited_items = list(category_data.get("items", []))[:limit_per_category]
        memories[category] = [
            MemoryItem(
                id=int(item["id"]),
                category=category,
                content=str(item.get("content", "")),
                created_at=str(item.get("created_at", "")),
                session_id=str(item.get("session_id", "")),
                source=(
                    "current_session"
                    if str(item.get("session_id", "")) == conversation_id
                    else "same_user"
                ),
            )
            for item in limited_items
        ]

    return MemorySnapshotResponse(
        actor_id=actor_id,
        conversation_id=conversation_id,
        limit_per_category=limit_per_category,
        totals=MemoryTotals(**totals),
        memories=MemoryBuckets(**memories),
    )


@app.get("/health")
async def health():
    return {"status": "ok"}
