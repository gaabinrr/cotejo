"""Puntaje, rescates y políticas ante datos faltantes."""

from __future__ import annotations


from cotejo.core.model import Record
from cotejo.core.profile import Profile
from cotejo.core.score import Scorer, ScoringContext, build_context

BASE = """
meta: { name: puntaje }
fields:
  - { column: id, role: key }
  - { column: sku, role: code }
  - { column: descripcion, role: text }
  - { column: marca, role: attribute }
scoring:
  signals:
    - { name: mismo_sku, comparator: exact, column: sku, points: 60 }
    - { name: descripcion_parecida, comparator: jaccard, column: descripcion, threshold: 0.5, points: 30 }
    - { name: misma_marca, comparator: exact, column: marca, points: 10 }
  bonuses:
    - { when_signals: 2, points: 5 }
thresholds: { safe_duplicate: 90, review: 70, minimum_report: 50 }
"""


def record(key: str, **values: str) -> Record:
    return Record(key=key, raw=dict(values), normalized=dict(values))


def scorer(yaml_text: str = BASE) -> Scorer:
    return Scorer(Profile.from_yaml(yaml_text))


def test_points_add_up_and_the_bonus_applies() -> None:
    pair = scorer().evaluate(
        record("1", sku="A1", descripcion="TORNILLO HEXAGONAL", marca="ACME"),
        record("2", sku="A1", descripcion="TORNILLO HEXAGONAL", marca="ACME"),
    )
    assert pair.score == 100, "60 + 30 + 10 + 5 de bono, recortado por el tope"
    assert [s.name for s in pair.explanation.signals if s.active] == [
        "mismo_sku",
        "descripcion_parecida",
        "misma_marca",
    ]
    assert pair.explanation.bonuses


def test_a_signal_below_its_threshold_does_not_add() -> None:
    pair = scorer().evaluate(
        record("1", sku="A1", descripcion="TORNILLO HEXAGONAL LARGO", marca="ACME"),
        record("2", sku="A2", descripcion="VALVULA NEUMATICA CHICA", marca="OTRA"),
    )
    assert pair.score == 0
    assert all(not s.active for s in pair.explanation.signals)


def test_the_explanation_records_every_signal_even_the_inactive_ones() -> None:
    """Saber qué NO se activó es tan informativo como saber qué sí."""
    pair = scorer().evaluate(record("1", sku="A1"), record("2", sku="A2"))
    assert len(pair.explanation.signals) == 3
    inactivas = [s for s in pair.explanation.signals if not s.active]
    assert len(inactivas) == 3
    assert all(s.threshold is not None for s in pair.explanation.signals)


def test_a_veto_stops_the_pair_no_matter_the_score() -> None:
    profile = BASE + "\nvetoes:\n  - { rule: attribute_differs, params: { column: marca } }"
    pair = scorer(profile).evaluate(
        record("1", sku="A1", descripcion="TORNILLO", marca="ACME"),
        record("2", sku="A1", descripcion="TORNILLO", marca="OTRA"),
    )
    assert pair.score == 0
    assert pair.rejected
    assert pair.explanation.veto_applied.rule == "attribute_differs"


def test_a_veto_that_no_rescue_covers_skips_the_signals_entirely() -> None:
    """Si nada puede levantar el veto, medir distancias sería trabajo perdido."""
    profile = BASE + "\nvetoes:\n  - { rule: attribute_differs, params: { column: marca } }"
    pair = scorer(profile).evaluate(
        record("1", sku="A1", marca="ACME"), record("2", sku="A1", marca="OTRA")
    )
    assert pair.explanation.signals == []


