"""Agrupamiento: de pares a grupos de registros.

Un par dice que dos registros son el mismo. Los grupos surgen de encadenar esos
pares, y ahí aparece el problema de la transitividad: que A se parezca a B y B
a C no implica que A se parezca a C. Sin salvaguardas, una cadena de parecidos
débiles termina fusionando media familia de productos en un solo grupo.

Por eso el agrupamiento tiene tres defensas:

1. **Re-agrupamiento** — un grupo demasiado grande se recalcula usando solo los
   pares de alta confianza, lo que rompe las cadenas débiles.
2. **Descarte de familias** — si tras re-agrupar el subgrupo sigue siendo
   grande, no son duplicados sino variantes de un mismo producto que se parecen
   entre sí por naturaleza. Se descarta entero.
3. **Descarte de solitarios** — quien se queda sin ningún par fuerte, sale.

Preferimos el silencio al ruido: un duplicado que no reportamos cuesta menos
que veinte falsos que alguien tiene que revisar a mano.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Iterable, Mapping, Sequence

from .model import FieldRole, Group, Pair, Record
from .profile import Profile

__all__ = ["UnionFind", "ClusterStats", "build_groups"]


class UnionFind:
    """Conjuntos disjuntos con compresión de caminos."""

    def __init__(self, items: Iterable[str] = ()) -> None:
        self._parent: dict[str, str] = {item: item for item in items}

    def add(self, item: str) -> None:
        self._parent.setdefault(item, item)

    def find(self, item: str) -> str:
        self.add(item)
        root = item
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[item] != root:
            self._parent[item], item = root, self._parent[item]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self._parent[rb] = ra

    def components(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for item in self._parent:
            out.setdefault(self.find(item), []).append(item)
        return {root: sorted(members) for root, members in out.items()}


@dataclass
class ClusterStats:
    """Qué pasó durante el agrupamiento."""

    components: int = 0
    regrouped: int = 0
    dropped_singletons: int = 0
    dropped_families: int = 0
    records_in_families: int = 0
    groups: int = 0

    def summary(self) -> str:
        return (
            f"{self.groups} grupos · {self.regrouped} re-agrupados · "
            f"{self.dropped_families} familias descartadas "
            f"({self.records_in_families} registros) · "
            f"{self.dropped_singletons} solitarios descartados"
        )


def build_groups(
    pairs: Sequence[Pair],
    records: Mapping[str, Record],
    profile: Profile,
) -> tuple[list[Group], ClusterStats]:
    """Arma los grupos finales a partir de los pares que superaron el umbral."""
    rules = profile.grouping
    threshold = profile.thresholds.minimum_report
    stats = ClusterStats()

    accepted = [p for p in pairs if p.score >= threshold and not p.rejected]
    if not accepted:
        return [], stats

    best_score: dict[str, float] = {}
    for pair in accepted:
        for key in (pair.left, pair.right):
            best_score[key] = max(best_score.get(key, 0.0), pair.score)

    uf = UnionFind()
    for pair in accepted:
        uf.union(pair.left, pair.right)
    components = uf.components()
    stats.components = len(components)

    strong = [p for p in accepted if p.score >= rules.regroup_threshold]
    final: list[list[str]] = []

    for members in components.values():
        if len(members) <= rules.max_members:
            final.append(members)
            continue

        stats.regrouped += 1
        inside = set(members)
        sub = UnionFind(members)
        for pair in strong:
            if pair.left in inside and pair.right in inside:
                sub.union(pair.left, pair.right)

        for subgroup in sub.components().values():
            if len(subgroup) < 2:
                stats.dropped_singletons += 1
            elif len(subgroup) > rules.hard_cap:
                stats.dropped_families += 1
                stats.records_in_families += len(subgroup)
            else:
                final.append(subgroup)

    groups: list[Group] = []
    for index, members in enumerate(sorted(final, key=lambda m: -max(best_score.get(k, 0) for k in m)), start=1):
        if len(members) < 2 and rules.drop_singletons:
            stats.dropped_singletons += 1
            continue
        canonical = choose_canonical(members, records, profile)
        others = [m for m in members if m != canonical]
        others.sort(key=lambda k: -best_score.get(k, 0.0))
        groups.append(
            Group(
                group_id=index,
                canonical=canonical,
                members=others,
                scores={k: best_score.get(k, 0.0) for k in others},
            )
        )

    stats.groups = len(groups)
    return groups, stats


def choose_canonical(
    members: Sequence[str], records: Mapping[str, Record], profile: Profile
) -> str:
    """Elige qué registro del grupo es el original y cuáles los duplicados.

    Por omisión gana el más antiguo: si dos artículos son el mismo, el que se
    dio de alta primero es el que debe sobrevivir. En caso de empate, o si no
    hay fecha, decide la clave más baja para que el resultado sea reproducible.
    """
    rule = profile.grouping.canonical_by

    if rule == "lowest_key":
        return min(members, key=_natural_key)

    if rule == "highest_quantity":
        column = _first_column(profile, FieldRole.QUANTITY)
        if column:
            return max(
                members,
                key=lambda k: (_as_number(records[k].raw.get(column)), -_order(k, members)),
            )
        return min(members, key=_natural_key)

    column = _first_column(profile, FieldRole.DATE)
    if not column:
        return min(members, key=_natural_key)

    def sort_key(key: str) -> tuple[Any, Any]:
        parsed = parse_date(records[key].raw.get(column))
        return (parsed or date.max, _natural_key(key))

    return min(members, key=sort_key)


def _first_column(profile: Profile, role: FieldRole) -> str | None:
    fields = profile.fields_by_role(role)
    return fields[0].column if fields else None


def _order(key: str, members: Sequence[str]) -> int:
    return list(members).index(key)


def _natural_key(key: str) -> tuple[int, Any]:
    """Ordena "10" después de "9", como espera cualquiera que mire la salida."""
    return (0, int(key)) if key.isdigit() else (1, key)


def _as_number(value: Any) -> float:
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return float("-inf")


#: Formatos de fecha que se intentan, en orden.
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%m-%Y", "%Y%m%d")


def parse_date(value: Any) -> date | None:
    """Interpreta una fecha en los formatos que aparecen en datos reales."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        pass
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None
