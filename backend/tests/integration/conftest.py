import os

import pytest


@pytest.fixture
def database_url() -> str:
    url = os.environ.get("INCISO_DATABASE_URL")
    if url is None:
        if os.environ.get("CI"):
            pytest.fail("En CI los tests de integración requieren INCISO_DATABASE_URL")
        pytest.skip("INCISO_DATABASE_URL no está definida: se omite el test contra PostgreSQL")
    return url


@pytest.fixture
def ollama_url() -> str:
    # La CI no tiene Ollama (ADR-0005: allí se usan vectores precalculados), así que estos
    # tests corren solo en local, cuando se define la variable a propósito.
    url = os.environ.get("INCISO_OLLAMA_URL")
    if url is None:
        pytest.skip("INCISO_OLLAMA_URL no está definida: se omite el test contra Ollama")
    return url
