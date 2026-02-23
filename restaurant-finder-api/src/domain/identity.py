"""Identity helpers shared across runtime layers."""

import re


def sanitize_actor_id(name: str) -> str:
    """Format a customer name into an internal actor ID (e.g. ``user:john-doe``)."""
    sanitized = re.sub(r"[^a-zA-Z0-9\-_ ]", "", str(name))
    sanitized = sanitized.replace(" ", "-").lower()
    return f"user:{sanitized or 'guest'}"
