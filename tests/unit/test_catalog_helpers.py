from app.db.models import flag_emoji


def test_flag_emoji():
    assert flag_emoji("uz") == "🇺🇿"
    assert flag_emoji("RU") == "🇷🇺"
    assert flag_emoji("x") == "🏳️"
    assert flag_emoji("1a") == "🏳️"
