from pathlib import Path
import secrets
from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent

KNOWN_DEV_PRIVATE_KEYS = {
    "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80",
    "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d",
    "0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a",
    "0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "CertiChain API"
    APP_ENV: str = "development"
    DEBUG: bool = False

    DATABASE_URL: str = "postgresql+psycopg://localhost:5432/certichain_db"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT_SECONDS: int = 30
    DB_POOL_RECYCLE_SECONDS: int = 1800

    SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 10

    MFA_ISSUER_NAME: str = "CertiChain"
    MFA_ENCRYPTION_KEY: str = ""

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    FRONTEND_BASE_URL: str = "http://localhost:5173"

    STORAGE_BASE_DIR: str = str(BACKEND_DIR / "storage")
    LOG_DIR: str = ""
    MAX_UPLOAD_SIZE_MB: int = 10
    MAX_IMPORT_ROWS: int = 1000
    MAX_BATCH_ITEMS: int = 500
    MAX_ZIP_DOWNLOAD_MB: int = 100
    ZIP_ARCHIVE_TTL_MINUTES: int = 60
    BATCH_WORKER_INTERVAL_SECONDS: int = 2
    RATE_LIMIT_ENABLED: bool = True

    # Malware Scanning (ClamAV TCP INSTREAM)
    MALWARE_SCAN_ENABLED: bool = True
    CLAMAV_HOST: str = "clamav"
    CLAMAV_PORT: int = 3310
    MALWARE_SCAN_TIMEOUT_SECONDS: int = 15
    MALWARE_FAIL_CLOSED: bool = False

    # Email Delivery (SMTP / Mailpit in dev)
    EMAIL_ENABLED: bool = True
    SMTP_HOST: str = "mailpit"
    SMTP_PORT: int = 1025
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = False
    SMTP_USE_SSL: bool = False
    SMTP_FROM_EMAIL: str = "noreply@certichain.local"
    SMTP_FROM_NAME: str = "CertiChain Trust Platform"
    EMAIL_WORKER_INTERVAL_SECONDS: int = 3
    EMAIL_MAX_ATTEMPTS: int = 3

    # Blockchain (Anvil local -> Sepolia testnet)
    WEB3_PROVIDER_URI: str = "http://127.0.0.1:8545"
    CHAIN_ID: int = 31337
    BLOCKCHAIN_NETWORK_NAME: str = "docker"
    CONTRACT_ADDRESS: str = ""
    BLOCKCHAIN_DEPLOYMENT_FILE: str = str(ROOT_DIR / "blockchain" / "deployments" / "latest.json")
    BLOCKCHAIN_ABI_FILE: str = str(ROOT_DIR / "blockchain" / "deployments" / "CertificateRegistry.abi.json")
    ADMIN_SIGNER_PRIVATE_KEY: str = ""
    REQUIRED_CONFIRMATIONS: int = 1
    WALLET_CHALLENGE_TTL_MINUTES: int = 10
    TX_MONITOR_INTERVAL_SECONDS: int = 4
    BLOCK_EXPLORER_BASE_URL: str = ""

    # OAuth 2.0 / OIDC Social Authentication (Phase 14)
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""

    MICROSOFT_CLIENT_ID: str = ""
    MICROSOFT_CLIENT_SECRET: str = ""
    MICROSOFT_REDIRECT_URI: str = ""
    MICROSOFT_TENANT: str = "common"

    FRONTEND_URL: str = ""
    BACKEND_URL: str = "http://localhost:8000"

    OAUTH_STATE_TTL_SECONDS: int = 600
    OAUTH_TICKET_TTL_SECONDS: int = 300
    RECENT_AUTH_WINDOW_SECONDS: int = 600
    STUDENT_LINK_TOKEN_EXPIRE_HOURS: int = 168

    # Passwordless Email OTP Authentication (Phase 15)
    EMAIL_OTP_EXPIRE_SECONDS: int = 300
    EMAIL_OTP_RESEND_COOLDOWN_SECONDS: int = 60
    EMAIL_OTP_MAX_ATTEMPTS: int = 5
    EMAIL_OTP_PEPPER: str = ""

    @computed_field
    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @computed_field
    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @computed_field
    @property
    def effective_malware_fail_closed(self) -> bool:
        return self.MALWARE_FAIL_CLOSED or self.APP_ENV.lower() == "production"

    @computed_field
    @property
    def effective_frontend_url(self) -> str:
        raw = (self.FRONTEND_URL or self.FRONTEND_BASE_URL or "http://localhost:5173").strip()
        return raw.rstrip("/")

    @computed_field
    @property
    def effective_backend_url(self) -> str:
        raw = (self.BACKEND_URL or "http://localhost:8000").strip()
        return raw.rstrip("/")

    @computed_field
    @property
    def effective_google_redirect_uri(self) -> str:
        return self.GOOGLE_REDIRECT_URI.strip() or f"{self.effective_backend_url}/api/auth/oauth/google/callback"

    @computed_field
    @property
    def effective_microsoft_redirect_uri(self) -> str:
        return self.MICROSOFT_REDIRECT_URI.strip() or f"{self.effective_backend_url}/api/auth/oauth/microsoft/callback"

    @computed_field
    @property
    def google_oauth_enabled(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID.strip() and self.GOOGLE_CLIENT_SECRET.strip())

    @computed_field
    @property
    def microsoft_oauth_enabled(self) -> bool:
        return bool(self.MICROSOFT_CLIENT_ID.strip() and self.MICROSOFT_CLIENT_SECRET.strip())

    def validate_production_configuration(self) -> list[str]:
        """Reject insecure defaults when APP_ENV=production."""
        if self.APP_ENV.lower() != "production":
            return []
        errors: list[str] = []
        if self.DEBUG:
            errors.append("DEBUG must be false in production.")
        if len(self.SECRET_KEY) < 32 or "replace-with" in self.SECRET_KEY.lower():
            errors.append("SECRET_KEY must be an explicit random secret (>=32 chars) in production.")
        if "replace-with" in self.DATABASE_URL.lower() or "localhost" in self.DATABASE_URL.lower():
            errors.append("DATABASE_URL must target managed/private PostgreSQL with strong credentials.")
        if "*" in self.cors_origin_list:
            errors.append("CORS_ORIGINS must not allow wildcard '*' in production.")
        if not self.MALWARE_SCAN_ENABLED or not self.effective_malware_fail_closed:
            errors.append("Malware scanning with fail-closed enforcement is required in production.")
        if self.GOOGLE_CLIENT_ID.strip():
            if not self.GOOGLE_CLIENT_SECRET.strip():
                errors.append("GOOGLE_CLIENT_SECRET is required when GOOGLE_CLIENT_ID is set.")
            if not self.effective_google_redirect_uri.startswith("https://"):
                errors.append("GOOGLE_REDIRECT_URI must use HTTPS in production.")
        if self.MICROSOFT_CLIENT_ID.strip():
            if not self.MICROSOFT_CLIENT_SECRET.strip():
                errors.append("MICROSOFT_CLIENT_SECRET is required when MICROSOFT_CLIENT_ID is set.")
            if not self.effective_microsoft_redirect_uri.startswith("https://"):
                errors.append("MICROSOFT_REDIRECT_URI must use HTTPS in production.")
        normalized_key = self.ADMIN_SIGNER_PRIVATE_KEY.strip().lower()
        if normalized_key and (
            normalized_key in KNOWN_DEV_PRIVATE_KEYS or normalized_key.removeprefix("0x") in {k[2:] for k in KNOWN_DEV_PRIVATE_KEYS}
        ):
            errors.append("Hardhat/Anvil well-known development private keys must never be used in production.")
        if errors:
            raise RuntimeError("Invalid production configuration: " + " ".join(errors))
        return errors


settings = Settings()
