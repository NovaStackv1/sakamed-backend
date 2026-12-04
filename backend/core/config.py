"""Settings loaded from environment variables (see .env.example)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "local"  # local | dev | prod

    # Database
    database_url: str = ""

    # Authentication (Argon2id + HS256 JWT + rotating refresh tokens)
    auth_jwt_secret: str = ""
    auth_jwt_issuer: str = "sakamed"
    auth_jwt_audience: str = "sakamed-api"
    auth_access_token_minutes: int = 15
    auth_refresh_token_days: int = 30
    auth_rate_limit_requests: int = 20
    auth_rate_limit_window_seconds: int = 60

    # Private file storage
    storage_dir: str = "uploads"
    file_signing_secret: str = ""
    file_url_ttl_seconds: int = 900
    public_api_url: str = "http://localhost:8000"

    # AI (Gemini)
    gemini_api_key: str = ""
    gemini_model: str = ""
    ai_timeout_seconds: int = 20
    ai_stub_mode: bool = False

    # Maps / Geocoding (Google Maps Platform server key)
    google_maps_api_key: str = ""
    maps_timeout_seconds: int = 8

    # Platform
    allowed_origins: str = "http://localhost:3000,http://localhost:5173"
    max_upload_mb: int = 5
    default_search_radius_km: float = 5
    stale_after_hours: int = 48

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


settings = Settings()
