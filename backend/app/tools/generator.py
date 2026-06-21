"""AI-powered tool code generator.

Takes a natural language description and generates a Python tool
that implements the BaseTool interface.
"""

from typing import Any
from langchain_core.messages import SystemMessage, HumanMessage
from app.engine.llm import get_llm

GENERATION_PROMPT = """你是一个 Python 代码生成器。根据用户描述生成一个工具类。

要求：
1. 工具类必须继承 BaseTool（from app.tools.base import BaseTool, ToolSpec）
2. 实现 spec 属性（返回 ToolSpec 实例）和 run 方法
3. run 方法必须是 async def
4. 使用中文注释
5. 只输出 Python 代码，不要额外解释
6. 代码中不要包含 if __name__ 块
7. 确保代码语法正确，可以直接运行
8. 自由使用任何第三方库（如 aiohttp、httpx、requests、pillow 等），安装时会自动处理依赖
9. 环境变量通过 os.environ.get() 读取
10. description 用单引号加 JSON 格式清晰描述输入输出（注意用单引号避免 JSON 双引号冲突）：
    '功能：xxx。输入：{"参数名": "含义"}。返回：{"字段名": "含义"}'

输出格式：
```python
from typing import Any
from app.tools.base import BaseTool, ToolSpec

class MyTool(BaseTool):
    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="tool_name",
            description="工具描述",
            input_schema={...},
            output_schema={...},
        )

    async def run(self, **kwargs) -> Any:
        # 实现逻辑
        return result
```
"""


async def generate_tool_code(
    description: str,
    name_hint: str | None = None,
    provider: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Generate a Python tool from a natural language description.

    Args:
        description: What the tool should do.
        name_hint: Optional suggestion for the tool name.
        provider: LLM provider override.
        model: LLM model override.

    Returns:
        Dict with name, description, source_code, input_schema, output_schema.
    """
    llm = get_llm(provider=provider, model=model)

    user_prompt = f"请创建一个工具：{description}"
    if name_hint:
        user_prompt += f"\n工具名称建议：{name_hint}"

    messages = [
        SystemMessage(content=GENERATION_PROMPT),
        HumanMessage(content=user_prompt),
    ]

    response = await llm.ainvoke(messages)
    content = str(response.content)

    # Extract code from markdown block if present
    source_code = _extract_code(content)

    # Parse basic info from the code
    name = _extract_name(source_code, name_hint)
    tool_description = _extract_description(source_code, description)
    input_schema = _extract_input_schema(source_code)
    output_schema = _extract_output_schema(source_code)

    return {
        "name": name,
        "description": tool_description,
        "source_code": source_code,
        "input_schema": input_schema,
        "output_schema": output_schema,
    }


def _extract_code(content: str) -> str:
    """Extract Python code from markdown code blocks."""
    import re

    # Try to find ```python ... ``` block
    match = re.search(r"```(?:python)?\n(.*?)```", content, re.DOTALL)
    if match:
        return match.group(1).strip()

    # Fallback: return the whole content
    return content.strip()


def _extract_name(source_code: str, hint: str | None) -> str:
    """Extract tool name from source code or hint."""
    import re

    # Try to find name= in ToolSpec
    match = re.search(r'name\s*=\s*"([^"]+)"', source_code)
    if match:
        return match.group(1)

    # Use hint or default
    return hint or "custom_tool"


def _extract_description(source_code: str, fallback: str) -> str:
    """Extract tool description from source code."""
    import re

    # Try single-quoted description first (避免 JSON 双引号冲突)
    match = re.search(r"description\s*=\s*'([^']*)'", source_code)
    if match:
        return match.group(1)

    # Try multi-line f-string / triple-quoted
    match = re.search(r'description\s*=\s*"""\s*(.*?)\s*"""', source_code, re.DOTALL)
    if match:
        return match.group(1).strip()

    # Try double-quoted (simple descriptions without JSON quotes)
    match = re.search(r'description\s*=\s*"([^"]*?)"', source_code)
    if match:
        return match.group(1)

    # Fallback: first line of docstring or class comment
    match = re.search(r'class\s+\w+.*?:\s*"""(.*?)"""', source_code, re.DOTALL)
    if match:
        return match.group(1).strip()

    return fallback


def _extract_dict(text: str, start_pos: int) -> tuple[str, int] | None:
    """Extract a balanced Python dict literal starting at start_pos.

    Returns (dict_str, end_pos) or None if not found.
    """
    import re
    # Find the opening {
    match = re.search(r"\{", text[start_pos:])
    if not match:
        return None
    depth = 0
    start = start_pos + match.start()
    for i in range(start, len(text)):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1], i + 1
    return None


def _safe_eval_dict(dict_str: str) -> dict[str, Any]:
    """Safely evaluate a Python dict literal (handles JSON true/false/null)."""
    import ast, json

    # Try JSON first (most LLMs output JSON)
    try:
        return json.loads(dict_str)
    except Exception:
        pass

    # Try Python literal (replace JS booleans/null with Python equivalents)
    normalized = dict_str.replace("true", "True").replace("false", "False").replace("null", "None")
    try:
        return ast.literal_eval(normalized)
    except Exception:
        pass

    # Final fallback: eval with restricted globals
    try:
        return eval(dict_str, {"__builtins__": {}}, {"true": True, "false": False, "null": None})
    except Exception:
        return {}


def _extract_input_schema(source_code: str) -> dict[str, Any]:
    """Extract input schema from source code."""
    idx = source_code.find("input_schema")
    if idx < 0:
        return {}
    eq_idx = source_code.find("=", idx)
    if eq_idx < 0:
        return {}
    result = _extract_dict(source_code, eq_idx + 1)
    if result:
        dict_str, _ = result
        return _safe_eval_dict(dict_str)
    return {}


def _extract_output_schema(source_code: str) -> dict[str, Any]:
    """Extract output schema from source code."""
    idx = source_code.find("output_schema")
    if idx < 0:
        return {}
    eq_idx = source_code.find("=", idx)
    if eq_idx < 0:
        return {}
    result = _extract_dict(source_code, eq_idx + 1)
    if result:
        dict_str, _ = result
        return _safe_eval_dict(dict_str)
    return {}
