"""Los vetos, incluidos sus casos golden."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from cotejo.core.model import Record
from cotejo.core.registry import VETOES

GOLDEN = Path(__file__).parent / "golden" / "vetoes.yaml"


def make_record(spec: dict[str, Any], key: str = "x") -> Record:
    """Construye un registro directamente, sin pasar por el pipeline."""
    return Record(
        key=key,
        raw={},
        normalized=dict(spec.get("norm") or {}),
        features={k: dict(v) for k, v in (spec.get("features") or {}).items()},
    )


def _cases() -> list[tuple[str, dict, dict]]:
    out = []
    for block in yaml.safe_load(GOLDEN.read_text(encoding="utf-8")):
        for case in block["cases"]:
            out.append((block["rule"], block.get("params", {}), case))
    return out


CASES = _cases()


@pytest.mark.parametrize(
    "rule,params,case", CASES, ids=[f"{r}[{i}]" for i, (r, _, _) in enumerate(CASES)]
)
def test_veto_golden(rule: str, params: dict, case: dict) -> None:
    left = make_record(case["left"], "a")
    right = make_record(case["right"], "b")
    result = VETOES.call(rule, left, right, **params)
    assert result.applies is case["expected"], (
        f"\nveto     {rule}\nesperado {case['expected']}\nobtenido {result.applies}"
        f" ({result.reason})\nrazón    {case['why']}"
    )


def test_a_veto_that_applies_always_explains_itself() -> None:
    """Un veto sin motivo es un número mágico con otro nombre."""
    for rule, params, case in CASES:
        if not case["expected"]:
            continue
        result = VETOES.call(rule, make_record(case["left"]), make_record(case["right"]), **params)
        assert result.reason, f"el veto '{rule}' se activó sin explicar por qué"
        assert result.rule, f"el veto '{rule}' no dice cuál regla fue"


def test_vetoes_are_symmetric() -> None:
    """Comparar A con B debe dar lo mismo que comparar B con A."""
    for rule, params, case in CASES:
        a, b = make_record(case["left"]), make_record(case["right"])
        forward = VETOES.call(rule, a, b, **params)
        backward = VETOES.call(rule, b, a, **params)
        assert forward.applies == backward.applies, f"el veto '{rule}' no es simétrico"


def test_every_veto_has_at_least_one_negative_case() -> None:
    """Un veto que solo se probó cuando dispara no está realmente probado."""
    por_regla: dict[str, set[bool]] = {}
    for rule, _, case in CASES:
        por_regla.setdefault(rule, set()).add(bool(case["expected"]))
    for rule, resultados in por_regla.items():
        assert False in resultados, f"el veto '{rule}' no tiene ningún caso que NO deba dispararlo"


def bundled_vetoes() -> list[str]:
    """Los vetos que trae el paquete, no los que registre una prueba o un plugin."""
    return [
        info.name
        for info in VETOES.describe()
        if info.func.__module__.endswith("core.veto.vetoes")
    ]


def test_all_bundled_vetoes_are_covered_by_golden_cases() -> None:
    cubiertos = {rule for rule, _, _ in CASES}
    faltantes = set(bundled_vetoes()) - cubiertos
    assert not faltantes, f"vetos sin casos golden: {', '.join(sorted(faltantes))}"


def test_every_bundled_veto_documents_itself() -> None:
    for name in bundled_vetoes():
        assert VETOES.get(name).summary, f"el veto '{name}' no tiene docstring"
