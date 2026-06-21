"""Built-in tools for Agent Studio."""
from typing import Any
from app.tools.base import BaseTool, ToolSpec


class EchoTool(BaseTool):
    """Simple echo tool for testing purposes."""

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="echo",
            description="回显输入内容，用于测试",
            input_schema={"message": "str"},
            output_schema={"message": "str"},
        )

    async def run(self, **kwargs) -> dict[str, Any]:
        return {"message": kwargs.get("message", "")}


class WebSearchTool(BaseTool):
    """Web search tool. Requires SERP API key for real usage."""

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="web_search",
            description="搜索互联网信息（内置占位，需配置 API Key 后生效）",
            input_schema={"query": "str"},
            output_schema={"results": "list"},
        )

    async def run(self, query: str = "", **kwargs) -> dict[str, Any]:
        # TODO: Integrate with Tavily, SerpAPI, or similar
        return {
            "results": [
                {
                    "title": "Web Search Placeholder",
                    "url": "",
                    "snippet": (
                        f"Web search for '{query}' is not yet configured. "
                        f"Set up a search provider to enable real results."
                    ),
                }
            ]
        }


class CodeExecutorTool(BaseTool):
    """Execute Python code in a sandboxed environment."""

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="code_executor",
            description="在沙箱环境中执行 Python 代码",
            input_schema={"code": "str"},
            output_schema={"result": "str", "error": "str"},
        )

    async def run(self, code: str = "", **kwargs) -> dict[str, Any]:
        # Security: exec with restricted globals
        restricted_globals = {
            "__builtins__": {
                "abs": abs,
                "all": all,
                "any": any,
                "bool": bool,
                "dict": dict,
                "enumerate": enumerate,
                "filter": filter,
                "float": float,
                "format": format,
                "frozenset": frozenset,
                "int": int,
                "isinstance": isinstance,
                "len": len,
                "list": list,
                "map": map,
                "max": max,
                "min": min,
                "pow": pow,
                "range": range,
                "reversed": reversed,
                "round": round,
                "set": set,
                "slice": slice,
                "sorted": sorted,
                "str": str,
                "sum": sum,
                "tuple": tuple,
                "type": type,
                "zip": zip,
            }
        }
        local_vars = {}
        try:
            exec(code, restricted_globals, local_vars)
            return {"result": str(local_vars), "error": ""}
        except Exception as e:
            return {"result": "", "error": f"{type(e).__name__}: {e!s}"}


# All built-in tools
BUILTIN_TOOLS: list[BaseTool] = [
    EchoTool(),
    WebSearchTool(),
    CodeExecutorTool(),
]
