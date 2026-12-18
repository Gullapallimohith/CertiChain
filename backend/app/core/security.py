import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import uuid
import bcrypt
from cryptography.fernet import Fernet, InvalidToken
import jwt
from jwt import InvalidTokenError

from app.core.config import settings


def hash_password(plain_password: str) -> str:
    """Hash a password using bcrypt with a fresh salt."""
    password_bytes = plain_password.encode("utf-8")
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def hash_opaque_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest for opaque reset, refresh, or invite tokens."""
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


def generate_recovery_codes(count: int = 8) -> list[str]:
    """Generate human-readable single-use MFA recovery codes."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    codes: list[str] = []
    for _ in range(count):
        left = "".join(secrets.choice(alphabet) for _ in range(5))
        right = "".join(secrets.choice(alphabet) for _ in range(5))
        codes.append(f"{left}-{right}")
    return codes


def hash_recovery_code(raw_code: str) -> str:
    normalized = raw_code.strip().upper().replace(" ", "")
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        normalized.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _get_fernet() -> Fernet:
    explicit = (settings.MFA_ENCRYPTION_KEY or "").strip()
    if explicit:
        key_bytes = explicit.encode("utf-8")
        try:
            return Fernet(key_bytes)
        except Exception:
            derived = base64.urlsafe_b64encode(hashlib.sha256(key_bytes).digest())
            return Fernet(derived)
    derived = base64.urlsafe_b64encode(
        hashlib.sha256(f"certichain-mfa:{settings.SECRET_KEY}".encode("utf-8")).digest()
    )
    return Fernet(derived)


def encrypt_secret(plaintext: str) -> str:
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored MFA secret.") from exc


def create_access_token(
    subject: str,
    role: str,
    token_version: int = 1,
    expires_delta: timedelta | None = None,
    extra_claims: dict | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT access token returning (token, jti, expires_at)."""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    jti = str(uuid.uuid4())
    payload = {
        "sub": subject,
        "role": role,
        "tv": token_version,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expire


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token; raises InvalidTokenError on failure."""
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except InvalidTokenError as exc:
        raise exc
