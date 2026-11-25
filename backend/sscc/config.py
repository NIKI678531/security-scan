"""Runtime configuration.

All settings are injected through environment variables (prefix ``SSCC_``). In Azure Container Apps,
secrets are Key Vault references surfaced as environment variables; nothing sensitive is committed.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET_FINGERPRINT_KEY = "dev-only-secret-fingerprint-key-change-me"  # noqa: S105 - refused outside dev/test


class Environment(StrEnum):
    TEST = "test"
    DEV = "dev"
    UAT = "uat"
    PRODUCTION = "production"


class AuthMode(StrEnum):
    NONE = "none"
    ENTRA = "entra"
    DEV = "dev"
    PASSWORD = "password"  # noqa: S105 - auth mode name (ADR 0029: admin-managed passwords until Entra)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SSCC_", env_file=".env", extra="ignore")

    environment: Environment = Environment.DEV
    database_url: str = "sqlite:///./sscc-v2.db"
    sql_echo: bool = False

    # --- Identity (Microsoft Entra ID) ---
    auth_mode: AuthMode = AuthMode.NONE
    entra_tenant_id: str = ""
    entra_api_audience: str = ""  # e.g. api://sscc-api or the API app registration client ID
    entra_spa_client_id: str = ""  # surfaced to the SPA via /api/config
    entra_authority_host: str = "https://login.microsoftonline.com"
    # Entra group object IDs mapped to roles (comma separated to allow several groups). The former IT Head /
    # Security Admin groups map to Admin (ADR 0031 D12); their scope is ``all`` unless set in the Admin
    # console.
    group_dashboard_admin: str = ""
    group_admin: str = ""
    group_it_head: str = ""
    group_security_admin: str = ""

    # --- Sign-in (ADR 0026 / 0029, Spec 0012 / 0013) ---
    auth_domain: str = "csopasset.com"
    session_hours: int = 8
    session_cookie_name: str = "sscc_session"
    cookie_secure: bool = True
    login_lock_after: int = 5
    login_lock_minutes: int = 15
    password_min_length: int = 12
    initial_password_days: int = 7

    # --- HTTP ---
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    app_base_url: str = "http://localhost:5173"
    rate_limit_per_minute: int = 300
    max_request_bytes: int = 5 * 1024 * 1024

    # --- GitHub App (read-only) ---
    github_api_url: str = "https://api.github.com"
    github_org: str = "csop-ai"
    github_app_id: str = ""
    github_private_key: SecretStr = SecretStr("")
    github_webhook_secret: SecretStr = SecretStr("")
    github_rate_limit_floor: int = 200

    # --- Storage ---
    blob_backend: Literal["local", "azure"] = "local"
    blob_local_dir: str = "./.sscc-blobs"
    blob_account_url: str = ""
    blob_container: str = "sscc-artifacts"

    queue_backend: Literal["database", "azure"] = "database"
    queue_account_url: str = ""
    queue_name: str = "sscc-ingestion"

    # --- Ingestion ---
    secret_fingerprint_key: SecretStr = SecretStr(DEV_SECRET_FINGERPRINT_KEY)
    reconcile_interval_minutes: int = 15
    reconcile_lookback_hours: int = 48
    artifact_wait_minutes: int = 30
    artifact_max_bytes: int = 200 * 1024 * 1024
    archive_max_uncompressed_bytes: int = 500 * 1024 * 1024
    archive_max_members: int = 5000
    archive_max_ratio: int = 200
    job_max_attempts: int = 6

    # --- Manual upload (Spec 0016) ---
    upload_max_mb: int = Field(default=50, ge=1, le=500)
    # AI extraction of PDF / Word reports stays off until PRD §14.2 D8 is approved (threat-model sign-off).
    pdf_ai_extraction: Literal["off"] = "off"
    pdf_ai_service: str = ""

    # --- Local single-node mode (ADR-0010) ---
    backup_dir: str = "./backups"
    backup_keep: int = 30
    backup_hour_hkt: int = 3

    # --- Notifications ---
    notification_mode: Literal["log", "live"] = "log"
    security_team_email: str = "security-it@example.invalid"
    security_teams_webhook_url: SecretStr = SecretStr("")
    email_sender: str = ""  # mailbox used with Microsoft Graph sendMail (managed identity)
    sla_due_soon_days: int = 3
    # Overdue for this many HK business days and still To do: remind the Admins whose scope covers the
    # Application (Spec 0015 §通知; the Owners are reminded on the overdue day).
    escalation_step_business_days: int = Field(default=3, ge=1, le=60)

    @field_validator("pdf_ai_extraction", mode="before")
    @classmethod
    def _ai_extraction_not_approved(cls, value: object) -> object:
        if isinstance(value, str) and value.strip().lower() not in ("", "off"):
            raise ValueError(
                "SSCC_PDF_AI_EXTRACTION can only be off: AI extraction of PDF / Word reports needs the"
                " approval of PRD §14.2 D8 and the threat-model sign-off (Spec 0016 ticket 7)"
            )
        return "off"

    @field_validator("auth_mode", mode="before")
    @classmethod
    def _retired_auth_mode(cls, value: object) -> object:
        if value == "local_test":
            raise ValueError(
                "SSCC_AUTH_MODE=local_test was replaced by SSCC_AUTH_MODE=password (ADR 0029); set a password"
                " with `uv run sscc-auth set-password <email> --grant-admin`"
            )
        return value

    @model_validator(mode="after")
    def _guard_environment(self) -> Settings:
        deployed = self.environment in (Environment.UAT, Environment.PRODUCTION)
        if deployed and self.auth_mode in (AuthMode.DEV, AuthMode.NONE):
            raise ValueError(
                f"SSCC_AUTH_MODE={self.auth_mode.value} is forbidden outside dev/test environments"
            )
        if not 8 <= self.password_min_length <= 64:
            raise ValueError("SSCC_PASSWORD_MIN_LENGTH must be between 8 and 64")
        if deployed and self.auth_mode is AuthMode.PASSWORD and not self.cookie_secure:
            raise ValueError("SSCC_AUTH_MODE=password requires SSCC_COOKIE_SECURE=true outside dev/test")
        if self.auth_mode is AuthMode.ENTRA and not (self.entra_tenant_id and self.entra_api_audience):
            raise ValueError("Entra auth requires SSCC_ENTRA_TENANT_ID and SSCC_ENTRA_API_AUDIENCE")
        if deployed and self.secret_fingerprint_key.get_secret_value() == DEV_SECRET_FINGERPRINT_KEY:
            raise ValueError("SSCC_SECRET_FINGERPRINT_KEY must come from Key Vault outside dev/test")
        if deployed and "*" in self.cors_origins:
            raise ValueError("Wildcard CORS origins are not allowed")
        return self

    def role_groups(self) -> dict[str, set[str]]:
        """Entra group object IDs mapped to the two grantable roles."""

        def split(value: str) -> set[str]:
            return {g.strip() for g in value.split(",") if g.strip()}

        return {
            "dashboard_admin": split(self.group_dashboard_admin),
            "admin": split(self.group_admin) | split(self.group_it_head) | split(self.group_security_admin),
        }

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def sqlite_path(self) -> str | None:
        """Filesystem path of the SQLite database, or ``None`` for other engines / in-memory."""
        if not self.is_sqlite:
            return None
        path = self.database_url.removeprefix("sqlite:///").split("?", 1)[0]
        return path or None

    @property
    def github_credential(self) -> Literal["app", "none"]:
        if self.github_app_id and self.github_private_key.get_secret_value():
            return "app"
        return "none"


@lru_cache
def get_settings() -> Settings:
    return Settings()
