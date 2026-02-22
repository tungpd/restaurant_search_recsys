"""Test configuration and fixtures."""

import os
import tempfile
import pytest


@pytest.fixture
def temp_db_path():
    """Create a temporary database path for testing."""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        temp_path = f.name
    yield temp_path
    # Cleanup
    if os.path.exists(temp_path):
        os.unlink(temp_path)


@pytest.fixture
def temp_memory_dir():
    """Create a temporary directory for memory database."""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield temp_dir


@pytest.fixture(autouse=True)
def reset_global_singletons():
    """Reset process-level singletons/caches before each test for isolation."""
    import src.application.orchestrator.workflow.graph as graph_module
    import src.infrastructure.memory as memory_module
    import src.infrastructure.model as model_module
    import src.infrastructure.startup as startup_module

    memory_module._memory_instance = None
    startup_module._startup_complete = False
    graph_module._graph_instance = None
    graph_module._graph_lock = None
    model_module._build_model.cache_clear()

    yield

    memory_module._memory_instance = None
    startup_module._startup_complete = False
    graph_module._graph_instance = None
    graph_module._graph_lock = None
    model_module._build_model.cache_clear()
