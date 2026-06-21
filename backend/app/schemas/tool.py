from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


class ToolGenerateRequest(BaseModel):
    description: str = Field(..., min_length=1, description="工具功能描述")
    name_hint: Optional[str] = Field(None, description="工具名称建议")


class ToolGenerateResponse(BaseModel):
    name: str
    description: str
    source_code: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


class ToolTestRequest(BaseModel):
    name: str
    source_code: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolTestResponse(BaseModel):
    success: bool
    result: Any = None
    error: str = ""


class ToolInstallRequest(BaseModel):
    name: str
    description: str = ""
    source_code: str


class ToolInstallResponse(BaseModel):
    success: bool
    message: str
    file_path: str = ""


class ToolRead(BaseModel):
    name: str
    description: str
    type: str  # "builtin" or "custom"
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    enabled: bool
    created_at: Optional[datetime] = None


class ToolFixRequest(BaseModel):
    name: str
    source_code: str
    error: str = Field(default="", description="错误信息/堆栈")
    prompt: str = Field(default="", description="用户修改要求")


class ToolFixResponse(BaseModel):
    source_code: str
    changes: str
    name: str = ""
    description: str = ""
    input_schema: dict[str, Any] = {}
    output_schema: dict[str, Any] = {}


class ToolDeleteResponse(BaseModel):
    success: bool
    message: str
