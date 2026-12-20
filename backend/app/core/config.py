"""Application settings, read from environment variables and the shared .env at the repository root."""
from functools import cached_property
from pathlib import Path
from typing import List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]  # .../backend
APP_DIR = BACKEND_DIR / "app"
REPO_ROOT = BACKEND_DIR.parent

# Development fallback only. Tokens issued with it are refused in production (see below).
DEV_JWT_SECRET = "zenith-hrms-enterprise-jwt-super-secret-key-2026"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    PROJECT_NAME: str = "VetanAI HRMS API"
    VERSION: str = "2.0.0"
    APP_ENV: str = "development"  # development | production
    APP_URL: str = ""  # public URL of the frontend, used in e-mailed links

    # Auth
    JWT_SECRET: str = DEV_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    # Storage: data/hrms_store.json always; MongoDB too when MONGODB_URI is set
    MONGODB_URI: str = ""
    MONGODB_DB_NAME: str = "indmark-hrms"
    DATA_DIR: Path = BACKEND_DIR / "data"
    UPLOADS_DIR: Path = BACKEND_DIR / "uploads"

    # Set by Vercel. There the code runs as a serverless function: the disk is read-only apart from /tmp
    # and is wiped between cold starts, so MongoDB holds the data and the uploaded files.
    VERCEL: str = ""
    VERCEL_PROJECT_PRODUCTION_URL: str = ""

    # Browser origins allowed to call the API (comma-separated)
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    # AI assistant
    GEMINI_API_KEY: str = ""

    # E-mail (tried in order: Resend, Brevo, SMTP; none configured = kept in the outbox)
    COMPANY_NAME: str = "Indmark Group"
    MAIL_FROM: str = ""
    RESEND_FROM: str = ""
    RESEND_API_KEY: str = ""
    BREVO_API_KEY: str = ""
    BREVO_KEY: str = ""
    BREVO_SMTP_USER: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASS: str = ""
    SMTP_KEY: str = ""
    SMTP_SECURE: str = ""

    # Attendance geofence overrides (JSON list, see services/geofence.py)
    OFFICE_COORDS: str = ""

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    @cached_property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def data_file(self) -> Path:
        return self.DATA_DIR / "hrms_store.json"

    @property
    def serverless(self) -> bool:
        return bool(self.VERCEL)

    @model_validator(mode="after")
    def _serverless_paths(self) -> "Settings":
        if self.serverless:
            tmp = Path("/tmp/indmark")
            if "DATA_DIR" not in self.model_fields_set:
                self.DATA_DIR = tmp / "data"
            if "UPLOADS_DIR" not in self.model_fields_set:
                self.UPLOADS_DIR = tmp / "uploads"
            if not self.APP_URL and self.VERCEL_PROJECT_PRODUCTION_URL:
                self.APP_URL = f"https://{self.VERCEL_PROJECT_PRODUCTION_URL}"
        return self

    @model_validator(mode="after")
    def _refuse_insecure_production(self) -> "Settings":
        if self.is_production:
            if self.JWT_SECRET == DEV_JWT_SECRET or len(self.JWT_SECRET) < 32:
                raise ValueError("JWT_SECRET must be a unique value of at least 32 characters when APP_ENV=production.")
            if "*" in self.cors_origins_list:
                raise ValueError("CORS_ORIGINS must list explicit origins in production (no '*').")
        return self


settings = Settings()
