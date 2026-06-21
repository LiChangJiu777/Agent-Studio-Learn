"""Tool framework for Agent Studio.

Tools are Python scripts that agents can invoke. Built-in tools ship with
the application; custom tools are created via the ToolCreateAgent conversation.
"""

from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel


class ToolSpec(BaseModel):
    """Schema for a tool's input/output specification."""

    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


class BaseTool(ABC):
    """Abstract base class for all tools."""

    @property
    @abstractmethod
    def spec(self) -> ToolSpec:
        """Return the tool's specification."""
        ...

    @abstractmethod
    async def run(self, **kwargs) -> Any:
        """Execute the tool with the given arguments."""
        ...


class ToolRegistry:
    """Registry of all available tools."""

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool):
        """Register a tool."""
        self._tools[tool.spec.name] = tool

    def get(self, name: str) -> BaseTool | None:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_tools(self) -> list[ToolSpec]:
        """List all registered tool specs."""
        return [t.spec for t in self._tools.values()]

    def remove(self, name: str):
        """Remove a tool by name."""
        self._tools.pop(name, None)


# Global tool registry
registry = ToolRegistry()
