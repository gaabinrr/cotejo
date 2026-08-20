"""Reglas de normalización y su encadenado."""

from __future__ import annotations

import pytest

from cotejo.core.normalize import NormalizationPipeline, NormalizationStep
from cotejo.core.registry import NORMALIZERS
from cotejo.errors import UnknownRuleError

CANONICAL = ["trim", "strip_invisible", "unify_dashes", "uppercase", "strip_accents", "collapse_spaces"]


def test_pipeline_applies_rules_in_order() -> None:
    pipeline = NormalizationPipeline.from_spec(CANONICAL)
    assert pipeline.apply("  Válvula   neumática  ") == "VALVULA NEUMATICA"


def test_pipeline_accepts_the_three_yaml_shapes() -> None:
    pipeline = NormalizationPipeline.from_spec(
        ["trim", {"rule": "uppercase"}, {"rule": "strip_accents", "params": {"keep_enye": True}}]
    )
    assert [s.rule for s in pipeline] == ["trim", "uppercase", "strip_accents"]
    assert pipeline.apply(" peña ") == "PEÑA"


def test_pipeline_validates_rule_names_when_it_is_built() -> None:
    """Un nombre mal escrito falla al construir, no a la mitad del proceso."""
    with pytest.raises(UnknownRuleError):
        NormalizationPipeline.from_spec(["trim", "uppercas"])


def test_trace_records_every_step_and_marks_the_ones_that_changed() -> None:
    pipeline = NormalizationPipeline.from_spec(CANONICAL)
    trace = pipeline.trace("  Válvula  ")

    assert len(trace.steps) == len(CANONICAL)
    assert trace.result == "VALVULA"
    assert trace.source == "  Válvula  "
    cambiadas = [s.rule for s in trace.changed_steps]
    assert cambiadas == ["trim", "uppercase", "strip_accents"]
    assert all(s.before != s.after for s in trace.changed_steps)


def test_trace_and_apply_always_agree() -> None:
    """La traza no puede ser una reconstrucción aproximada del resultado."""
    pipeline = NormalizationPipeline.from_spec(CANONICAL + ["contextual_dot", "collapse_spaces"])
    for value in ["NR.39 Válvula", "  ", "A05B-2255-C101", "2.5 MM"]:
        assert pipeline.trace(value).result == pipeline.apply(value)


@pytest.mark.parametrize("value", ["  Válvula NR.39  ", "M-066-68", "40 X 20", ""])
def test_normalization_is_idempotent(value: str) -> None:
    """Normalizar dos veces debe dar lo mismo que normalizar una."""
    pipeline = NormalizationPipeline.from_spec(
        CANONICAL + ["contextual_dot", "merge_alphanumeric_segments", "collapse_spaces"]
    )
    once = pipeline.apply(value)
    assert pipeline.apply(once) == once


@pytest.mark.parametrize("value,expected", [(None, ""), (float("nan"), ""), (12.0, "12"), (7, "7")])
def test_pipeline_tolerates_what_the_readers_produce(value, expected: str) -> None:
    """Los lectores devuelven nulos y números; el pipeline no debe enterarse."""
    assert NormalizationPipeline.from_spec(["trim"]).apply(value) == expected


def test_empty_pipeline_returns_the_value_untouched() -> None:
    assert NormalizationPipeline().apply(" tal cual ") == " tal cual "


def test_every_bundled_rule_documents_itself() -> None:
    for info in NORMALIZERS.describe():
        assert info.summary, f"el normalizador '{info.name}' no tiene docstring"


def test_step_parse_rejects_nonsense() -> None:
    with pytest.raises(ValueError):
        NormalizationStep.parse({"params": {}})
    with pytest.raises(TypeError):
        NormalizationStep.parse(42)
