"""
Main entry point for the Restaurant Finder Agent (FastAPI + uvicorn).
"""

import uvicorn

from src.config import settings


def run():
    uvicorn.run(
        "src.infrastructure.api:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        workers=max(1, settings.API_WORKERS),
        timeout_keep_alive=max(1, settings.API_TIMEOUT_KEEP_ALIVE_SECONDS),
        limit_concurrency=max(1, settings.API_LIMIT_CONCURRENCY),
        backlog=max(128, settings.API_BACKLOG),
        reload=False,
    )


if __name__ == "__main__":
    run()
