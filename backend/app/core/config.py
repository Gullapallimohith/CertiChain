from pathlib import Path
import secrets
from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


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

    SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    FRONTEND_BASE_URL: str = "http://localhost:5173"

    STORAGE_BASE_DIR: str = str(BACKEND_DIR / "storage")
    MAX_UPLOAD_SIZE_MB: int = 10
    MAX_IMPORT_ROWS: int = 1000
    MAX_BATCH_ITEMS: int = 500
    MAX_ZIP_DOWNLOAD_MB: int = 100
    ZIP_ARCHIVE_TTL_MINUTES: int = 60
    BATCH_WORKER_INTERVAL_SECONDS: int = 2
    RATE_LIMIT_ENABLED: bool = True

    WEB3_PROVIDER_URI: str = "http://127.0.0.1:8545"
    CHAIN_ID: int = 31337
    CONTRACT_ADDRESS: str = ""
    BLOCKCHAIN_DEPLOYMENT_FILE: str = str(ROOT_DIR / "blockchain" / "deployments" / "latest.json")
    BLOCKCHAIN_ABI_FILE: str = str(ROOT_DIR / "blockchain" / "deployments" / "CertificateRegistry.abi.json")
    ADMIN_SIGNER_PRIVATE_KEY: str = ""
    REQUIRED_CONFIRMATIONS: int = 1
    WALLET_CHALLENGE_TTL_MINUTES: int = 10
    TX_MONITOR_INTERVAL_SECONDS: int = 4
    BLOCK_EXPLORER_BASE_URL: str = ""

    @computed_field
    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @computed_field
    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


settings = Settings()
