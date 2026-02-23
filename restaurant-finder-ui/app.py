import json
import os
import uuid
from typing import Any
from urllib.parse import urlparse, urlunparse

import aiohttp
import chainlit as cl
from chainlit.action import Action
from chainlit.input_widget import TextInput


AGENT_API_URL = os.environ.get("AGENT_API_URL", "http://localhost:8080/invocations")


def _derive_api_base_url(invocations_url: str) -> str:
    parsed = urlparse(invocations_url)
    if not parsed.scheme or not parsed.netloc:
        base = invocations_url.rstrip("/")
        if base.endswith("/invocations"):
            return base[: -len("/invocations")]
        return base

    path = parsed.path.rstrip("/")
    if path.endswith("/invocations"):
        path = path[: -len("/invocations")]

    return urlunparse((parsed.scheme, parsed.netloc, path, "", "", "")).rstrip("/")


AGENT_API_BASE_URL = _derive_api_base_url(AGENT_API_URL)
MEMORY_API_URL = f"{AGENT_API_BASE_URL}/memory"


@cl.on_settings_update
async def settings_update(settings):
    """Handle settings updates."""
    cl.user_session.set("customer_name", settings.get("customer_name", "Guest"))

    await cl.Message(
        content=f"Settings updated! Welcome, {settings.get('customer_name', 'Guest')}! Ready to find your perfect restaurant."
    ).send()


@cl.on_chat_start
async def on_chat_start():
    """Initialize the chat session with settings."""
    settings = await cl.ChatSettings(
        [
            TextInput(
                id="customer_name",
                label="Your Name",
                placeholder="Enter your name",
                initial="Guest"
            ),
        ]
    ).send()

    cl.user_session.set("customer_name", settings.get("customer_name", "Guest"))

    conversation_id = str(uuid.uuid4())
    cl.user_session.set("conversation_id", conversation_id)

    customer_name = settings.get("customer_name", "Guest")
    await cl.Message(
        content=(
            f"Welcome, {customer_name}! I'm your restaurant finder assistant. "
            "What kind of dining experience are you looking for today?\n\n"
            "*Tip: Click the settings icon to update your profile, or use "
            "**View Memory** to inspect saved user memory.*"
        ),
        actions=[
            cl.Action(
                name="view_memory",
                payload={"limit_per_category": 10},
                label="View Memory",
                tooltip="Show saved memory for this user and session",
            )
        ],
    ).send()


def _truncate_text(text: str, max_chars: int = 220) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_chars:
        return cleaned
    return f"{cleaned[:max_chars].rstrip()}..."


def _format_memory_panel(snapshot: dict[str, Any]) -> str:
    categories = ("preferences", "facts", "summaries")
    totals = snapshot.get("totals", {})
    memories = snapshot.get("memories", {})

    actor_id = str(snapshot.get("actor_id", "unknown"))
    conversation_id = str(snapshot.get("conversation_id", "unknown"))
    total_count = sum(int(totals.get(category, 0)) for category in categories)

    lines = [
        "## User Memory",
        f"- **Actor:** `{actor_id}`",
        f"- **Conversation:** `{conversation_id}`",
        f"- **Stored entries:** `{total_count}`",
        "",
    ]

    if total_count == 0:
        lines.append("No memory stored yet for this user/session.")
        return "\n".join(lines)

    for category in categories:
        category_items = memories.get(category, [])
        category_total = int(totals.get(category, 0))
        lines.append(f"### {category.title()} ({category_total})")

        if not category_items:
            lines.append("- _No entries_")
            lines.append("")
            continue

        for item in category_items:
            created_at = str(item.get("created_at", "unknown"))
            source = str(item.get("source", "same_user"))
            source_label = "current session" if source == "current_session" else "same user"
            content = _truncate_text(str(item.get("content", "")))
            lines.append(f"- `{created_at}` [{source_label}] {content}")

        lines.append("")

    return "\n".join(lines).rstrip()


