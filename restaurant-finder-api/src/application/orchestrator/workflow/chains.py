import re
from typing import NamedTuple

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import Runnable
from loguru import logger

from src.config import settings
from src.domain.prompts import (
    SEARCH_AGENT_PROMPT,
    ROUTER_PROMPT,
    SIMPLE_RESPONSE_PROMPT,
)
from src.application.orchestrator.workflow.tools import get_orchestrator_tools
from src.infrastructure.model import get_model, ModelType


class PromptMetadata(NamedTuple):
    """Metadata about the prompt used for observability tracing."""
    name: str
    version: str | None
    id: str | None
    arn: str | None


class SearchAgentChainResult(NamedTuple):
    """Result containing the search agent chain and its prompt metadata for tracing."""
    chain: Runnable
    prompt_metadata: PromptMetadata


_search_chain_cache: dict[bool, SearchAgentChainResult] = {}
_router_chain: Runnable | None = None
_simple_response_chain: Runnable | None = None


def _normalize_prompt_variables(text: str) -> str:
    """
    Convert double-brace variables ({{name}}) to LangChain format ({name}).

    Args:
        text: The prompt template text.

    Returns:
        Prompt text compatible with ChatPromptTemplate variable parsing.
    """
    return re.sub(r"\{\{(\w+)\}\}", r"{\1}", text)


def get_search_agent_prompt_metadata() -> PromptMetadata:
    """
    Get metadata about the search agent prompt for observability tracing.

    Returns:
        PromptMetadata with local prompt metadata.
    """
    # Return local metadata for observability tags.
    return PromptMetadata(
        name=SEARCH_AGENT_PROMPT.name,
        version=None,
        id=None,
        arn=None,
    )


def get_search_agent_chain(
    customer_name: str = "Guest",
    include_browser_tools: bool | None = None,
) -> SearchAgentChainResult:
    """
    Create the search agent chain with bound tools for restaurant searching.

    The search agent uses tools for:
    - memory_retrieval_tool: On-demand memory retrieval (preferences, facts, summaries)
    - restaurant_data_tool: Direct HTTP restaurant data retrieval
    - restaurant_explorer_tool: For searching/exploring restaurants via browser (optional)
    - restaurant_research_tool: For detailed restaurant research (optional)

    Tool availability depends on the ENABLE_BROWSER_TOOLS config setting:
    - When False (default): Only core tools are available (faster)
    - When True: Browser-based tools are also available (more comprehensive)

    Memory is retrieved ON-DEMAND via the memory_retrieval_tool rather than
    being pre-loaded into the prompt. This gives the agent control over when
    and what type of memory to retrieve.

    Args:
        customer_name: The customer's name for personalization.
        include_browser_tools: Override for browser tools inclusion.
                              If None, uses ENABLE_BROWSER_TOOLS from config.

    Returns:
        SearchAgentChainResult with:
        - chain: A runnable chain (prompt | model) with tools bound
        - prompt_metadata: Metadata about the prompt for tracing
    """
    # Determine browser tools setting
    use_browser = include_browser_tools if include_browser_tools is not None else settings.ENABLE_BROWSER_TOOLS

    cached = _search_chain_cache.get(use_browser)
    if cached is not None:
        return cached

    logger.info(f"Creating search agent chain (browser_tools={'enabled' if use_browser else 'disabled'})")

    model = get_model(temperature=0.5, model_type=ModelType.ORCHESTRATOR)

    # Get the appropriate tools based on config
    tools = get_orchestrator_tools(include_browser_tools=use_browser)
    tool_names = [t.name for t in tools]

    # Bind the tools to the model
    model = model.bind_tools(tools)

    # Get the search agent prompt and its metadata
    prompt_metadata = get_search_agent_prompt_metadata()

    logger.debug(
        f"Search agent prompt: name={prompt_metadata.name}, "
        f"version={prompt_metadata.version}, tools={tool_names}"
    )

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", _normalize_prompt_variables(SEARCH_AGENT_PROMPT.prompt)),
            MessagesPlaceholder(variable_name="messages"),
        ]
    )

    chain_result = SearchAgentChainResult(
        chain=prompt | model,
        prompt_metadata=prompt_metadata,
    )
    _search_chain_cache[use_browser] = chain_result
    return chain_result


def get_router_chain() -> Runnable:
    """
    Create the router chain for intent classification.

    This is a lightweight chain that classifies user intent into:
    - restaurant_search: User wants to find/search restaurants
    - simple: Greetings, thanks, questions about the assistant
    - off_topic: Unrelated questions

    Uses a fast model for low latency routing decisions.

    Returns:
        A runnable chain (prompt | model) for intent classification.
    """
    global _router_chain
    if _router_chain is not None:
        return _router_chain

    logger.debug("Creating router chain for intent classification")

    # Use the dedicated router model (low temperature for deterministic classification)
    model = get_model(temperature=0.0, model_type=ModelType.ROUTER)

    system_message = ROUTER_PROMPT.prompt

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", system_message),
            MessagesPlaceholder(variable_name="messages"),
        ]
    )

    _router_chain = prompt | model
    return _router_chain


def get_simple_response_chain(customer_name: str = "Guest") -> Runnable:
    """
    Create the simple response chain for non-restaurant queries.

    This chain handles:
    - Greetings and welcomes
    - Thanks and acknowledgments
    - Questions about capabilities
    - Off-topic redirections

    Args:
        customer_name: The customer's name for personalization.

    Returns:
        A runnable chain (prompt | model) for simple responses.
    """
    global _simple_response_chain
    if _simple_response_chain is not None:
        return _simple_response_chain

    logger.debug(f"Creating simple response chain for {customer_name}")

    model = get_model(temperature=0.7, model_type=ModelType.ORCHESTRATOR)

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", _normalize_prompt_variables(SIMPLE_RESPONSE_PROMPT.prompt)),
            MessagesPlaceholder(variable_name="messages"),
        ]
    )

    _simple_response_chain = prompt | model
    return _simple_response_chain
