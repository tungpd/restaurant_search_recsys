import json
import uuid
import os

import aiohttp
import chainlit as cl
from chainlit.input_widget import TextInput


AGENT_API_URL = os.environ.get("AGENT_API_URL", "http://localhost:8080/invocations")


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
        content=f"Welcome, {customer_name}! I'm your restaurant finder assistant. What kind of dining experience are you looking for today?\n\n*Tip: Click the settings icon to update your profile.*"
    ).send()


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
