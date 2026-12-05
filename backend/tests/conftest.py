import pytest

from app import config


@pytest.fixture(autouse=True)
def no_real_alert(monkeypatch):
    """Même si .env contient de vrais identifiants SMTP, aucun test n'envoie d'e-mail réel."""
    monkeypatch.setattr(config, "ALERT_EMAIL_TO", "")
    monkeypatch.setattr(config, "SMTP_HOST", "")
    monkeypatch.setattr(config, "SMTP_USER", "")
    monkeypatch.setattr(config, "SMTP_PASSWORD", "")
