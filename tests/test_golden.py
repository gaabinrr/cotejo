"""Casos golden: entrada conocida, salida esperada, razón documentada.

Estos casos son la evidencia de que las heurísticas hacen lo que decimos que
hacen. Cada uno lleva un campo ``why`` que explica la decisión de diseño; si
un caso falla, el mensaje del test muestra esa razón para que quien lo repare
sepa qué se estaba protegiendo.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import pytest
import yaml

from cotejo.core.registry import EXTRACTORS, NORMALIZERS

GOLDEN_DIR = Path(__file__).parent / "golden"


def _load(name: str) -> list[dict[str, Any]]:
    return yaml.safe_load((GOLDEN_DIR / name).read_text(encoding="utf-8"))


def _flatten(name: str, key: str) -> Iterator[tuple[str, dict[str, Any], dict[str, Any]]]:
    for block in _load(name):
        rule = block[key]
        params = block.get("params", {})
        for case in block["cases"]:
            yield rule, params, case


def _ids(kind: str, name: str, key: str) -> list[str]:
    return [
        f"{rule}-{i}"
        for i, (rule, _, _) in enumerate(_flatten(name, key))
    ]


NORMALIZATION_CASES = list(_flatten("normalization.yaml", "rule"))
EXTRACTION_CASES = list(_flatten("extraction.yaml", "extractor"))


@pytest.mark.parametrize(
    "rule,params,case",
    NORMALIZATION_CASES,
    ids=[f"{r}[{i}]" for i, (r, _, _) in enumerate(NORMALIZATION_CASES)],
)
def test_normalization_golden(rule: str, params: dict, case: dict) -> None:
    result = NORMALIZERS.call(rule, case["input"], **params)
    assert result == case["expected"], (
        f"\nregla    {rule}\nentrada  {case['input']!r}"
        f"\nesperado {case['expected']!r}\nobtenido {result!r}"
        f"\nrazón    {case['why']}"
    )


@pytest.mark.parametrize(
    "extractor,params,case",
    EXTRACTION_CASES,
    ids=[f"{e}[{i}]" for i, (e, _, _) in enumerate(EXTRACTION_CASES)],
)
def test_extraction_golden(extractor: str, params: dict, case: dict) -> None:
    result = EXTRACTORS.call(extractor, case["input"], **params)
    assert result == case["expected"], (
        f"\nextractor {extractor}\nentrada   {case['input']!r}"
        f"\nesperado  {case['expected']!r}\nobtenido  {result!r}"
        f"\nrazón     {case['why']}"
    )


def test_every_golden_case_documents_its_reason() -> None:
    """Un caso sin ``why`` es un caso que nadie podrá mantener en seis meses."""
    for rule, _, case in NORMALIZATION_CASES + EXTRACTION_CASES:
        assert case.get("why"), f"el caso de '{rule}' con entrada {case['input']!r} no explica su razón"
