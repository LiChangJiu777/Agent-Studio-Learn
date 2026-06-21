"""AI-powered code fixer/modifier for generated tools.

Takes source code + optional error + user prompt, returns modified code.
"""

from typing import Any
from langchain_core.messages import SystemMessage, HumanMessage
from app.engine.llm import get_llm

FIX_PROMPT = """你是一个 Python 代码专家。严格按照用户的修改要求修改下面的工具代码。

规则：
1. 只输出修改后的完整 Python 代码，不要任何解释
2. 保持 BaseTool 接口不变（class、spec、run 方法结构）
3. 如果缺少 import，加上对应的 import
4. 输出放在 ```python ``` 代码块中
5. 仔细理解用户的修改要求，逐条执行，不要遗漏
6. 用户的修改要求优先级最高，必须完全按照要求改
7. description 用单引号加 JSON 格式更新（注意用单引号避免 JSON 双引号冲突）：
   '功能：xxx。输入：{"参数名": "含义"}。返回：{"字段名": "含义"}'

{context}

原始代码：
```python
{code}
```"""


async def fix_code(
    source_code: str,
    error: str = "",
    user_prompt: str = "",
    provider=None,
    model=None,
) -> dict[str, Any]:
    """Fix or modify tool code using AI.

    Args:
        source_code: The original source code.
        error: Error message (if fixing a bug).
        user_prompt: User's modification request.
        provider: LLM provider override.
        model: LLM model override.

    Returns:
        Dict with "source_code" (fixed) and "changes" (description).
    """
    llm = get_llm(provider=provider, model=model)

    context_parts = []
    if error:
        context_parts.append(f"运行错误信息：\n{error[:2000]}")
    if user_prompt:
        context_parts.append(f"用户的修改要求：\n{user_prompt}")
    context = "\n\n".join(context_parts) if context_parts else "无需修改，按原代码输出。"

    prompt = FIX_PROMPT.format(code=source_code, context=context)
    messages = [
        SystemMessage(content="你是一个 Python 专家。输出修改后的完整代码，放在 ```python 代码块中。"),
        HumanMessage(content=prompt),
    ]

    response = await llm.ainvoke(messages)
    content = str(response.content)

    import re
    match = re.search(r"```(?:python)?\n(.*?)```", content, re.DOTALL)
    fixed_code = (match.group(1) if match else content).strip()

    import difflib
    diff = list(difflib.unified_diff(
        source_code.splitlines(keepends=True),
        fixed_code.splitlines(keepends=True),
        fromfile="original", tofile="fixed", n=0,
    ))
    changes = "".join(diff[:10]) if len(diff) > 2 else "代码已更新"

    # 重新提取 spec
    from app.tools.generator import _extract_name, _extract_description, _extract_input_schema, _extract_output_schema
    new_name = _extract_name(fixed_code, None) or ""
    new_description = _extract_description(fixed_code, "")
    new_input_schema = _extract_input_schema(fixed_code)
    new_output_schema = _extract_output_schema(fixed_code)

    return {
        "source_code": fixed_code,
        "changes": changes,
        "name": new_name,
        "description": new_description,
        "input_schema": new_input_schema,
        "output_schema": new_output_schema,
    }
