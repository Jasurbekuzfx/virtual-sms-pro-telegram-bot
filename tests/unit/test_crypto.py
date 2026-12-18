import pytest
from pydantic import SecretStr

from app.core import crypto
from app.core.config import get_settings


@pytest.fixture
def with_key(monkeypatch):
    key = crypto.generate_key()
    monkeypatch.setattr(get_settings(), "encryption_key", SecretStr(key))
    crypto.reset_cipher_cache()
    yield key
    crypto.reset_cipher_cache()


def test_roundtrip(with_key):
    token = crypto.encrypt("Kod: 482913")
    assert "482913" not in token
    assert crypto.decrypt(token) == "Kod: 482913"


def test_ciphertexts_differ(with_key):
    assert crypto.encrypt("same") != crypto.encrypt("same")


def test_wrong_key_fails(with_key):
    token = crypto.encrypt("secret")
    other = crypto.build_cipher(crypto.generate_key())
    with pytest.raises(Exception):  # noqa: B017
        other.decrypt(token.encode())


def test_key_rotation(monkeypatch):
    old, new = crypto.generate_key(), crypto.generate_key()
    monkeypatch.setattr(get_settings(), "encryption_key", SecretStr(old))
    crypto.reset_cipher_cache()
    token = crypto.encrypt("rotate me")
    monkeypatch.setattr(get_settings(), "encryption_key", SecretStr(f"{new},{old}"))
    crypto.reset_cipher_cache()
    assert crypto.decrypt(token) == "rotate me"
    crypto.reset_cipher_cache()


def test_missing_key_raises(monkeypatch):
    monkeypatch.setattr(get_settings(), "encryption_key", None)
    crypto.reset_cipher_cache()
    with pytest.raises(crypto.EncryptionNotConfiguredError):
        crypto.encrypt("x")
    crypto.reset_cipher_cache()


def test_corrupted_token(with_key):
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt("not-a-token")
