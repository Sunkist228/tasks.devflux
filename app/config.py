"""Application configuration via environment variables."""

from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Bot configuration loaded from environment / .env file."""

    # Telegram
    telegram_bot_token: str

    # OpenRouter AI
    openrouter_api_key: str
    openrouter_model: str = "stepfun/step-3.5-flash:free"

    # Database
    database_url: str = "sqlite+aiosqlite:///data/tasks.db"

    # Admin
    admin_chat_id: int = 1320865933

    # Summary schedule
    summary_hour: int = 8
    summary_days: str = "mon,tue,wed,thu,fri"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @property
    def summary_weekdays(self) -> list[str]:
        """Return list of weekday abbreviations for summary schedule."""
        return [d.strip().lower() for d in self.summary_days.split(",")]


settings = Settings()  # type: ignore[call-arg]
