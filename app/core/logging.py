"""Logging setup with secret and SMS-code redaction.

Every log record passes through :class:`RedactingFilter`, which masks Telegram bot
tokens, bearer tokens, API keys in query strings/JSON, and anything logged under
sensitive keys (``code``, ``sms``, ``text``, ``password``...). This is a safety net:
code must still avoid logging secrets and verification codes in the first place.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Mapping
from typing import Any

MASK = "***"

SENSITIVE_KEYS = frozenset(
    {
        "apikey",
        "api_key",
        "token",
        "access_token",
        "authorization",
        "password",
        "password_hash",
        "secret",
        "code",
        "sms",
        "sms_code",
        "text",
        "full_sms",
    }
)

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Telegram bot token: 123456789:AA... (35 chars)
    (re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{30,}\b"), MASK),
    # Authorization: Bearer xxx
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"), rf"\1{MASK}"),
    # key=value in query strings / form bodies
    (
        re.compile(r"(?i)\b(apikey|api_key|token|access_token|secret|password)=([^&\s\"']+)"),
        rf"\1={MASK}",
    ),
    # "key": "value" in JSON-ish text
    (
        re.compile(
            r"(?i)([\"'](?:apikey|api_key|token|access_token|secret|password|code|sms|text)[\"']"
            r"\s*:\s*)([\"'])(.*?)\2"
        ),
        rf"\1\2{MASK}\2",
    ),
]


def redact_text(value: str) -> str:
    for pattern, replacement in _PATTERNS:
        value = pattern.sub(replacement, value)
    return value


def redact_obj(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, Mapping):
        return {
            k: (MASK if str(k).lower() in SENSITIVE_KEYS else redact_obj(v))
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return type(value)(redact_obj(v) for v in value)
    return value


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - never break logging
            return True
        record.msg = redact_text(message)
        record.args = None
        for key, val in list(record.__dict__.items()):
            if key.lower() in SENSITIVE_KEYS and key not in ("msg", "args"):
                record.__dict__[key] = MASK
            elif isinstance(val, Mapping | list | tuple) and key not in ("args",):
                record.__dict__[key] = redact_obj(val)
        return True


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactingFilter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    # httpx logs full URLs at INFO, which may contain apikey query params.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
