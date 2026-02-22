from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Runtime service identifiers ---
    AGENT_ID: str = Field(
        default="local-agent",
        description="Logical identifier for the local OSS agent runtime.",
    )
    AGENT_API_URL: str = Field(
        default="http://localhost:8080/invocations",
        description="Local API URL used by OSS evaluation tooling.",
    )

    # --- API server runtime configuration ---
    API_HOST: str = Field(
        default="0.0.0.0",
        description="Bind host for the FastAPI/uvicorn server.",
    )
    API_PORT: int = Field(
        default=8080,
        description="Bind port for the FastAPI/uvicorn server.",
    )
    API_WORKERS: int = Field(
        default=1,
        description="Number of uvicorn worker processes.",
    )
    API_TIMEOUT_KEEP_ALIVE_SECONDS: int = Field(
        default=10,
        description="HTTP keep-alive timeout for uvicorn workers.",
    )
    API_LIMIT_CONCURRENCY: int = Field(
        default=256,
        description="Maximum number of concurrent requests accepted by uvicorn.",
    )
    API_BACKLOG: int = Field(
        default=2048,
        description="Socket listen backlog for uvicorn.",
    )
    API_MAX_PROMPT_CHARS: int = Field(
        default=4000,
        description="Maximum accepted prompt length in characters.",
    )
    API_STREAM_HEARTBEAT_SECONDS: int = Field(
        default=15,
        description="SSE heartbeat interval in seconds while waiting for chunks.",
    )
    STARTUP_WARMUP_GRAPH: bool = Field(
        default=True,
        description="Precompile and cache orchestrator graph during startup.",
    )
    STARTUP_WARMUP_MODELS: bool = Field(
        default=True,
        description="Initialize and cache model clients during startup.",
    )

    # --- Model configurations ---
    ORCHESTRATOR_MODEL_ID: str = Field(
        default="openai/gpt-oss-120b",
        description="Groq model for main orchestrator (tool selection, conversation management).",
    )
    EXTRACTION_MODEL_ID: str = Field(
        default="openai/gpt-oss-120b",
        description="Groq model for data extraction tasks (JSON parsing, structured data).",
    )
    ROUTER_MODEL_ID: str = Field(
        default="openai/gpt-oss-120b",
        description="Groq model for router/intent classification (lightweight, fast).",
    )

    # --- Groq API configuration ---
    GROQ_API_KEY: str = Field(
        default="",
        description="API key for Groq (required).",
    )
    GROQ_API_BASE_URL: str = Field(
        default="https://api.groq.com/openai/v1",
        description="Base URL for Groq OpenAI-compatible API.",
    )
    MODEL_TIMEOUT_SECONDS: float = Field(
        default=60.0,
        description="Timeout in seconds for model API calls.",
    )
    MODEL_MAX_RETRIES: int = Field(
        default=2,
        description="Maximum retry attempts for model API calls.",
    )

    # --- Restaurant search API ---
    SEARCH_API_KEY: str = Field(
        default="",
        description="API key for SearchAPI.io (or compatible).",
    )
    SEARCH_API_BASE_URL: str = Field(
        default="https://www.searchapi.io/api/v1/search",
        description="Base URL for restaurant search API.",
    )
    SEARCH_API_TIMEOUT_SECONDS: float = Field(
        default=12.0,
        description="Total timeout (seconds) for outbound restaurant search requests.",
    )
    SEARCH_API_CONNECT_TIMEOUT_SECONDS: float = Field(
        default=3.0,
        description="Connection timeout (seconds) for outbound restaurant search requests.",
    )
    SEARCH_CACHE_ENABLED: bool = Field(
        default=True,
        description="Enable in-process TTL cache for search responses.",
    )
    SEARCH_CACHE_TTL_SECONDS: int = Field(
        default=120,
        description="TTL for cached search responses in seconds.",
    )
    SEARCH_CACHE_MAX_ENTRIES: int = Field(
        default=512,
        description="Maximum number of cached search response entries.",
    )
    HTTP_MAX_CONNECTIONS: int = Field(
        default=100,
        description="Maximum outbound HTTP connections for pooled clients.",
    )
    HTTP_MAX_KEEPALIVE_CONNECTIONS: int = Field(
        default=20,
        description="Maximum keepalive HTTP connections for pooled clients.",
    )
    SEARCH_MAX_IN_FLIGHT_REQUESTS: int = Field(
        default=64,
        description="Maximum concurrent in-flight outbound search requests.",
    )

    # --- Browser Tools Configuration ---
    ENABLE_BROWSER_TOOLS: bool = Field(
        default=False,
        description="Enable optional browser-based tools (disabled by default).",
    )
    MAX_TOOL_CALLS_PER_TURN: int = Field(
        default=4,
        description="Maximum number of tool calls per user turn in the ReAct loop.",
    )

    # --- Guardrails configurations ---
    GUARDRAIL_ENABLED: bool = Field(
        default=True,
        description="Enable or disable guardrails globally.",
    )

    # --- Local memory configuration ---
    MEMORY_BACKEND: str = Field(
        default="sqlite",
        description="Memory backend selector: sqlite (default), redis, or disabled.",
    )
    MEMORY_DB_PATH: str = Field(
        default="./data/memory.db",
        description="Path to local SQLite file for conversation memory.",
    )
    MEMORY_PRELOAD_TOP_K: int = Field(
        default=5,
        description="Number of recent memory items per type to preload in memory hook.",
    )
    MEMORY_PRELOAD_MAX_CHARS: int = Field(
        default=1200,
        description="Maximum characters of memory context injected per request.",
    )
    REDIS_URL: str = Field(
        default="",
        description="Redis URL for short-term memory (e.g., redis://localhost:6379/0).",
    )
    REDIS_TLS: bool = Field(
        default=False,
        description="Enable TLS when connecting to Redis (if supported).",
    )
    QDRANT_URL: str = Field(
        default="",
        description="Qdrant base URL for vector memory (optional, not enabled by default).",
    )
    QDRANT_API_KEY: str = Field(
        default="",
        description="Qdrant API key when auth is enabled (optional).",
    )
    POSTGRES_DSN: str = Field(
        default="",
        description="PostgreSQL DSN for metadata/log storage (optional).",
    )

    # --- Observability configurations ---
    AGENT_OBSERVABILITY_ENABLED: bool = Field(
        default=False,
        description="Enable OpenTelemetry-based observability.",
    )
    OTEL_SERVICE_NAME: str = Field(
        default="restaurant-finder-agent",
        description="Service name for OpenTelemetry tracing attribution.",
    )
    OTEL_EXPORTER_OTLP_ENDPOINT: str = Field(
        default="",
        description="OTLP/gRPC or HTTP endpoint for traces/metrics/logs (optional).",
    )

    # --- Evaluation configurations (disabled in OSS runtime) ---
    EVALUATION_ENABLED: bool = Field(
        default=False,
        description="Agent evaluations are disabled in the open-source runtime.",
    )
    EVALUATION_SAMPLING_RATE: int = Field(
        default=0,
        description="Sampling rate ignored when evaluations are disabled.",
    )
    EVALUATION_OUTPUT_DIR: str = Field(
        default="evaluation_results",
        description="Directory for storing evaluation results.",
    )


settings = Settings()