async def _fetch_memory_snapshot(
    customer_name: str,
    conversation_id: str,
    limit_per_category: int = 10,
) -> dict[str, Any]:
    timeout = aiohttp.ClientTimeout(total=20)
    params = {
        "customer_name": customer_name,
        "conversation_id": conversation_id,
        "limit_per_category": str(limit_per_category),
    }
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(MEMORY_API_URL, params=params) as response:
            response.raise_for_status()
            data = await response.json()
            if not isinstance(data, dict):
                raise ValueError("Invalid memory response format")
            return data


@cl.action_callback("view_memory")
async def on_view_memory(action: Action):
    customer_name = cl.user_session.get("customer_name", "Guest")
    conversation_id = cl.user_session.get("conversation_id")

    if not conversation_id:
        await cl.Message(
            content="Unable to load memory: missing conversation ID. Start a new chat session."
        ).send()
        return

    limit_per_category = 10
    if isinstance(action.payload, dict):
        try:
            limit_per_category = int(action.payload.get("limit_per_category", 10))
        except (TypeError, ValueError):
            limit_per_category = 10

    try:
        snapshot = await _fetch_memory_snapshot(
            customer_name=customer_name,
            conversation_id=conversation_id,
            limit_per_category=limit_per_category,
        )
        formatted = _format_memory_panel(snapshot)
        panel = cl.Text(
            name="User Memory",
            content=formatted,
            display="side",
        )
        await cl.Message(content=formatted, elements=[panel]).send()
    except aiohttp.ClientResponseError as e:
        await cl.Message(content=f"Failed to load memory snapshot (HTTP {e.status}).").send()
    except aiohttp.ClientError:
        await cl.Message(
            content="Connection Error: Could not reach the API memory endpoint."
        ).send()
    except Exception as e:
        await cl.Message(content=f"Failed to load memory snapshot: {e}").send()


async def _local_sse_lines(payload):
    """Yield SSE lines from the local HTTP API."""
    timeout = aiohttp.ClientTimeout(total=120)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(
            AGENT_API_URL,
            json=payload,
            headers={"Content-Type": "application/json"},
        ) as response:
            response.raise_for_status()
            line_buffer = ""
            async for chunk_bytes in response.content.iter_any():
                line_buffer += chunk_bytes.decode("utf-8", errors="replace")
                while "\n" in line_buffer:
                    line, line_buffer = line_buffer.split("\n", 1)
                    yield line.strip()


@cl.on_message
async def on_message(message: cl.Message):
    """Handle incoming messages by calling the OSS API service."""
    customer_name = cl.user_session.get("customer_name", "Guest")
    conversation_id = cl.user_session.get("conversation_id")

    msg = cl.Message(content="")
    await msg.send()

    await _invoke_agent(msg, message.content, customer_name, conversation_id)


async def _invoke_agent(
    msg: cl.Message,
    user_input: str,
    customer_name: str,
    conversation_id: str,
):
    """Invoke the agent via local HTTP API."""
    payload = {
        "prompt": user_input,
        "customer_name": customer_name,
        "conversation_id": conversation_id,
    }

    full_response = ""

    lines = _local_sse_lines(payload)

    try:
        async for line in lines:
            if not line or not line.startswith("data: "):
                continue

            json_str = line[6:]
            try:
                data = json.loads(json_str)

                # Handle nested SSE format
                if isinstance(data, str) and data.startswith("data: "):
                    data = json.loads(data[6:].strip())

                if isinstance(data, dict):
                    if "chunk" in data:
                        chunk = data["chunk"]
                        await msg.stream_token(chunk)
                        full_response += chunk

                    elif "error" in data:
                        msg.content = f"Error: {data['error']}"
                        await msg.update()
                        return

            except json.JSONDecodeError:
                continue

        msg.content = full_response if full_response else "No response received."
        await msg.update()

    except aiohttp.ClientResponseError as e:
        msg.content = f"API Error: {e.status}"
        await msg.update()
    except aiohttp.ClientError:
        msg.content = "Connection Error: Could not connect to the local API. Please ensure the API server is running."
        await msg.update()
    except Exception:
        msg.content = "An unexpected error occurred. Please try again."
        await msg.update()
    finally:
        # Ensure the SSE generator is closed to avoid GeneratorExit warnings
        if hasattr(lines, "aclose"):
            await lines.aclose()


if __name__ == "__main__":
    from chainlit.cli import run_chainlit
    run_chainlit(__file__)