def test_a_rescue_neutralises_the_veto_when_the_evidence_is_strong() -> None:
    profile = (
        BASE
        + """
vetoes:
  - { rule: attribute_differs, params: { column: marca } }
rescues:
  - when_signals: [mismo_sku]
    neutralizes: [attribute_differs]
    reason: el código idéntico manda sobre la diferencia de marca
"""
    )
    pair = scorer(profile).evaluate(
        record("1", sku="A1", descripcion="TORNILLO", marca="ACME"),
        record("2", sku="A1", descripcion="TORNILLO", marca="OTRA"),
    )
    assert not pair.rejected
    assert pair.score > 0
    assert pair.explanation.rescues


def test_a_rescue_needs_all_of_its_signals() -> None:
    profile = (
        BASE
        + """
vetoes:
  - { rule: attribute_differs, params: { column: marca } }
rescues:
  - when_signals: [mismo_sku, descripcion_parecida]
    neutralizes: [attribute_differs]
"""
    )
    pair = scorer(profile).evaluate(
        record("1", sku="A1", descripcion="TORNILLO HEXAGONAL", marca="ACME"),
        record("2", sku="A1", descripcion="VALVULA NEUMATICA", marca="OTRA"),
    )
    assert pair.rejected, "falta una de las dos señales exigidas por el rescate"


def test_missing_data_is_neutral_by_default() -> None:
    pair = scorer().evaluate(
        record("1", sku="A1", descripcion="TORNILLO", marca=""),
        record("2", sku="A1", descripcion="TORNILLO", marca=""),
    )
    marca = next(s for s in pair.explanation.signals if s.column == "marca")
    assert marca.points == 0
    assert not marca.active


def test_missing_data_can_be_configured_to_penalize() -> None:
    profile = BASE.replace(
        "  - { column: marca, role: attribute }",
        "  - { column: marca, role: attribute, missing: penalize }",
    )
    pair = scorer(profile).evaluate(
        record("1", sku="A1", descripcion="TORNILLO", marca="ACME"),
        record("2", sku="A1", descripcion="TORNILLO", marca=""),
    )
    marca = next(s for s in pair.explanation.signals if s.column == "marca")
    assert marca.points < 0


def test_missing_data_can_discard_the_pair() -> None:
    profile = BASE.replace(
        "  - { column: marca, role: attribute }",
        "  - { column: marca, role: attribute, missing: discard }",
    )
    pair = scorer(profile).evaluate(
        record("1", sku="A1", marca="ACME"), record("2", sku="A1", marca="")
    )
    assert pair.rejected
    assert pair.explanation.veto_applied.rule == "missing:marca"


def test_weighted_mode_needs_no_thresholds() -> None:
    profile = """
meta: { name: ponderado }
fields:
  - { column: id, role: key }
  - { column: sku, role: code, comparator: levenshtein, weight: 2 }
  - { column: descripcion, role: text, comparator: jaccard, weight: 1 }
scoring: { mode: weighted }
"""
    pair = scorer(profile).evaluate(
        record("1", sku="ABC123", descripcion="TORNILLO HEXAGONAL"),
        record("2", sku="ABC124", descripcion="TORNILLO HEXAGONAL"),
    )
    assert 0 < pair.score <= 100
    assert len(pair.explanation.signals) == 2


def test_the_score_never_leaves_its_range() -> None:
    profile = BASE.replace("points: 60", "points: 500")
    pair = scorer(profile).evaluate(
        record("1", sku="A1", descripcion="TORNILLO", marca="ACME"),
        record("2", sku="A1", descripcion="TORNILLO", marca="ACME"),
    )
    assert pair.score == 100
    assert pair.explanation.raw_score > 100, "el crudo se conserva para poder auditarlo"


def test_context_makes_rare_tokens_weigh_more() -> None:
    profile = Profile.from_yaml(BASE)
    records = [
        record(str(i), sku=f"S{i}", descripcion="TORNILLO COMUN", marca="ACME")
        for i in range(50)
    ]
    context = build_context(records, profile)
    field = context.for_column("descripcion")
    assert field.idf("TORNILLO") < field.idf("RARISIMO")


def test_an_empty_context_does_not_break_anything() -> None:
    assert isinstance(ScoringContext().for_column("x").idf("A"), float)
