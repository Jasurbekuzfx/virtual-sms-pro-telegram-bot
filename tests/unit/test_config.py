import pytest
from pydantic import ValidationError

from app.core.config import Environment, ProviderMode, Settings


def make(**kwargs):
    return Settings(_env_file=None, **kwargs)


def test_csv_lists_from_env(monkeypatch):
    monkeypatch.setenv("OWNER_TELEGRAM_IDS", "111, 222")
    monkeypatch.setenv("ADMIN_ALLOWED_ORIGINS", "https://admin.example.com")
    s = Settings(_env_file=None)
    assert s.owner_telegram_ids == [111, 222]
    assert s.admin_allowed_origins == ["https://admin.example.com"]


def test_currency_normalized_and_validated():
    assert make(wallet_currency="uzs").wallet_currency == "UZS"
    with pytest.raises(ValidationError):
        make(wallet_currency="SOM1")


def test_defaults_are_safe():
    s = make()
    assert s.provider_mode is ProviderMode.MOCK  # never spend real money by default
    assert s.fivesim_api_key is None and s.onlinesim_api_key is None


def test_production_requires_secrets():
    s = make(app_env=Environment.PRODUCTION, provider_mode=ProviderMode.LIVE)
    with pytest.raises(RuntimeError) as exc:
        s.require_production_secrets()
    msg = str(exc.value)
    for name in ("bot_token", "encryption_key", "callback_secret", "jwt_secret", "fivesim_api_key"):
        assert name in msg


def test_production_ok_with_secrets():
    s = make(
        app_env=Environment.PRODUCTION,
        provider_mode=ProviderMode.LIVE,
        bot_token="1:x",
        encryption_key="k",
        callback_secret="c",
        jwt_secret="j",
        onlinesim_api_key="o",
    )
    s.require_production_secrets()


def test_secrets_not_in_repr():
    s = make(fivesim_api_key="super-secret-value")
    assert "super-secret-value" not in repr(s)
