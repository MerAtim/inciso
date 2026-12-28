"""Configuración de la aplicación, leída de variables de entorno con prefijo INCISO_."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DATABASE_DRIVER = "postgresql+psycopg://"


class Settings(BaseSettings):
    """Parámetros de ejecución. Los secretos son SecretStr: nunca aparecen en logs ni en repr."""

    # El .env vive en la raíz del repo, compartido con el compose. Se lee desde backend/.
    model_config = SettingsConfigDict(env_prefix="INCISO_", env_file="../.env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: SecretStr
    # 127.0.0.1 y no localhost: en Windows, localhost resuelve primero a IPv6.
    ollama_url: HttpUrl = HttpUrl("http://127.0.0.1:11434")
    # El modelo de vectores elegido midiendo (ADR-0008). Cambiarlo obliga a recalcular.
    embedding_model: str = "qwen3-embedding:0.6b"
    # El modelo que redacta las respuestas, elegido midiendo (ADR-0011).
    language_model: str = "gemma4:e4b"
    # Límites del endpoint de consultas (ADR-0013): consultas por cliente en una ventana, y
    # consultas en curso a la vez.
    rate_limit_requests: int = Field(default=5, gt=0)
    rate_limit_window_seconds: int = Field(default=600, gt=0)
    max_concurrent_queries: int = Field(default=1, gt=0)
    # Trazas de cada consulta (ADR-0016): apagadas, a la consola, o por OTLP a un visor como
    # el Jaeger del compose.
    tracing: Literal["off", "console", "otlp"] = "off"
    otlp_endpoint: HttpUrl = HttpUrl("http://127.0.0.1:4318/v1/traces")

    @field_validator("database_url")
    @classmethod
    def _require_psycopg_driver(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(_DATABASE_DRIVER):
            msg = f"INCISO_DATABASE_URL debe usar el driver {_DATABASE_DRIVER}"
            raise ValueError(msg)
        return value

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Configuración única del proceso, tomada del entorno."""
    return Settings()
