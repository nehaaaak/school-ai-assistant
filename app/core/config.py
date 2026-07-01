from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Gemini
    gemini_api_key: str = Field(..., alias="GEMINI_API_KEY")
    gemini_api_key_backup: str = Field(default="", alias="GEMINI_API_KEY_BACKUP")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")

    # Database
    database_url: str = Field(
        default="sqlite:///./school_erp.db",
        alias="DATABASE_URL",
    )

    # App
    environment: str = Field(default="development", alias="ENVIRONMENT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Memory
    sliding_window_size: int = Field(default=6, alias="SLIDING_WINDOW_SIZE")
    episodic_context_count: int = Field(default=3, alias="EPISODIC_CONTEXT_COUNT")

    # Guardrails
    max_message_length: int = Field(default=500, alias="MAX_MESSAGE_LENGTH")

    # Attendance Insights (Bonus 5) — mock semester-length assumption,
    # since this ERP mock has no real academic calendar.
    semester_remaining_classes: int = Field(default=60, alias="SEMESTER_REMAINING_CLASSES")

    # Demo
    default_student_id: str = Field(
        default="S001",
        alias="DEFAULT_STUDENT_ID",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        populate_by_name=True,
        extra="ignore",
    )

    @property
    def sqlite_path(self) -> str:
        """Extract raw SQLite file path from sqlite:/// URL."""
        return self.database_url.replace("sqlite:///", "", 1)

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()