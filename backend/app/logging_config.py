"""Small standard-library JSON logging with best-effort secret redaction."""

from __future__ import annotations

import json
import logging
import re
import traceback
from datetime import UTC, datetime
from typing import ClassVar


class SecretRedactionFilter(logging.Filter):
    """Redact common credential forms before records reach configured handlers.

    This is defense in depth, not permission to log request bodies or credentials.
    Application code should avoid logging sensitive values in the first place.
    """

    _assignment_pattern: ClassVar[re.Pattern[str]] = re.compile(
        r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|password|secret|authorization)"
        r"\b\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
    )
    _token_patterns: ClassVar[tuple[re.Pattern[str], ...]] = (
        re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*"),
        re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
    )

    @classmethod
    def redact(cls, value: str) -> str:
        """Return text with common secret assignments and token strings hidden."""
        redacted = value
        for pattern in cls._token_patterns:
            redacted = pattern.sub("[REDACTED]", redacted)
        return cls._assignment_pattern.sub(lambda match: f"{match.group(1)}=[REDACTED]", redacted)

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = self.redact(record.getMessage())
        record.args = ()
        if record.exc_info:
            formatted = "".join(traceback.format_exception(*record.exc_info))
            record.exc_text = self.redact(formatted)
            record.exc_info = None
        if record.stack_info:
            record.stack_info = self.redact(record.stack_info)
        return True


class JsonLogFormatter(logging.Formatter):
    """Emit one JSON object per log record for easy local inspection."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, str] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_text:
            payload["exception"] = record.exc_text
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str) -> None:
    """Configure a redacting JSON console handler; never log request bodies."""
    handler = logging.StreamHandler()
    handler.addFilter(SecretRedactionFilter())
    handler.setFormatter(JsonLogFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level)
