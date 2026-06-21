from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # App
    app_name: str = "Agent Studio API"
    debug: bool = True

    # Database
    database_url: str = "sqlite+aiosqlite:///./agent_studio.db"

    # LLM API Keys
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    deepseek_api_key: Optional[str] = None

    # Default LLM
    default_llm_provider: str = "openai"
    default_llm_model: str = "gpt-4o"

    # CORS
    cors_origins: list[str] = ["*"]

    # Agent
    max_execution_time: int = 300  # seconds
    max_iterations: int = 25

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
