from typing import Any, Optional
from pydantic import BaseModel, Field


class SettingUpdate(BaseModel):
    key: str
    value: str


class SettingRead(BaseModel):
    key: str
    value: str


class SettingsBatchUpdate(BaseModel):
    settings: dict[str, str]


class SettingsResponse(BaseModel):
    settings: dict[str, str]


# ===== Custom Providers =====
class CustomProvider(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, description="显示名称，如 硅基流动")
    model: str = Field(..., min_length=1, description="模型名，如 Qwen/Qwen2.5-7B-Instruct")
    base_url: str = Field(..., min_length=1, description="API 地址，如 https://api.siliconflow.cn/v1")
    api_key: str = Field(default="", description="API 密钥")


class CustomProviderList(BaseModel):
    providers: list[dict[str, Any]]
