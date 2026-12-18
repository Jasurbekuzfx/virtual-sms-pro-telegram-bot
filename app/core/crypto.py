"""Symmetric encryption for sensitive data at rest (SMS codes and texts).

Uses Fernet (AES-128-CBC + HMAC-SHA256). The key comes from ``ENCRYPTION_KEY``.
Supports key rotation: ``ENCRYPTION_KEY`` may hold several comma-separated keys;
the first encrypts, all are tried for decryption.
"""

from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import Environment, get_settings


class EncryptionNotConfiguredError(RuntimeError):
    pass


class DecryptionError(ValueError):
    pass


def generate_key() -> str:
    return Fernet.generate_key().decode()


def build_cipher(keys: str) -> MultiFernet:
    parts = [k.strip() for k in keys.split(",") if k.strip()]
    if not parts:
        raise EncryptionNotConfiguredError("ENCRYPTION_KEY is empty")
    return MultiFernet([Fernet(k.encode()) for k in parts])


@lru_cache
def _cipher() -> MultiFernet:
    settings = get_settings()
    if settings.encryption_key is None:
        if settings.app_env is Environment.PRODUCTION:
            raise EncryptionNotConfiguredError("ENCRYPTION_KEY must be set in production")
        raise EncryptionNotConfiguredError(
            "ENCRYPTION_KEY is not set. Generate one with: "
            "python -c 'from app.core.crypto import generate_key; print(generate_key())'"
        )
    return build_cipher(settings.encryption_key.get_secret_value())


def encrypt(plaintext: str) -> str:
    return _cipher().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str:
    try:
        return _cipher().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise DecryptionError("Cannot decrypt value (wrong key or corrupted data)") from exc


def reset_cipher_cache() -> None:
    _cipher.cache_clear()
