"""Registry initialization and management."""
from app.tools.base import registry
from app.tools.builtin import BUILTIN_TOOLS


def init_tool_registry():
    """Register all built-in tools on startup."""
    for tool in BUILTIN_TOOLS:
        registry.register(tool)
    return registry
