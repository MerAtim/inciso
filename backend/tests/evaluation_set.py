"""Lectura del set de evaluación para los tests que lo validan."""

import tomllib
from pathlib import Path
from typing import Any

EVALUATION_SET = Path(__file__).resolve().parents[1] / "evaluation" / "questions.toml"


def questions() -> list[dict[str, Any]]:
    with EVALUATION_SET.open("rb") as file:
        data: list[dict[str, Any]] = tomllib.load(file)["questions"]
    return data
