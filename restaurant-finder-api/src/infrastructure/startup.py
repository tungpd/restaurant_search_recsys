"""
Application startup initialization.

Handles initialization of infrastructure components like memory, guardrails,
and observability before the application starts accepting requests.
"""

from loguru import logger

from src.application.orchestrator.workflow.graph import create_orchestrator_graph
from src.config import settings
from src.infrastructure.guardrails import get_guardrail_manager
from src.infrastructure.memory import get_memory_provider
from src.infrastructure.model import ModelType, get_model
from src.infrastructure.observability import initialize_observability


_startup_complete: bool = False


async def initialize_infrastructure() -> dict:
    """
    Initialize all infrastructure components on application startup.

    This function is idempotent - calling it multiple times will only
    initialize components once.

    Initializes:
    - Observability (OpenTelemetry)
    - Guardrails (local moderation)

    Returns:
        Dictionary with initialization status for each component.
    """
    global _startup_complete

    if _startup_complete:
        logger.debug("Infrastructure already initialized, skipping")
        return {"status": "already_initialized"}

    logger.info("Initializing application infrastructure...")

    results = {
        "observability": {"status": "pending"},
        "guardrails": {"status": "pending"},
        "memory": {"status": "pending"},
        "warmup": {"status": "pending"},
    }

    # Initialize Observability (no-op if OTEL not installed)
    try:
        logger.info("Initializing observability...")
        observability_manager = initialize_observability(
            service_name=settings.OTEL_SERVICE_NAME,
            enabled=settings.AGENT_OBSERVABILITY_ENABLED,
        )
        results["observability"] = {
            "status": "success" if observability_manager.enabled else "disabled",
            "service_name": settings.OTEL_SERVICE_NAME,
            "enabled": observability_manager.enabled,
        }
    except Exception as e:
        logger.error(f"Failed to initialize observability: {e}")
        results["observability"] = {
            "status": "error",
            "error": str(e),
        }

    # Initialize Guardrails (local implementation)
    try:
        logger.info("Initializing guardrails (local)...")
        guardrail_manager = get_guardrail_manager()
        guardrail_info = guardrail_manager.create_or_get_guardrail()
        results["guardrails"] = {
            "status": "success",
            "guardrail_id": guardrail_info.get("id", "local"),
            "guardrail_version": guardrail_info.get("version", "local"),
        }
    except Exception as e:
        logger.error(f"Failed to initialize guardrails: {e}")
        results["guardrails"] = {
            "status": "error",
            "error": str(e),
        }

    # Initialize memory provider
    try:
        logger.info("Initializing memory provider...")
        memory = get_memory_provider()
        results["memory"] = {
            "status": "success",
            "backend": type(memory).__name__,
        }
    except Exception as e:
        logger.error(f"Failed to initialize memory provider: {e}")
        results["memory"] = {
            "status": "error",
            "error": str(e),
        }

    # Optional warmup for lower p95 latency on first requests
    warmup_errors: list[str] = []
    try:
        if settings.STARTUP_WARMUP_MODELS:
            logger.info("Warming model clients...")
            get_model(model_type=ModelType.ROUTER, temperature=0.0)
            get_model(model_type=ModelType.ORCHESTRATOR, temperature=0.5)

        if settings.STARTUP_WARMUP_GRAPH:
            logger.info("Warming orchestrator graph...")
            await create_orchestrator_graph()

        results["warmup"] = {"status": "success"}
    except Exception as e:
        msg = str(e)
        warmup_errors.append(msg)
        logger.warning(f"Startup warmup failed (continuing): {msg}")
        results["warmup"] = {"status": "error", "errors": warmup_errors}

    _startup_complete = True
    logger.info("Infrastructure initialization complete")

    return results


def is_initialized() -> bool:
    """Check if infrastructure has been initialized."""
    return _startup_complete
