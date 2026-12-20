import json
import logging

from app.logging_config import JsonLogFormatter, SecretRedactionFilter


def test_filter_redacts_api_keys_bearer_tokens_and_openai_style_tokens() -> None:
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="api_key=%s authorization=Bearer %s token=%s",
        args=("private-value", "private-bearer", "sk-12345678901234567890"),
        exc_info=None,
    )

    assert SecretRedactionFilter().filter(record)
    message = record.getMessage()

    assert "private-value" not in message
    assert "private-bearer" not in message
    assert "sk-12345678901234567890" not in message
    assert "[REDACTED]" in message


def test_json_formatter_emits_structured_log_fields() -> None:
    record = logging.LogRecord(
        name="jarvis.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="service ready",
        args=(),
        exc_info=None,
    )

    payload = json.loads(JsonLogFormatter().format(record))

    assert payload["level"] == "INFO"
    assert payload["logger"] == "jarvis.test"
    assert payload["message"] == "service ready"
    assert payload["timestamp"].endswith("+00:00")
