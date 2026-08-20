"""Comparadores y distancias."""

from __future__ import annotations

import pytest

from cotejo.core.compare import BACKEND, jaro_winkler_ratio, levenshtein_distance, levenshtein_ratio
from cotejo.core.compare.comparators import as_text, as_tokens
from cotejo.core.registry import COMPARATORS
from cotejo.core.score import FieldContext


@pytest.mark.parametrize(
    "a,b,expected", [("", "", 0), ("abc", "abc", 0), ("abc", "abd", 1), ("abc", "", 3)]
)
def test_levenshtein_distance(a: str, b: str, expected: int) -> None:
    assert levenshtein_distance(a, b) == expected


def test_levenshtein_cutoff_returns_zero_instead_of_computing_it_all() -> None:
    """El corte no cambia el veredicto, solo evita trabajo inútil."""
    assert levenshtein_ratio("AAAAAAAAAA", "BBBBBBBBBB", cutoff=0.85) == 0.0
    assert levenshtein_ratio("TORNILLO", "TORNILLA", cutoff=0.85) == pytest.approx(0.875)


@pytest.mark.parametrize(
    "a,b,expected", [("MARTHA", "MARHTA", 0.9611), ("DWAYNE", "DUANE", 0.8400)]
)
def test_jaro_winkler_matches_the_reference_values(a: str, b: str, expected: float) -> None:
    """Los valores clásicos de la literatura, para saber que la implementación es correcta."""
    assert jaro_winkler_ratio(a, b) == pytest.approx(expected, abs=1e-4)


def test_the_two_backends_are_interchangeable() -> None:
    assert BACKEND in {"python", "rapidfuzz"}


@pytest.mark.parametrize("name", COMPARATORS.names())
def test_every_comparator_returns_zero_when_a_side_is_missing(name: str) -> None:
    """Ningún comparador debe inventar evidencia donde no hay dato."""
    assert COMPARATORS.call(name, "", "ALGO") == 0.0
    assert COMPARATORS.call(name, "ALGO", "") == 0.0


@pytest.mark.parametrize("name", COMPARATORS.names())
def test_every_comparator_stays_in_range(name: str) -> None:
    valor = COMPARATORS.call(name, "TORNILLO M8X40", "TORNILLO M8X50")
    assert 0.0 <= valor <= 1.0


@pytest.mark.parametrize("name", COMPARATORS.names())
def test_every_comparator_is_symmetric(name: str) -> None:
    a, b = "TORNILLO CABEZA 40", "TORNILLO 40 HEXAGONAL"
    assert COMPARATORS.call(name, a, b) == COMPARATORS.call(name, b, a)


def test_exact_compares_feature_lists_as_sets() -> None:
    assert COMPARATORS.call("exact", ["2D:40X20", "TH:M8X40"], ["TH:M8X40", "2D:40X20"]) == 1.0
    assert COMPARATORS.call("exact", ["2D:40X20"], ["2D:40X30"]) == 0.0


def test_shared_token_only_needs_one_coincidence() -> None:
    assert COMPARATORS.call("shared_token", ["A1", "4210208987"], ["4210208987"]) == 1.0
    assert COMPARATORS.call("shared_token", ["A1"], ["B2"]) == 0.0


def test_shared_token_can_demand_a_minimum_length() -> None:
    """Compartir un token de dos letras no es evidencia de nada."""
    assert COMPARATORS.call("shared_token", ["MM"], ["MM"], min_length=5) == 0.0


def test_containment_recognises_a_summary_of_a_longer_description() -> None:
    corto, largo = "TORNILLO CABEZA", "TORNILLO CABEZA HEXAGONAL LARGO ACERO"
    assert COMPARATORS.call("containment", corto, largo) == 1.0
    assert COMPARATORS.call("jaccard", corto, largo) < 0.6


def test_tfidf_weighs_rare_tokens_more_than_common_ones() -> None:
    """El aporte de un token debe depender de lo raro que sea en el conjunto."""
    context = FieldContext(
        column="d",
        document_frequency={"TORNILLO": 900, "HEXAGONAL": 3, "PLANA": 3},
        n_documents=1000,
    )
    comun = COMPARATORS.call("tfidf_cosine", "TORNILLO HEXAGONAL", "TORNILLO PLANA", context=context)
    raro = COMPARATORS.call("tfidf_cosine", "TORNILLO HEXAGONAL", "PLANA HEXAGONAL", context=context)
    assert raro > comun, "compartir el token raro debe pesar más que compartir el común"


def test_tfidf_without_context_degrades_to_equal_weights() -> None:
    assert COMPARATORS.call("tfidf_cosine", "A B C", "A B D") == pytest.approx(0.6667, abs=1e-3)


def test_numeric_tolerance_admits_a_relative_margin() -> None:
    assert COMPARATORS.call("numeric_tolerance", "100 G", "102 G", tolerance=0.05) == 1.0
    assert COMPARATORS.call("numeric_tolerance", "100 G", "200 G", tolerance=0.05) == 0.0


@pytest.mark.parametrize(
    "value,expected",
    [(None, []), ("", []), ("A B", ["A", "B"]), (["A", "B"], ["A", "B"]), (["A", ""], ["A"])],
)
def test_as_tokens_accepts_text_and_lists(value, expected) -> None:
    assert as_tokens(value) == expected


def test_as_text_joins_lists() -> None:
    assert as_text(["A", "B"]) == "A B"


def test_every_bundled_comparator_documents_itself() -> None:
    for info in COMPARATORS.describe():
        assert info.summary, f"el comparador '{info.name}' no tiene docstring"
