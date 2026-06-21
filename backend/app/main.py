import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import init_db, async_session
from app.routes.agents import router as agents_router
from app.routes.tools import router as tools_router
from app.routes.settings import router as settings_router
from app.routes.log import router as log_router
from app.tools.registry import init_tool_registry
from app.tools.loader import load_tool_from_source


async def _load_custom_tools():
    """Reload custom tools from database into the runtime registry."""
    from app.tools.base import registry
    from app.models.tool import CustomTool
    from sqlalchemy import select
    try:
        async with async_session() as session:
            result = await session.execute(
                select(CustomTool).where(CustomTool.enabled == True)
            )
            for row in result.scalars().all():
                try:
                    tool = load_tool_from_source(row.source_code, row.name)
                    registry.register(tool)
                    print(f"  ✅ 加载自定义工具: {row.name}")
                except Exception as e:
                    print(f"  ⚠️  加载工具 '{row.name}' 失败: {e}")
    except Exception as e:
        print(f"  ⚠️  加载自定义工具出错: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and tool registry on startup."""
    await init_db()
    init_tool_registry()
    await _load_custom_tools()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(agents_router)
app.include_router(tools_router)
app.include_router(settings_router)
app.include_router(log_router)


@app.get("/api/v1/health")
async def health_check():
    return {"status": "ok", "version": "0.1.0"}


def run():
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
    )


if __name__ == "__main__":
    run()
