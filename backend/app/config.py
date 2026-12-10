"""应用配置：统一从 backend/.env 读取。"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    school_name: str = "大连东软信息学院"
    campus_name: str = "软件园校区"
    secret_key: str = "dev-only-secret-please-change"
    token_ttl_hours: int = 72
    walking_speed_m_per_min: int = 75

    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: str = ""
    llm_model: str = "deepseek-flash"
    llm_timeout_seconds: float = 90.0
    llm_max_steps: int = 6

    admin_username: str = "admin"
    admin_password: str = "admin123456"

    # 通知采集
    crawl_enabled: bool = True
    crawl_interval_minutes: int = 360
    crawl_max_items: int = 15
    crawl_delay_seconds: float = 1.2
    crawl_user_agent: str = "XiaoxiaozhiBot/0.1 (student project; local demo)"
    crawl_timeout_seconds: float = 20.0

    # 出发提醒
    reminder_enabled: bool = True
    reminder_interval_seconds: int = 30

    database_url: str = ""
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{DATA_DIR / 'xiaoxiaozhi.db'}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
