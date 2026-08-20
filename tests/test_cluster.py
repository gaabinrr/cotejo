"""Agrupamiento: componentes, re-agrupamiento y elección del canónico."""

from __future__ import annotations

import pytest

from cotejo.core.cluster import UnionFind, build_groups, parse_date
from cotejo.core.model import Explanation, Pair, Record
from cotejo.core.profile import Profile

PERFIL = """
meta: { name: grupos }
fields:
  - { column: id, role: key }
  - { column: sku, role: code }
  - { column: alta, role: date }
  - { column: existencia, role: quantity }
thresholds: { safe_duplicate: 90, review: 70, minimum_report: 50 }
grouping: { max_members: 3, regroup_threshold: 90, hard_cap: 5 }
"""


def pair(a: str, b: str, score: float) -> Pair:
    return Pair(left=a, right=b, score=score, explanation=Explanation(final_score=score))


def records(*keys: str, **fechas: str) -> dict[str, Record]:
    return {
        k: Record(key=k, raw={"id": k, "alta": fechas.get(k, "2024-01-01"), "existencia": "1"})
        for k in keys
    }


def test_union_find_joins_transitively() -> None:
    uf = UnionFind(["a", "b", "c", "d"])
    uf.union("a", "b")
    uf.union("b", "c")
    componentes = uf.components()
    assert sorted(len(m) for m in componentes.values()) == [1, 3]


def test_pairs_below_the_threshold_do_not_form_groups() -> None:
    profile = Profile.from_yaml(PERFIL)
    groups, _ = build_groups([pair("1", "2", 40)], records("1", "2"), profile)
    assert groups == []


def test_a_simple_pair_becomes_a_group_of_two() -> None:
    profile = Profile.from_yaml(PERFIL)
    groups, stats = build_groups([pair("1", "2", 95)], records("1", "2"), profile)
    assert len(groups) == 1
    assert groups[0].size == 2
    assert stats.groups == 1


def test_the_oldest_record_is_the_canonical_one() -> None:
    profile = Profile.from_yaml(PERFIL)
    data = records("1", "2", **{"1": "2024-05-01", "2": "2019-03-11"})
    groups, _ = build_groups([pair("1", "2", 95)], data, profile)
    assert groups[0].canonical == "2", "el que se dio de alta primero es el original"


def test_canonical_can_be_chosen_by_key_instead() -> None:
    profile = Profile.from_yaml(PERFIL + "\ngrouping: { canonical_by: lowest_key }")
    data = records("10", "2", **{"10": "2019-01-01", "2": "2024-01-01"})
    groups, _ = build_groups([pair("10", "2", 95)], data, profile)
    assert groups[0].canonical == "2"


def test_a_chain_of_weak_pairs_gets_broken_up() -> None:
    """Que A se parezca a B y B a C no implica que A se parezca a C."""
    profile = Profile.from_yaml(PERFIL)
    pairs = [
        pair("1", "2", 95),
        pair("2", "3", 60),
        pair("3", "4", 95),
        pair("4", "5", 60),
    ]
    groups, stats = build_groups(pairs, records("1", "2", "3", "4", "5"), profile)
    assert stats.regrouped == 1
    assert sorted(g.size for g in groups) == [2, 2], "quedan los dos pares fuertes, sin la cadena"


def test_a_product_family_is_dropped_whole() -> None:
    """Un grupo grande que sigue unido a puntaje alto son variantes, no duplicados."""
    profile = Profile.from_yaml(PERFIL + "\ngrouping: { max_members: 3, hard_cap: 4 }")
    keys = [str(i) for i in range(1, 8)]
    pairs = [pair(a, b, 99) for i, a in enumerate(keys) for b in keys[i + 1 :]]
    groups, stats = build_groups(pairs, records(*keys), profile)
    assert groups == []
    assert stats.dropped_families == 1
    assert stats.records_in_families == 7


def test_a_record_left_alone_after_regrouping_is_dropped() -> None:
    profile = Profile.from_yaml(PERFIL)
    pairs = [pair("1", "2", 95), pair("2", "3", 60), pair("3", "4", 60), pair("4", "5", 60)]
    groups, stats = build_groups(pairs, records("1", "2", "3", "4", "5"), profile)
    assert stats.dropped_singletons >= 1
    assert all(g.size >= 2 for g in groups)


def test_duplicates_are_listed_by_descending_score() -> None:
    profile = Profile.from_yaml(PERFIL)
    data = records("1", "2", "3", **{"1": "2019-01-01"})
    groups, _ = build_groups([pair("1", "2", 70), pair("1", "3", 95)], data, profile)
    assert groups[0].canonical == "1"
    assert groups[0].members == ["3", "2"]


@pytest.mark.parametrize(
    "value,expected",
    [
        ("2024-01-15", (2024, 1, 15)),
        ("15/01/2024", (2024, 1, 15)),
        ("2024/01/15", (2024, 1, 15)),
        ("20240115", (2024, 1, 15)),
    ],
)
def test_dates_are_read_in_the_formats_that_appear_in_real_data(value, expected) -> None:
    parsed = parse_date(value)
    assert (parsed.year, parsed.month, parsed.day) == expected


def test_an_unreadable_date_does_not_break_the_run() -> None:
    assert parse_date("no es fecha") is None
    assert parse_date("") is None
    assert parse_date(None) is None
