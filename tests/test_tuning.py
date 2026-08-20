"""Aprender de lo revisado: umbrales y diagnóstico de reglas."""

from __future__ import annotations


from cotejo.core.tuning import (
    MIN_DECISIONS,
    LabelledPair,
    diagnose_rules,
    suggest_threshold,
)


def labelled(score, confirmed, veto="", signals=()):
    return LabelledPair(score=score, confirmed=confirmed, veto=veto, signals=tuple(signals))


# ---------------------------------------------------------------------------
# Umbrales
# ---------------------------------------------------------------------------


def test_with_too_few_decisions_it_does_not_pretend_to_know() -> None:
    sugerencia = suggest_threshold([labelled(90, True)] * 3, current=50)
    assert not sugerencia.enough_evidence
    assert sugerencia.suggested is None
    assert "más" in sugerencia.reason


def test_it_suggests_raising_the_cut_when_the_low_scores_are_being_rejected() -> None:
    revisado = [labelled(95, True) for _ in range(10)]
    revisado += [labelled(40, False) for _ in range(10)]
    sugerencia = suggest_threshold(revisado, current=30)
    assert sugerencia.suggested > 30
    assert "Subir" in sugerencia.reason


def test_it_suggests_lowering_the_cut_when_good_pairs_are_left_out() -> None:
    revisado = [labelled(60, True) for _ in range(12)]
    revisado += [labelled(95, True) for _ in range(4)]
    sugerencia = suggest_threshold(revisado, current=90)
    assert sugerencia.suggested < 90
    assert "Bajar" in sugerencia.reason


def test_a_perfect_cut_is_left_alone() -> None:
    revisado = [labelled(95, True) for _ in range(10)]
    revisado += [labelled(20, False) for _ in range(10)]
    sugerencia = suggest_threshold(revisado, current=50)
    punto = sugerencia.point_at(sugerencia.suggested)
    assert punto.precision == 1.0
    assert punto.recall == 1.0


def test_vetoed_pairs_do_not_move_the_threshold() -> None:
    """Un veto descarta antes de puntuar: su problema no se arregla con el corte."""
    revisado = [labelled(95, True) for _ in range(MIN_DECISIONS)]
    revisado += [labelled(None, True, veto="measure_differs") for _ in range(20)]
    sugerencia = suggest_threshold(revisado, current=50)
    assert sugerencia.decisions_used == MIN_DECISIONS


def test_if_everything_was_rejected_it_says_so() -> None:
    sugerencia = suggest_threshold([labelled(80, False)] * 20, current=50)
    assert sugerencia.suggested is None
    assert "rechazó" in sugerencia.reason


def test_the_points_cover_the_whole_range() -> None:
    sugerencia = suggest_threshold([labelled(70, True)] * 20, current=50)
    umbrales = [p.threshold for p in sugerencia.points]
    assert min(umbrales) == 0 and max(umbrales) == 100


# ---------------------------------------------------------------------------
# Diagnóstico
# ---------------------------------------------------------------------------


def test_a_veto_that_discards_real_duplicates_is_reported() -> None:
    revisado = [labelled(None, True, veto="measure_differs") for _ in range(4)]
    revisado += [labelled(None, False, veto="measure_differs") for _ in range(4)]
    hallazgos = diagnose_rules(revisado)

    assert len(hallazgos) == 1
    assert hallazgos[0].kind == "veto"
    assert hallazgos[0].rule == "measure_differs"
    assert "confirmaste" in hallazgos[0].message


def test_a_veto_that_works_is_left_alone() -> None:
    revisado = [labelled(None, False, veto="measure_differs") for _ in range(10)]
    assert diagnose_rules(revisado) == []


def test_one_disagreement_is_not_enough_to_accuse_a_rule() -> None:
    """Ninguna regla acierta siempre; señalar la primera discrepancia sería insufrible."""
    revisado = [labelled(None, False, veto="attribute_differs") for _ in range(19)]
    revisado += [labelled(None, True, veto="attribute_differs")]
    assert diagnose_rules(revisado) == []


def test_a_signal_that_fires_on_rejected_pairs_is_reported() -> None:
    revisado = [labelled(80, False, signals=["texto_parecido"]) for _ in range(9)]
    revisado += [labelled(80, True, signals=["texto_parecido"])]
    hallazgos = [h for h in diagnose_rules(revisado) if h.kind == "señal"]

    assert hallazgos and hallazgos[0].rule == "texto_parecido"
    assert "bájale el peso" in hallazgos[0].message


def test_a_useful_signal_is_left_alone() -> None:
    revisado = [labelled(90, True, signals=["mismo_codigo"]) for _ in range(10)]
    assert [h for h in diagnose_rules(revisado) if h.kind == "señal"] == []


def test_findings_come_sorted_by_how_wrong_the_rule_is() -> None:
    revisado = [labelled(None, True, veto="malo") for _ in range(9)]
    revisado += [labelled(None, False, veto="malo")]
    revisado += [labelled(None, True, veto="regular") for _ in range(4)]
    revisado += [labelled(None, False, veto="regular") for _ in range(6)]

    hallazgos = diagnose_rules(revisado)
    assert [h.rule for h in hallazgos] == ["malo", "regular"]


def test_nothing_reviewed_means_nothing_to_say() -> None:
    assert diagnose_rules([]) == []
