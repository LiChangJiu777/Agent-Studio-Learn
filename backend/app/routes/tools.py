"""Tool management routes: generate, test, install, list, delete."""

import os, traceback
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.tool import CustomTool
from app.schemas.tool import (
    ToolGenerateRequest,
    ToolGenerateResponse,
    ToolTestRequest,
    ToolTestResponse,
    ToolFixRequest,
    ToolFixResponse,
    ToolInstallRequest,
    ToolInstallResponse,
    ToolRead,
    ToolDeleteResponse,
)
from app.tools.base import registry
from app.tools.builtin import BUILTIN_TOOLS
from app.tools.generator import generate_tool_code
from app.tools.loader import validate_code, save_tool_file, load_tool_from_source, delete_tool_file, auto_install_deps
from app.tools.fixer import fix_code

router = APIRouter(prefix="/api/v1/tools", tags=["tools"])


@router.post("/generate", response_model=ToolGenerateResponse)
async def generate_tool(request: ToolGenerateRequest):
    """Use AI to generate a Python tool from a description."""
    try:
        result = await generate_tool_code(
            description=request.description,
            name_hint=request.name_hint,
        )
        return ToolGenerateResponse(**result)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"工具生成失败: {type(e).__name__}: {e!s}",
        )


@router.post("/test", response_model=ToolTestResponse)
async def test_tool(request: ToolTestRequest):
    """Dynamically load and run a tool for testing."""
    # Validate syntax first
    is_valid, error_msg = validate_code(request.source_code)
    if not is_valid:
        return ToolTestResponse(success=False, result=None, error=error_msg)

    try:
        # 自动安装缺失的依赖
        auto_install_deps(request.source_code, quiet=True)
        tool = load_tool_from_source(request.source_code, request.name)
        result = await tool.run(**request.arguments)
        return ToolTestResponse(success=True, result=result, error="")
    except Exception as e:
        return ToolTestResponse(
            success=False,
            result=None,
            error=f"{type(e).__name__}: {e!s}\n{traceback.format_exc()}",
        )


@router.post("/fix", response_model=ToolFixResponse)
async def fix_tool_code(request: ToolFixRequest):
    """Use AI to fix or modify tool code."""
    try:
        result = await fix_code(
            source_code=request.source_code,
            error=request.error,
            user_prompt=request.prompt,
        )
        return ToolFixResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"修复失败: {e!s}")


@router.post("/install", response_model=ToolInstallResponse)
async def install_tool(
    request: ToolInstallRequest,
    db: AsyncSession = Depends(get_db),
):
    """Install a custom tool: save to disk, register in runtime, persist in DB."""
    # Validate
    is_valid, error_msg = validate_code(request.source_code)
    if not is_valid:
        raise HTTPException(status_code=400, detail=f"代码验证失败: {error_msg}")

    # Check if name already taken by built-in
    if registry.get(request.name):
        raise HTTPException(
            status_code=409,
            detail=f"工具 '{request.name}' 已存在（内置或已安装）",
        )

    try:
        # 自动安装缺失的依赖
        auto_install_deps(request.source_code, quiet=True)

        # Save to disk
        file_path = save_tool_file(request.name, request.source_code)

        # Dynamically load and register
        tool_instance = load_tool_from_source(request.source_code, request.name)
        registry.register(tool_instance)

        # Save to database
        db_tool = CustomTool(
            name=request.name,
            description=request.description or tool_instance.spec.description,
            source_code=request.source_code,
            file_path=file_path,
            tested=False,
            enabled=True,
        )
        db.add(db_tool)
        await db.flush()

        return ToolInstallResponse(
            success=True,
            message=f"工具 '{request.name}' 安装成功",
            file_path=file_path,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"安装失败: {type(e).__name__}: {e!s}",
        )


@router.get("", response_model=list[ToolRead])
async def list_tools(db: AsyncSession = Depends(get_db)):
    """List all tools: built-in + custom."""
    tools: list[ToolRead] = []

    # Built-in tools
    for tool in BUILTIN_TOOLS:
        tools.append(ToolRead(
            name=tool.spec.name,
            description=tool.spec.description,
            type="builtin",
            input_schema=tool.spec.input_schema,
            output_schema=tool.spec.output_schema,
            enabled=True,
            created_at=None,
        ))

    # Custom tools from registry (excluding built-in)
    custom_registry = [
        t for t in registry.list_tools()
        if not any(b.spec.name == t.name for b in BUILTIN_TOOLS)
    ]
    for spec in custom_registry:
        tools.append(ToolRead(
            name=spec.name,
            description=spec.description,
            type="custom",
            input_schema=spec.input_schema,
            output_schema=spec.output_schema,
            enabled=True,
            created_at=None,
        ))

    # Custom tools from database (for persisted metadata)
    result = await db.execute(select(CustomTool).where(CustomTool.enabled == True))
    db_tools = {t.name: t for t in result.scalars().all()}

    for t in tools:
        if t.name in db_tools:
            t.created_at = db_tools[t.name].created_at

    return tools


@router.get("/{tool_name}/source")
async def get_tool_source(tool_name: str, db: AsyncSession = Depends(get_db)):
    """Get the source code of a custom tool."""
    if any(b.spec.name == tool_name for b in BUILTIN_TOOLS):
        raise HTTPException(400, "内置工具没有源代码")
    # Try DB first
    result = await db.execute(
        select(CustomTool).where(CustomTool.name == tool_name)
    )
    row = result.scalar_one_or_none()
    if row:
        return {"name": row.name, "description": row.description, "source_code": row.source_code}
    # Fallback: read from file
    file_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "tools", "custom", f"{tool_name}.py")
    if os.path.exists(file_path):
        with open(file_path, encoding="utf-8") as f:
            return {"name": tool_name, "source_code": f.read(), "description": ""}
    raise HTTPException(404, "工具未找到")


@router.put("/{tool_name}", response_model=ToolInstallResponse)
async def update_tool(
    tool_name: str,
    request: ToolInstallRequest,
    db: AsyncSession = Depends(get_db),
):
    """Update an existing custom tool's code and re-register."""
    if any(b.spec.name == tool_name for b in BUILTIN_TOOLS):
        raise HTTPException(400, "不能修改内置工具")
    # Remove old registration
    registry.remove(tool_name)
    delete_tool_file(tool_name)
    # Install new version
    auto_install_deps(request.source_code, quiet=True)
    file_path = save_tool_file(tool_name, request.source_code)
    tool_instance = load_tool_from_source(request.source_code, tool_name)
    registry.register(tool_instance)
    # Upsert DB — 先删旧记录再插入，避免 UNIQUE 冲突
    await db.execute(sa_delete(CustomTool).where(CustomTool.name == tool_name))
    db.add(CustomTool(
        name=tool_name,
        description=request.description or tool_instance.spec.description,
        source_code=request.source_code,
        file_path=file_path,
    ))
    await db.flush()
    return ToolInstallResponse(success=True, message=f"工具 '{tool_name}' 已更新", file_path=file_path)


@router.delete("/{tool_name}", response_model=ToolDeleteResponse)
async def remove_tool(
    tool_name: str,
    db: AsyncSession = Depends(get_db),
):
    """Remove a custom tool."""
    if any(b.spec.name == tool_name for b in BUILTIN_TOOLS):
        raise HTTPException(status_code=400, detail="不能删除内置工具")
    registry.remove(tool_name)
    delete_tool_file(tool_name)
    result = await db.execute(sa_delete(CustomTool).where(CustomTool.name == tool_name))

    return ToolDeleteResponse(
        success=True,
        message=f"工具 '{tool_name}' 已删除",
    )
