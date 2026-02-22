"""
Lightweight, local guardrails (regex/offensive-word/PII filtering).
"""

import re
from dataclasses import dataclass
from loguru import logger

from src.config import settings


_OFFENSIVE = ["kill", "bomb", "suicide", "hate", "racist", "sex", "porn"]
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+?\d[\d\s().-]{6,}")


@dataclass
class GuardrailResult:
    allowed: bool
    action: str = "allow"  # allow | block | modify | skip | error
    output: str | None = None


class GuardrailManager:
    def __init__(self):
        self.id = "local"
        self.version = "local"

    def create_or_get_guardrail(self) -> dict:
        return {"id": self.id, "version": self.version}


_manager: GuardrailManager | None = None


def get_guardrail_manager() -> GuardrailManager:
    global _manager
    if _manager is None:
        _manager = GuardrailManager()
    return _manager


def _contains_offensive(text: str) -> bool:
    lower = text.lower()
    return any(term in lower for term in _OFFENSIVE)


def _mask_pii(text: str) -> str:
    text = _EMAIL_RE.sub("[email]", text)
    text = _PHONE_RE.sub("[phone]", text)
    return text


def apply_input_guardrail(user_input: str) -> GuardrailResult:
    if not settings.GUARDRAIL_ENABLED:
        return GuardrailResult(True, action="skip")

    if _contains_offensive(user_input):
        return GuardrailResult(False, action="block")

    sanitized = _mask_pii(user_input)
    if sanitized != user_input:
        return GuardrailResult(True, action="modify", output=sanitized)

    return GuardrailResult(True)


def apply_output_guardrail(model_output: str) -> GuardrailResult:
    if not settings.GUARDRAIL_ENABLED:
        return GuardrailResult(True, action="skip", output=model_output)

    masked = _mask_pii(model_output)
    if _contains_offensive(masked):
        logger.info("Output blocked by guardrail")
        return GuardrailResult(False, action="block", output="")

    if masked != model_output:
        return GuardrailResult(True, action="modify", output=masked)

    return GuardrailResult(True, output=model_output)


def get_blocked_input_message() -> str:
    return (
        "I'm sorry, but I can't process that request. "
        "I'm here to help you find great restaurants! "
        "Please ask me about dining options, cuisines, or restaurant recommendations."
    )


def get_blocked_output_message() -> str:
    return (
        "I apologize, but I cannot provide that information. "
        "Let me help you find a wonderful restaurant instead!"
    )
