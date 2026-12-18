from collections.abc import Generator
import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

# Ensure deterministic test secret before importing app settings
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("SECRET_KEY", "test-only-ephemeral-secret-key-for-pytest-suite-0123456789abcdef")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("MALWARE_FAIL_CLOSED", "false")
os.environ.setdefault("EMAIL_ENABLED", "false")
os.environ.setdefault("MAX_UPLOAD_SIZE_MB", "1")
os.environ.setdefault("STORAGE_BASE_DIR", str(Path(__file__).resolve().parent / "test_storage"))

TEST_DB_PATH = Path(__file__).resolve().parent / "test_phase3.sqlite"
if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
    TEST_DB_DIALECT = "postgresql"
else:
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
    TEST_DB_DIALECT = "sqlite"

from app.core.security import hash_password
from app.database.session import engine as TEST_ENGINE, get_db
from app.main import app
from app.models import Base
from app.models.enums import UserRole
from app.models.user import User

if TEST_DB_DIALECT == "postgresql":
    with TEST_ENGINE.connect() as conn:
        conn.execute(text("SELECT 1"))

TestingSessionLocal = sessionmaker(
    bind=TEST_ENGINE,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def super_admin_user(db_session: Session) -> User:
    admin = User(
        email="superadmin.test@certichain.org",
        password_hash=hash_password("AdminPass123"),
        full_name="Test Super Admin",
        role=UserRole.SUPER_ADMIN,
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    return admin


def login_and_get_token(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
