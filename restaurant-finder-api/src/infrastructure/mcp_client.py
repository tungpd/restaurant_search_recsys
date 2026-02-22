"""
MCP client compatibility shim.

The open-source runtime performs direct HTTP tool integrations and does not depend
on an external MCP gateway.
"""


class UnsupportedMCPClient:
    def __init__(self):
        self.message = (
            "MCP gateway is not used in OSS mode. "
            "Use direct tools in src/application/orchestrator/workflow/tools.py."
        )

    def __repr__(self) -> str:
        return f"UnsupportedMCPClient(message={self.message!r})"


def get_mcp_client() -> UnsupportedMCPClient:
    return UnsupportedMCPClient()


def is_mcp_configured() -> bool:
    return False
