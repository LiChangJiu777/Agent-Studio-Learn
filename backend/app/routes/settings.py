"""Settings API: read/write app settings + custom providers."""

import json
from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.setting import AppSetting
from app.schemas.setting import (
    SettingsResponse,
    SettingsBatchUpdate,
    CustomProvider,
    CustomProviderList,
)

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])

# Default settings
DEFAULT_SETTINGS = {
    "default_llm_provider": "deepseek",
    "default_llm_model": "deepseek-chat",
    "openai_api_key": "",
    "openai_base_url": "",
    "anthropic_api_key": "",
    "deepseek_api_key": "",
    "gemini_api_key": "",
    "temperature": "0.1",
    "max_tokens": "4096",
}

# 运行时设置缓存
runtime_settings: dict[str, str] = {}


def get_runtime_settings() -> dict[str, str]:
    return {**DEFAULT_SETTINGS, **runtime_settings}


# ===== 自定义提供商管理 =====

PROVIDERS_KEY = "custom_providers"


async def _get_providers(db: AsyncSession) -> list[dict[str, Any]]:
    result = await db.execute(
        select(AppSetting).where(AppSetting.key == PROVIDERS_KEY)
    )
    row = result.scalar_one_or_none()
    if row and row.value:
        return json.loads(row.value)
    return []


async def _save_providers(db: AsyncSession, providers: list[dict[str, Any]]):
    result = await db.execute(
        select(AppSetting).where(AppSetting.key == PROVIDERS_KEY)
    )
    row = result.scalar_one_or_none()
    if row:
        row.value = json.dumps(providers, ensure_ascii=False)
    else:
        db.add(AppSetting(key=PROVIDERS_KEY, value=json.dumps(providers, ensure_ascii=False)))
    await db.flush()


@router.get("/custom-providers", response_model=CustomProviderList)
async def list_custom_providers(db: AsyncSession = Depends(get_db)):
    providers = await _get_providers(db)
    return CustomProviderList(providers=providers)


@router.post("/custom-providers", response_model=CustomProvider)
async def create_custom_provider(
    body: CustomProvider, db: AsyncSession = Depends(get_db)
):
    providers = await _get_providers(db)
    # Check name uniqueness
    if any(p["name"] == body.name for p in providers):
        raise HTTPException(409, f"提供商 '{body.name}' 已存在")
    new_id = f"custom_{len(providers)}_{body.name.lower().replace(' ', '_')}"
    entry = {
        "id": new_id,
        "name": body.name,
        "model": body.model,
        "base_url": body.base_url,
        "api_key": body.api_key or "",
    }
    providers.append(entry)
    await _save_providers(db, providers)
    return CustomProvider(**entry)


@router.put("/custom-providers/{provider_id}", response_model=CustomProvider)
async def update_custom_provider(
    provider_id: str, body: CustomProvider, db: AsyncSession = Depends(get_db)
):
    providers = await _get_providers(db)
    idx = next((i for i, p in enumerate(providers) if p["id"] == provider_id), -1)
    if idx == -1:
        raise HTTPException(404, "提供商未找到")
    providers[idx] = {
        "id": provider_id,
        "name": body.name,
        "model": body.model,
        "base_url": body.base_url,
        "api_key": body.api_key or "",
    }
    await _save_providers(db, providers)
    return CustomProvider(**providers[idx])


@router.delete("/custom-providers/{provider_id}")
async def delete_custom_provider(provider_id: str, db: AsyncSession = Depends(get_db)):
    providers = await _get_providers(db)
    providers = [p for p in providers if p["id"] != provider_id]
    await _save_providers(db, providers)
    return {"success": True}


@router.get("", response_model=SettingsResponse)
async def get_settings(db: AsyncSession = Depends(get_db)):
    """Get all settings (merged: defaults + saved overrides)."""
    result = await db.execute(select(AppSetting))
    rows = result.scalars().all()
    saved = {row.key: row.value for row in rows}
    merged = {**DEFAULT_SETTINGS, **saved}
    # Update runtime cache
    runtime_settings.clear()
    runtime_settings.update(saved)
    return SettingsResponse(settings=merged)


@router.put("", response_model=SettingsResponse)
async def update_settings(
    body: SettingsBatchUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Batch update settings. Only provided keys are updated."""
    for key, value in body.settings.items():
        existing = await db.execute(
            select(AppSetting).where(AppSetting.key == key)
        )
        row = existing.scalar_one_or_none()
        if row:
            row.value = value
        else:
            db.add(AppSetting(key=key, value=value))

    await db.flush()

    # Also update runtime cache so LLM factory sees changes immediately
    runtime_settings.update(body.settings)
    merged = {**DEFAULT_SETTINGS, **runtime_settings}
    return SettingsResponse(settings=merged)
