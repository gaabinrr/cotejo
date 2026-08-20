"""Los catálogos sintéticos y la medición contra su verdad.

Estas son las pruebas de no-regresión más exigentes del proyecto: no comprueban
que una función devuelva lo esperado, sino que **el sistema completo siga
encontrando lo que hay** sobre cuatro dominios distintos.

Sobre lo que miden y lo que no: el generador y el motor comparten supuestos
—uno produce las deformaciones que el otro sabe reconocer—, así que un 100 %
aquí no significa un 100 % sobre un catálogo real. Lo que sí garantiza es que
un cambio en las reglas no rompa en silencio algo que antes funcionaba.
"""

from __future__ import annotations

import pytest

from cotejo.core.engine import Engine
from cotejo.core.profile import load_profile
from cotejo.evaluate import evaluate, grouped_pairs
from cotejo.profiles import path_of
from cotejo.samples import DOMAINS, generate, read_truth, write_sample

#: Qué perfil corresponde a cada dominio.
PAIRINGS = [
    ("retail", "retail_inventory"),
    ("industrial", "industrial_catalog"),
    ("contacts", "crm_contacts"),
    ("bibliography", "bibliography"),
]

SIZE = 800


# ---------------------------------------------------------------------------
# El generador
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("domain", sorted(DOMAINS))
def test_every_domain_generates_what_it_promises(domain: str) -> None:
    sample = generate(domain, 300)
    assert len(sample.rows) == 300
    assert sample.duplicates, "un generador sin duplicados no sirve para medir nada"
    assert sample.traps, "un generador sin trampas premia al sistema que dice que sí a todo"
    assert set(sample.rows[0]) == set(sample.columns)


@pytest.mark.parametrize("domain", sorted(DOMAINS))
def test_generation_is_reproducible(domain: str) -> None:
    """Misma semilla, mismo archivo: si no, medir no significaría nada."""
    a = generate(domain, 200)
    b = generate(domain, 200)
    assert a.rows == b.rows
    assert [p.key for p in a.seeded] == [p.key for p in b.seeded]


@pytest.mark.parametrize("domain", sorted(DOMAINS))
def test_seeded_pairs_point_to_rows_that_exist(domain: str) -> None:
    sample = generate(domain, 150)
    claves = {row["id"] for row in sample.rows}
    for pair in sample.seeded:
        assert pair.left in claves and pair.right in claves


def test_keys_are_unique() -> None:
    sample = generate("retail", 500)
    claves = [row["id"] for row in sample.rows]
    assert len(claves) == len(set(claves))


def test_an_unknown_domain_lists_the_available_ones() -> None:
    with pytest.raises(ValueError, match="retail"):
        generate("inexistente", 10)


def test_the_truth_travels_in_its_own_file(tmp_path) -> None:
    """Dentro de los datos, la respuesta contaminaría cualquier medición."""
    sample = generate("retail", 100)
    datos = tmp_path / "catalogo.csv"
    verdad = tmp_path / "verdad.csv"
    write_sample(sample, datos, truth_path=verdad)

    assert datos.exists() and verdad.exists()
    assert "duplicado" not in datos.read_text(encoding="utf-8-sig")

    leida = read_truth(verdad)
    assert [p.key for p in leida] == [p.key for p in sample.seeded]


# ---------------------------------------------------------------------------
# La medición
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def measured() -> dict[str, object]:
    out = {}
    for domain, profile_name in PAIRINGS:
        sample = generate(domain, SIZE)
        profile = load_profile(path_of(profile_name))
        result = Engine(profile).run(sample.rows)
        out[domain] = evaluate(result, sample.seeded)
    return out


@pytest.mark.parametrize("domain,profile_name", PAIRINGS)
def test_each_profile_finds_the_duplicates_that_were_seeded(measured, domain, profile_name) -> None:
    evaluation = measured[domain]
    assert evaluation.recall >= 0.95, (
        f"{profile_name} solo encontró el {evaluation.recall:.0%} de los duplicados; "
        f"se perdió {len(evaluation.missed)}"
    )


@pytest.mark.parametrize("domain,profile_name", PAIRINGS)
def test_no_profile_falls_for_the_traps(measured, domain, profile_name) -> None:
    """Encontrarlo todo es fácil si se dice que sí a todo. Las trampas lo impiden."""
    evaluation = measured[domain]
    assert evaluation.trap_rate == 0.0, (
        f"{profile_name} juntó {evaluation.traps_fallen} parejas que no son el mismo elemento: "
        + ", ".join(f"{p.left}/{p.right} ({p.reason})" for p in evaluation.fallen[:5])
    )


@pytest.mark.parametrize("domain,profile_name", PAIRINGS)
def test_each_profile_stays_precise(measured, domain, profile_name) -> None:
    assert measured[domain].precision >= 0.95


def test_the_metrics_are_consistent(measured) -> None:
    for evaluation in measured.values():
        assert evaluation.duplicates_found + len(evaluation.missed) == evaluation.duplicates_seeded
        assert evaluation.traps_fallen == len(evaluation.fallen)
        assert 0.0 <= evaluation.recall <= 1.0
        assert 0.0 <= evaluation.precision <= 1.0


def test_grouped_pairs_includes_records_joined_through_a_third() -> None:
    """Estar en el mismo grupo es la afirmación del sistema, venga como venga."""
    from cotejo.core.model import Group
    from cotejo.core.engine import RunResult
    from cotejo.core.score import ScoringContext

    profile = load_profile(path_of("retail_inventory"))
    result = RunResult(
        profile=profile,
        records=[],
        pairs=[],
        groups=[Group(group_id=1, canonical="a", members=["b", "c"])],
        stats=None,  # type: ignore[arg-type]
        context=ScoringContext(),
    )
    assert grouped_pairs(result) == {
        frozenset({"a", "b"}),
        frozenset({"a", "c"}),
        frozenset({"b", "c"}),
    }


def test_an_empty_evaluation_does_not_divide_by_zero() -> None:
    from cotejo.evaluate import Evaluation

    empty = Evaluation()
    assert empty.recall == 0.0
    assert empty.precision == 0.0
    assert empty.trap_rate == 0.0
