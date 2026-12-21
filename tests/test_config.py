import importlib

import pytest

from app import create_app


def test_create_app_recusa_sem_variaveis_obrigatorias(monkeypatch):
    for var in ("SECRET_KEY", "JWT_SECRET_KEY", "DATABASE_URL"):
        monkeypatch.delenv(var, raising=False)
    # Impede que um .env local recoloque as variáveis durante o reload.
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    import config

    try:
        importlib.reload(config)
        with pytest.raises(RuntimeError) as exc:
            create_app(config.Config)
        assert "JWT_SECRET_KEY" in str(exc.value)
    finally:
        monkeypatch.undo()
        importlib.reload(config)


def test_create_app_de_teste_sobe(app):
    assert app.config["TESTING"] is True
