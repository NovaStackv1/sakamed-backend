"""Settings loaded from environment variables (see .env.example)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "local"  # local | dev | prod

    # Supabase / database (Backend 1 owns the values)
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    database_url: str = ""
    supabase_storage_bucket: str = "prescriptions"

    # AI (Gemini)
    gemini_api_key: str = ""
    gemini_model: str = ""
    ai_timeout_seconds: int = 20
    ai_stub_mode: bool = False

    # Platform
    allowed_origins: str = "http://localhost:5173"
    max_upload_mb: int = 5
    default_search_radius_km: float = 5

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


settings = Settings()
