#!/usr/bin/env bash
# Chequeos de calidad del backend: uno por nombre, o todos.
# Uso: scripts/check-backend.sh [format|lint|types|layers|migrations|tests|retrieval|all]
#
# Lo ejecutan el hook pre-push (local) y el pipeline de CI, con los mismos
# nombres. Es a propósito: un chequeo que se agrega acá entra en los dos lados a
# la vez y no pueden separarse. La CI sigue siendo la autoridad.
set -euo pipefail

raiz="$(git rev-parse --show-toplevel)"
cd "$raiz/backend"

# En Windows la consola no toma UTF-8 por defecto y la salida lleva tildes.
export PYTHONIOENCODING=utf-8

# Formato y estilo son distintos: `ruff format` acomoda, `ruff check` busca
# problemas. Pasar uno no implica pasar el otro.
format() { uv run ruff format --check .; }
lint() { uv run ruff check .; }
types() { uv run mypy; }
layers() { uv run lint-imports; }

# Las migraciones se prueban de ida y de vuelta contra una base real (ADR-0007):
# se aplican, `alembic check` compara el modelo con la base, se revierten hasta
# el principio y se vuelven a aplicar, que es como quedan para los tests.
migrations() {
  if [[ -z "${INCISO_DATABASE_URL:-}" ]]; then
    echo "Aviso: sin INCISO_DATABASE_URL se omite el chequeo de migraciones. Lo verifica la CI." >&2
    return 0
  fi
  uv run alembic upgrade head
  uv run alembic check
  uv run alembic downgrade base
  uv run alembic upgrade head
}

# Los tests de integración necesitan un PostgreSQL de verdad. Sin base, corren
# los demás y la cobertura no se compara contra el mínimo: no se afirma un
# número que no se midió. La CI siempre tiene base y siempre lo compara.
tests() {
  if [[ -z "${INCISO_DATABASE_URL:-}" ]]; then
    {
      echo "Aviso: sin INCISO_DATABASE_URL no corren los tests de integración."
      echo "  * Levantá la base: docker compose up --detach --wait db"
      echo "  * Y exportá (con 127.0.0.1, no localhost, por IPv6 en Windows):"
      echo "      export INCISO_DATABASE_URL=postgresql+psycopg://inciso:<clave de .env>@127.0.0.1:55433/inciso"
      echo "  * La CI corre todos los tests con el mínimo de cobertura puesto."
    } >&2
    uv run pytest -m "not integration" --cov --cov-report=term-missing --cov-fail-under=0
    return
  fi
  uv run pytest --cov --cov-report=term-missing
}

# La búsqueda se mide con el fixture del set de evaluación (ADR-0005): carga el corpus y
# sus vectores en la base y falla si queda debajo del mínimo. No necesita Ollama.
retrieval() {
  if [[ -z "${INCISO_DATABASE_URL:-}" ]]; then
    echo "Aviso: sin INCISO_DATABASE_URL no se mide la búsqueda. Lo verifica la CI." >&2
    return 0
  fi
  uv run python -m inciso.check_retrieval
}

all() {
  local chequeo
  for chequeo in format lint types layers migrations tests retrieval; do
    echo "== backend: ${chequeo}"
    "$chequeo"
  done
}

chequeo="${1:-all}"
case "$chequeo" in
  format | lint | types | layers | migrations | tests | retrieval | all) "$chequeo" ;;
  *)
    echo "Chequeo desconocido: ${chequeo}." >&2
    echo "Válidos: format, lint, types, layers, migrations, tests, retrieval, all" >&2
    exit 2
    ;;
esac
