import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re

_SENSITIVE_PATTERN = re.compile(
    r"(Bearer\s+[A-Za-z0-9\-_\.]+|(?:password|client_secret|code_verifier|id_token|refresh_token|access_token|otp_code|verification_code|otp)['\"]?\s*[:=]\s*['\"]?[^'\"\s,}]+|0x[a-fA-F0-9]{64})",
    re.IGNORECASE,
)


class SensitiveDataRedactingFilter(logging.Filter):
    """Ensure passwords, JWT bearer tokens, SMTP credentials, and raw keys are never logged."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _SENSITIVE_PATTERN.sub("[REDACTED]", record.msg)
        if record.args:
            redacted = []
            for arg in (record.args if isinstance(record.args, tuple) else (record.args,)):
                if isinstance(arg, str):
                    redacted.append(_SENSITIVE_PATTERN.sub("[REDACTED]", arg))
                else:
                    redacted.append(arg)
            record.args = tuple(redacted) if isinstance(record.args, tuple) else redacted[0]
        return True


class JsonStructuredFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, datefmt="%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = getattr(record, "request_id", None)
        if request_id:
            payload["request_id"] = request_id
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=True)


def configure_logging(debug: bool = False, log_dir: str = "") -> None:
    level = logging.DEBUG if debug else logging.INFO
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers.clear()

    redact_filter = SensitiveDataRedactingFilter()
    formatter = JsonStructuredFormatter()

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(redact_filter)
    root_logger.addHandler(stream_handler)

    if log_dir and log_dir.strip():
        target = Path(log_dir.strip())
        target.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            target / "certichain-api.log",
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        file_handler.addFilter(redact_filter)
        root_logger.addHandler(file_handler)
