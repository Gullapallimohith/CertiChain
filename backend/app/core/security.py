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


def verify_password(plain_password: str, password_hash: str | None) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def build_pkce_pair() -> tuple[str, str]:
    """Generate a cryptographic PKCE (code_verifier, S256 code_challenge) pair."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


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


def generate_numeric_otp(length: int = 6) -> str:
    """Generate a cryptographically random fixed-width numeric OTP."""
    return f"{secrets.randbelow(10 ** length):0{length}d}"


def hash_email_otp(email: str, otp_code: str, salt: str) -> str:
    """Compute keyed HMAC-SHA256 digest bound to server pepper/secret, salt, email, and OTP."""
    pepper = (settings.EMAIL_OTP_PEPPER or settings.SECRET_KEY).encode("utf-8")
    signing_key = hmac.new(pepper, b"certichain:email-otp-hmac-v1", hashlib.sha256).digest()
    msg = f"{salt}:{email.strip().lower()}:{otp_code.strip()}".encode("utf-8")
    return hmac.new(signing_key, msg, hashlib.sha256).hexdigest()


def verify_email_otp_hash(email: str, otp_code: str, salt: str, expected_hash: str) -> bool:
    """Constant-time verification of a 6-digit email OTP against stored keyed HMAC hash."""
    if not email or not otp_code or not salt or not expected_hash:
        return False
    candidate = hash_email_otp(email, otp_code, salt)
    return hmac.compare_digest(candidate, expected_hash)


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
    auth_method: str = "password",
    auth_time: int | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT access token returning (token, jti, expires_at)."""
    now = datetime.now(timezone.utc)
    now_ts = int(now.timestamp())
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    jti = str(uuid.uuid4())
    payload = {
        "sub": subject,
        "role": role,
        "tv": token_version,
        "jti": jti,
        "iat": now_ts,
        "auth_time": auth_time if auth_time is not None else now_ts,
        "auth_method": auth_method,
        "exp": int(expire.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expire


def get_recent_auth_remaining_seconds(token_payload: dict, max_age_seconds: int) -> int:
    """Return remaining seconds inside the recent-authentication window (0 if expired/missing)."""
    raw_auth_time = token_payload.get("auth_time") or token_payload.get("iat")
    if raw_auth_time is None:
        return 0
    try:
        auth_ts = int(raw_auth_time)
    except (TypeError, ValueError):
        return 0
    elapsed = int(datetime.now(timezone.utc).timestamp()) - auth_ts
    if elapsed < 0:
        elapsed = 0
    remaining = max_age_seconds - elapsed
    return max(0, remaining)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token; raises InvalidTokenError on failure."""
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except InvalidTokenError as exc:
        raise exc
