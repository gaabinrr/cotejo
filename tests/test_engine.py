"""El motor de punta a punta.

Estas son las pruebas de aceptación: sobre los archivos de ejemplo, el sistema
debe encontrar exactamente los duplicados reales y rechazar exactamente las
trampas. Cada una de esas trampas corresponde a un falso positivo que costó
detectar en el sistema original.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from cotejo.core.engine import Engine
from cotejo.core.profile import load_profile
from cotejo.io import read_table
from cotejo.profiles import path_of

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def run(profile_name: str, filename: str):
    profile = load_profile(path_of(profile_name))
    return Engine(profile).run(read_table(EXAMPLES / filename))


@pytest.fixture(scope="module")
def retail():
    return run("retail_inventory", "abarrotes.csv")


@pytest.fixture(scope="module")
def industrial():
    return run("industrial_catalog", "refacciones.csv")


# ---------------------------------------------------------------------------
# Inventario de tienda
# ---------------------------------------------------------------------------


def test_retail_finds_the_two_real_duplicates(retail) -> None:
    """El jugo y el atún capturados dos veces con la referencia escrita distinto."""
    encontrados = {frozenset((g.canonical, *g.members)) for g in retail.groups}
    assert encontrados == {frozenset({"1", "2"}), frozenset({"6", "7"})}


def test_retail_rejects_the_different_presentation(retail) -> None:
    """355 ML y 600 ML del mismo jugo, con la misma referencia: no son el mismo."""
    juntos = [g for g in retail.groups if {"1", "3"} <= {g.canonical, *g.members}]
    assert not juntos
    assert retail.stats.vetoed["measure_differs"] > 0


def test_retail_rejects_the_different_multipack(retail) -> None:
    """Galletas de 6 y de 8 piezas: mismo nombre, mismo código, otro artículo."""
    juntos = [g for g in retail.groups if {"4", "5"} <= {g.canonical, *g.members}]
    assert not juntos


def test_retail_canonical_is_the_oldest(retail) -> None:
    grupo = next(g for g in retail.groups if "2" in g.members or g.canonical == "2")
    assert grupo.canonical == "1", "el registro de enero es anterior al de junio"


def test_retail_pairs_reach_full_confidence(retail) -> None:
    assert all(p.score >= retail.profile.thresholds.safe_duplicate for p in retail.pairs)


# ---------------------------------------------------------------------------
# Catálogo industrial
# ---------------------------------------------------------------------------


def test_industrial_joins_the_three_ways_of_writing_the_same_code(industrial) -> None:
    """M-066-68, M 066 68 y M06668 son el mismo tornillo capturado por tres personas."""
    assert len(industrial.groups) == 1
    grupo = industrial.groups[0]
    assert {grupo.canonical, *grupo.members} == {"1", "2", "3"}


def test_industrial_canonical_is_the_oldest_record(industrial) -> None:
    assert industrial.groups[0].canonical == "1"


def test_industrial_rejects_the_family_code(industrial) -> None:
    """N230-026-01-01-02-04 contra ...-13: misma familia, distinto producto."""
    assert industrial.stats.vetoed["segment_numeric_divergence"] == 1


def test_industrial_rejects_the_consecutive_part_number(industrial) -> None:
    """66-30D 397374 contra 397373: números de parte propios de cada uno."""
    assert industrial.stats.vetoed["exclusive_numeric_token"] == 1


def test_industrial_compares_across_plants(industrial) -> None:
    """El duplicado entre centros distintos es justamente el que más interesa."""
    grupo = industrial.groups[0]
    centros = {
        industrial.by_key[k].raw["centro"] for k in (grupo.canonical, *grupo.members)
    }
    assert len(centros) > 1


# ---------------------------------------------------------------------------
# Propiedades del motor
# ---------------------------------------------------------------------------


def test_blocking_avoids_most_comparisons(retail) -> None:
    assert retail.stats.blocking.reduction > 0
    assert retail.stats.blocking.candidate_pairs < retail.stats.blocking.total_possible_pairs


def test_every_reported_pair_carries_its_explanation(retail) -> None:
    for pair in retail.pairs:
        assert pair.explanation.signals, "un puntaje sin señales no se puede revisar"
        assert pair.explanation.vetoes_evaluated


def test_the_stats_add_up(retail) -> None:
    vetados = sum(retail.stats.vetoed.values())
    assert retail.stats.n_evaluated == retail.stats.blocking.candidate_pairs
    assert retail.stats.n_reported <= retail.stats.n_evaluated - vetados


def test_the_run_is_deterministic() -> None:
    """Mismo dato y mismo perfil deben dar el mismo resultado, siempre."""
    a = run("retail_inventory", "abarrotes.csv")
    b = run("retail_inventory", "abarrotes.csv")
    assert [(p.left, p.right, p.score) for p in a.pairs] == [
        (p.left, p.right, p.score) for p in b.pairs
    ]
    assert [(g.canonical, g.members) for g in a.groups] == [
        (g.canonical, g.members) for g in b.groups
    ]


def test_progress_is_reported_without_the_core_knowing_about_the_interface() -> None:
    eventos: list[tuple[str, int, int]] = []
    profile = load_profile(path_of("retail_inventory"))
    Engine(profile, progress=lambda *e: eventos.append(e)).run(
        read_table(EXAMPLES / "abarrotes.csv")
    )
    fases = {phase for phase, _, _ in eventos}
    assert {"preparar", "bloquear", "comparar", "agrupar"} <= fases


def test_an_empty_dataset_does_not_break_anything() -> None:
    profile = load_profile(path_of("retail_inventory"))
    result = Engine(profile).run([])
    assert result.pairs == [] and result.groups == []


def test_compare_explains_a_single_pair(industrial) -> None:
    profile = load_profile(path_of("industrial_catalog"))
    engine = Engine(profile)
    pair = engine.compare(industrial.by_key["1"], industrial.by_key["3"], industrial.records)
    assert pair.score > 0
    assert any(s.name == "same_canonical_code" and s.active for s in pair.explanation.signals)


# ---------------------------------------------------------------------------
# La explicación en lenguaje común
# ---------------------------------------------------------------------------


def test_the_summary_leads_with_the_conclusion(retail) -> None:
    from cotejo.core.explain import summarize_pair

    texto = summarize_pair(retail.pairs[0], retail.by_key, retail.profile)
    primera = texto.splitlines()[0]
    assert "son el mismo" in primera
    assert "de 100" in primera


def test_the_summary_has_no_internal_jargon(retail) -> None:
    """Quien revisa un catálogo no tiene por qué saber qué es un umbral."""
    from cotejo.core.explain import summarize_pair

    texto = summarize_pair(retail.pairs[0], retail.by_key, retail.profile)
    for palabra in ("umbral", "levenshtein", "tfidf", "shared_token", "->"):
        assert palabra not in texto, f"'{palabra}' no debería aparecer en el resumen"


def test_the_summary_does_not_contradict_the_engine(retail) -> None:
    """Si el motor trata dos valores como iguales, el resumen no dice lo contrario.

    ``REF-1001`` y ``REF 1001`` producen el mismo código canónico. Listarlos
    como diferencia mientras se afirma que comparten referencia sería confundir
    a quien lee.
    """
    from cotejo.core.explain import summarize_pair

    pair = next(p for p in retail.pairs if {p.left, p.right} == {"1", "2"})
    texto = summarize_pair(pair, retail.by_key, retail.profile)
    coinciden, _, diferencian = texto.partition("Se diferencian en")
    assert "referencia" in coinciden
    assert "referencia" not in diferencian


def test_the_summary_marks_values_written_differently(retail) -> None:
    from cotejo.core.explain import summarize_pair

    pair = next(p for p in retail.pairs if {p.left, p.right} == {"1", "2"})
    assert "(escrito distinto)" in summarize_pair(pair, retail.by_key, retail.profile)


def test_a_rejected_pair_explains_the_reason_in_words(retail) -> None:
    from cotejo.core.engine import Engine
    from cotejo.core.explain import summarize_pair

    records = retail.by_key
    pair = Engine(retail.profile).compare(records["1"], records["3"], retail.records)
    texto = summarize_pair(pair, records, retail.profile)
    assert "no son el mismo" in texto.splitlines()[0]
    assert "Por qué se descartó" in texto
    assert "La medida" in texto
    assert "355 ML" in texto and ".0" not in texto, "las cifras se escriben como a mano"


def test_the_summary_only_looks_at_the_fields_that_decide(retail) -> None:
    """Existencias, fechas y tiendas nunca participaron en el juicio."""
    from cotejo.core.explain import summarize_pair

    texto = summarize_pair(retail.pairs[0], retail.by_key, retail.profile)
    cuerpo = texto.partition("Por qué")[0]
    for columna in ("existencia", "alta", "tienda"):
        assert columna not in cuerpo


def test_every_veto_has_a_phrase_in_plain_language() -> None:
    """Un veto sin frase se mostraría como un mensaje genérico e inútil."""
    from cotejo.core.explain import _VETO_PHRASES
    from cotejo.core.registry import VETOES

    incluidos = [
        info.name
        for info in VETOES.describe()
        if info.func.__module__.endswith("core.veto.vetoes")
    ]
    faltantes = set(incluidos) - set(_VETO_PHRASES)
    assert not faltantes, f"vetos sin frase legible: {', '.join(sorted(faltantes))}"


def test_every_comparator_has_a_phrase_in_plain_language() -> None:
    from cotejo.core.explain import _SIGNAL_PHRASES
    from cotejo.core.registry import COMPARATORS

    incluidos = [
        info.name
        for info in COMPARATORS.describe()
        if info.func.__module__.endswith("core.compare.comparators")
    ]
    faltantes = set(incluidos) - set(_SIGNAL_PHRASES)
    assert not faltantes, f"comparadores sin frase legible: {', '.join(sorted(faltantes))}"
