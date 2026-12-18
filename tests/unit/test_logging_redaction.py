import logging

from app.core.logging import MASK, RedactingFilter, redact_obj, redact_text


def test_bot_token_redacted():
    out = redact_text("token is 123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsawQ ok")
    assert "AAHdq" not in out and MASK in out


def test_bearer_and_query_keys_redacted():
    out = redact_text(
        "Authorization: Bearer eyJhbGciOi.abc GET /api/getNum.php?apikey=SECRET1&service=tg"
    )
    assert "eyJhbGciOi" not in out
    assert "SECRET1" not in out
    assert "service=tg" in out


def test_json_code_redacted():
    out = redact_text('{"code": "123456", "status": "ok", "text": "Your code 123456"}')
    assert "123456" not in out
    assert '"status": "ok"' in out


def test_redact_obj_sensitive_keys():
    data = {"order": 1, "code": "4321", "nested": {"apikey": "k", "x": [{"sms": "hi"}]}}
    out = redact_obj(data)
    assert out == {"order": 1, "code": MASK, "nested": {"apikey": MASK, "x": [{"sms": MASK}]}}


def test_filter_on_record(caplog):
    logger = logging.getLogger("test.redact")
    logger.addFilter(RedactingFilter())
    with caplog.at_level(logging.INFO, logger="test.redact"):
        logger.info("calling %s", "https://onlinesim.io/api/getState.php?apikey=XYZ123")
    assert "XYZ123" not in caplog.text
