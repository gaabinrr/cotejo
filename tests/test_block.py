"""Bloqueo y generación de candidatos."""

from __future__ import annotations

import pytest

from cotejo.core.block import CandidateGenerator, default_blocking, phonetic_key
from cotejo.core.model import Record
from cotejo.core.prepare import RecordBuilder
from cotejo.core.profile import Profile
from cotejo.core.registry import BLOCKERS

def perfil(extra_field: str = "") -> str:
    """El perfil de las pruebas, con un campo opcional añadido a 'fields'."""
    return f"""
meta: {{ name: bloqueo }}
fields:
  - {{ column: id, role: key }}
  - {{ column: sku, role: code }}
  - {{ column: descripcion, role: text }}
{extra_field}
blocking:
  - {{ blocker: prefix, column: sku, params: {{ n: 4 }} }}
  - {{ blocker: token, column: descripcion }}
"""


PERFIL = perfil()

FILAS = [
    {"id": "1", "sku": "ABCD-1000", "descripcion": "TORNILLO HEXAGONAL"},
    {"id": "2", "sku": "ABCD-1001", "descripcion": "TORNILLO PLANO"},
    {"id": "3", "sku": "ZZZZ-9999", "descripcion": "VALVULA NEUMATICA"},
]


@pytest.fixture()
def records() -> list[Record]:
    return list(RecordBuilder(Profile.from_yaml(PERFIL)).build_many(FILAS))


def test_only_records_that_share_a_key_become_candidates(records) -> None:
    profile = Profile.from_yaml(PERFIL)
    pairs, stats = CandidateGenerator(profile).generate(records)
    assert pairs == [(0, 1)], "el tercer registro no comparte prefijo ni palabras"
    assert stats.total_possible_pairs == 3
    assert stats.reduction > 0


def test_oversized_blocks_are_dropped_and_reported() -> None:
    """Un bloque enorme no aporta información y delata una clave mal elegida."""
    profile = Profile.from_yaml(PERFIL)
    filas = [{"id": str(i), "sku": "SAME-0001", "descripcion": "IGUAL"} for i in range(10)]
    records = list(RecordBuilder(profile).build_many(filas))
    pairs, stats = CandidateGenerator(profile).generate(records, max_block_size=5)
    assert pairs == []
    assert stats.dropped_blocks


def test_within_partition_keeps_comparisons_inside_the_group() -> None:
    profile = Profile.from_yaml(perfil("  - { column: tienda, role: partition, scope: within }"))
    filas = [dict(f, tienda=t) for f, t in zip(FILAS, ["A", "B", "A"])]
    records = list(RecordBuilder(profile).build_many(filas))
    pairs, _ = CandidateGenerator(profile).generate(records)
    assert pairs == [], "los dos ABCD están en tiendas distintas y no deben compararse"


def test_across_partition_only_keeps_cross_group_pairs() -> None:
    profile = Profile.from_yaml(perfil("  - { column: tienda, role: partition, scope: across }"))
    filas = [dict(f, tienda=t) for f, t in zip(FILAS, ["A", "A", "B"])]
    records = list(RecordBuilder(profile).build_many(filas))
    pairs, stats = CandidateGenerator(profile).generate(records)
    assert pairs == []
    assert stats.filtered_by_partition == 1


def test_a_profile_without_blocking_gets_a_reasonable_default() -> None:
    """Un perfil mínimo debe funcionar sin que su autor sepa qué es el bloqueo."""
    profile = Profile.from_yaml(
        "meta: { name: x }\nfields: [{column: id, role: key}, {column: sku, role: code}]"
    )
    specs = default_blocking(profile)
    assert {s.blocker for s in specs} == {"prefix", "suffix", "feature"}


def test_generator_uses_the_default_when_the_profile_declares_none() -> None:
    profile = Profile.from_yaml(
        "meta: { name: x }\nfields: [{column: id, role: key}, {column: d, role: text}]"
    )
    generator = CandidateGenerator(profile)
    assert generator.specs, "sin bloqueo declarado debe haber uno deducido"


@pytest.mark.parametrize(
    "a,b",
    [
        ("GONZALEZ", "GONSALES"),
        ("VELASQUEZ", "BELASQUES"),
        ("HERNANDEZ", "ERNANDES"),
        ("MARTINEZ", "MARTINES"),
    ],
)
def test_phonetic_key_groups_the_usual_spanish_confusions(a: str, b: str) -> None:
    assert phonetic_key(a) == phonetic_key(b)


def test_phonetic_key_still_separates_different_names() -> None:
    assert phonetic_key("GONZALEZ") != phonetic_key("RODRIGUEZ")


def test_ngram_limits_how_many_keys_a_long_value_produces() -> None:
    record = Record(key="1", normalized={"d": "A" * 200})
    assert len(BLOCKERS.call("ngram", record, column="d", n=3, limit=10)) <= 10


def test_every_bundled_blocker_documents_itself() -> None:
    for info in BLOCKERS.describe():
        assert info.summary, f"el bloqueador '{info.name}' no tiene docstring"
