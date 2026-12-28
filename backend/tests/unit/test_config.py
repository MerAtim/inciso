import pytest
from pydantic import SecretStr, ValidationError

from inciso.config import Settings, get_settings

SECRET_URL = "postgresql+psycopg://inciso:super-secreta@localhost:5432/inciso"


def test_rejects_database_url_without_psycopg_driver() -> None:
    with pytest.raises(ValidationError, match="postgresql\\+psycopg://"):
        Settings(database_url=SecretStr("postgresql://inciso@localhost/inciso"))


def test_database_url_never_appears_in_repr() -> None:
    settings = Settings(database_url=SecretStr(SECRET_URL))

    assert "super-secreta" not in repr(settings)
    assert "super-secreta" not in str(settings.model_dump())


def test_reads_configuration_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INCISO_DATABASE_URL", SECRET_URL)
    monkeypatch.setenv("INCISO_ENVIRONMENT", "production")
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.database_url.get_secret_value() == SECRET_URL
    assert settings.is_production
    get_settings.cache_clear()


@pytest.mark.parametrize(
    "limit", ["rate_limit_requests", "rate_limit_window_seconds", "max_concurrent_queries"]
)
def test_rejects_a_query_limit_that_is_not_positive(limit: str) -> None:
    with pytest.raises(ValidationError, match=limit):
        Settings.model_validate({"database_url": SECRET_URL, limit: 0})
