"""El proyecto guardado en un archivo.

Un archivo ``.cotejo`` es una base SQLite —parte de Python, sin nada que
instalar— que conserva lo que no debería perderse al cerrar la ventana: el
perfil con el que se trabajó, las ejecuciones que se hicieron y, sobre todo,
**las decisiones de quien revisó**.

Esas decisiones son lo más valioso del archivo. Los resultados se pueden volver
a calcular en segundos; el juicio de una persona sobre doscientos pares, no. Y
son la única medida honesta del sistema sobre datos reales: de lo revisado,
cuánto era duplicado de verdad.

Se guarda el perfil como texto y no como tablas a propósito. El perfil ya tiene
un formato bueno —YAML legible y versionable—, y descomponerlo en filas solo
añadiría una forma de que las dos representaciones se contradigan.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..core.model import Pair
from ..core.profile import Profile

__all__ = ["ProjectStore", "StoredDecision", "StoredRun", "CachedRecords", "SCHEMA_VERSION"]

#: Versión del esquema. Se comprueba al abrir para no leer un archivo de una
#: versión futura como si fuera de esta. Un archivo de una versión anterior se
#: pone al día solo: las tablas nuevas se crean y la versión se actualiza.
SCHEMA_VERSION = 2

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    path      TEXT NOT NULL,
    rows      INTEGER NOT NULL,
    loaded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL,
    yaml     TEXT NOT NULL,
    saved_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER REFERENCES profiles(id),
    ran_at     TEXT NOT NULL,
    n_records  INTEGER NOT NULL,
    n_pairs    INTEGER NOT NULL,
    n_groups   INTEGER NOT NULL,
    seconds    REAL NOT NULL,
    stats      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
    left_key   TEXT NOT NULL,
    right_key  TEXT NOT NULL,
    verdict    TEXT NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    score      REAL,
    veto       TEXT NOT NULL DEFAULT '',
    signals    TEXT NOT NULL DEFAULT '[]',
    run_id     INTEGER REFERENCES runs(id),
    decided_at TEXT NOT NULL,
    PRIMARY KEY (left_key, right_key)
);

CREATE INDEX IF NOT EXISTS idx_decisions_verdict ON decisions(verdict);

CREATE TABLE IF NOT EXISTS record_cache (
    fingerprint TEXT PRIMARY KEY,
    n_records   INTEGER NOT NULL,
    n_bytes     INTEGER NOT NULL,
    saved_at    TEXT NOT NULL,
    payload     BLOB NOT NULL
);
"""


@dataclass(frozen=True)
class StoredDecision:
    """Un veredicto humano, tal como quedó guardado."""

    left: str
    right: str
    verdict: str
    note: str = ""
    score: float | None = None
    veto: str = ""
    signals: tuple[str, ...] = ()
    decided_at: str = ""

    @property
    def confirmed(self) -> bool:
        return self.verdict == "confirmado"


@dataclass(frozen=True)
class CachedRecords:
    """Una caché de registros ya normalizados, descrita sin abrirla."""

    fingerprint: str
    n_records: int
    n_bytes: int
    saved_at: str

    def describe(self) -> str:
        return (
            f"{self.n_records:,} registros · {self.n_bytes / 1024:,.0f} kB · "
            f"guardada {self.saved_at}"
        )


@dataclass(frozen=True)
class StoredRun:
    """Una ejecución registrada."""

    id: int
    ran_at: str
    n_records: int
    n_pairs: int
    n_groups: int
    seconds: float
    stats: dict[str, Any]


class ProjectStore:
    """Lee y escribe un archivo ``.cotejo``."""

    #: Cuánto se espera si otro proceso tiene el archivo bloqueado. Si en ese
    #: tiempo no se libera, es mejor fallar y seguir en memoria que dejar la
    #: ventana colgada sin explicación.
    LOCK_TIMEOUT = 3.0

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._connection = sqlite3.connect(str(self.path), timeout=self.LOCK_TIMEOUT)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._create()

    # -- ciclo de vida ------------------------------------------------------

    def _create(self) -> None:
        with self._connection:
            self._connection.executescript(_SCHEMA)
            version = self.meta("schema_version")
            if version is None:
                self.set_meta("schema_version", str(SCHEMA_VERSION))
                self.set_meta("created_at", _now())
            elif int(version) > SCHEMA_VERSION:
                raise ValueError(
                    f"El archivo {self.path.name} lo escribió una versión más nueva de Cotejo "
                    f"(esquema {version}, esta versión entiende hasta {SCHEMA_VERSION})."
                )
            elif int(version) < SCHEMA_VERSION:
                # Las tablas nuevas ya se crearon arriba; lo único que falta es
                # anotar que el archivo está al día. Nunca se pierde nada de lo
                # que había: un proyecto viejo se sigue abriendo.
                self.set_meta("schema_version", str(SCHEMA_VERSION))

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "ProjectStore":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- metadatos ----------------------------------------------------------

    def meta(self, key: str, default: str | None = None) -> str | None:
        row = self._connection.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self._connection:
            self._connection.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    # -- fuentes y perfil ---------------------------------------------------

    def add_source(self, path: Path | str, rows: int) -> None:
        with self._connection:
            self._connection.execute(
                "INSERT INTO sources(path, rows, loaded_at) VALUES(?, ?, ?)",
                (str(path), rows, _now()),
            )

    def last_source(self) -> str | None:
        row = self._connection.execute(
            "SELECT path FROM sources ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return row["path"] if row else None

    def save_profile(self, profile: Profile) -> int:
        """Guarda el perfil como una versión más.

        No se sobrescribe: el historial permite volver atrás cuando un ajuste
        empeoró las cosas, que es justo cuando uno quiere volver atrás.
        """
        with self._connection:
            cursor = self._connection.execute(
                "INSERT INTO profiles(name, yaml, saved_at) VALUES(?, ?, ?)",
                (profile.meta.name, profile.to_yaml(), _now()),
            )
        return int(cursor.lastrowid or 0)

    def last_profile(self) -> Profile | None:
        row = self._connection.execute(
            "SELECT yaml FROM profiles ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return Profile.from_yaml(row["yaml"], validate=False) if row else None

    def profile_history(self) -> list[tuple[int, str, str]]:
        rows = self._connection.execute(
            "SELECT id, name, saved_at FROM profiles ORDER BY id DESC"
        ).fetchall()
        return [(r["id"], r["name"], r["saved_at"]) for r in rows]

    # -- ejecuciones --------------------------------------------------------

    def add_run(
        self,
        profile_id: int | None,
        n_records: int,
        n_pairs: int,
        n_groups: int,
        seconds: float,
        stats: dict[str, Any] | None = None,
    ) -> int:
        with self._connection:
            cursor = self._connection.execute(
                "INSERT INTO runs(profile_id, ran_at, n_records, n_pairs, n_groups, seconds, stats)"
                " VALUES(?, ?, ?, ?, ?, ?, ?)",
                (
                    profile_id,
                    _now(),
                    n_records,
                    n_pairs,
                    n_groups,
                    seconds,
                    json.dumps(stats or {}, ensure_ascii=False),
                ),
            )
        return int(cursor.lastrowid or 0)

    def runs(self) -> list[StoredRun]:
        rows = self._connection.execute("SELECT * FROM runs ORDER BY id DESC").fetchall()
        return [
            StoredRun(
                id=r["id"],
                ran_at=r["ran_at"],
                n_records=r["n_records"],
                n_pairs=r["n_pairs"],
                n_groups=r["n_groups"],
                seconds=r["seconds"],
                stats=json.loads(r["stats"]),
            )
            for r in rows
        ]

    # -- decisiones ---------------------------------------------------------

    def record_decision(
        self,
        left: str,
        right: str,
        verdict: str,
        note: str = "",
        pair: Pair | None = None,
        run_id: int | None = None,
    ) -> None:
        """Guarda un veredicto, junto con lo que el sistema había dicho.

        Se conserva el puntaje, el veto que aplicó y las señales que se
        activaron, porque son lo que permite después preguntar *en qué se
        equivoca*: qué regla contradice sistemáticamente a quien revisa.
        """
        left, right = _ordered(left, right)
        score = pair.score if pair is not None else None
        veto = ""
        signals: list[str] = []
        if pair is not None:
            aplicado = pair.explanation.veto_applied
            veto = aplicado.rule if aplicado else ""
            signals = [s.name for s in pair.explanation.signals if s.active]

        with self._connection:
            self._connection.execute(
                "INSERT INTO decisions(left_key, right_key, verdict, note, score, veto, signals,"
                " run_id, decided_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(left_key, right_key) DO UPDATE SET"
                " verdict = excluded.verdict, note = excluded.note, score = excluded.score,"
                " veto = excluded.veto, signals = excluded.signals, run_id = excluded.run_id,"
                " decided_at = excluded.decided_at",
                (
                    left,
                    right,
                    verdict,
                    note,
                    score,
                    veto,
                    json.dumps(signals, ensure_ascii=False),
                    run_id,
                    _now(),
                ),
            )

    def forget_decision(self, left: str, right: str) -> None:
        left, right = _ordered(left, right)
        with self._connection:
            self._connection.execute(
                "DELETE FROM decisions WHERE left_key = ? AND right_key = ?", (left, right)
            )

    def decisions(self, verdict: str | None = None) -> list[StoredDecision]:
        sql = "SELECT * FROM decisions"
        params: tuple[Any, ...] = ()
        if verdict:
            sql += " WHERE verdict = ?"
            params = (verdict,)
        sql += " ORDER BY decided_at"
        rows = self._connection.execute(sql, params).fetchall()
        return [
            StoredDecision(
                left=r["left_key"],
                right=r["right_key"],
                verdict=r["verdict"],
                note=r["note"],
                score=r["score"],
                veto=r["veto"],
                signals=tuple(json.loads(r["signals"])),
                decided_at=r["decided_at"],
            )
            for r in rows
        ]

    def verdict_of(self, left: str, right: str) -> str:
        left, right = _ordered(left, right)
        row = self._connection.execute(
            "SELECT verdict FROM decisions WHERE left_key = ? AND right_key = ?", (left, right)
        ).fetchone()
        return row["verdict"] if row else "pendiente"

    def counts(self) -> dict[str, int]:
        rows = self._connection.execute(
            "SELECT verdict, COUNT(*) AS n FROM decisions GROUP BY verdict"
        ).fetchall()
        out = {"confirmado": 0, "rechazado": 0}
        for row in rows:
            out[row["verdict"]] = row["n"]
        return out

    def precision(self) -> float | None:
        """De todo lo revisado en la historia del proyecto, cuánto se confirmó."""
        counts = self.counts()
        total = counts.get("confirmado", 0) + counts.get("rechazado", 0)
        return counts.get("confirmado", 0) / total if total else None

    # -- caché de registros normalizados ------------------------------------

    #: Cuántas cachés se conservan. Más de una permite alternar entre dos
    #: archivos —o entre dos versiones del perfil— sin rehacer el trabajo cada
    #: vez; muchas más solo engordarían el archivo.
    MAX_CACHES = 2

    def save_records(self, fingerprint: str, payload: bytes, n_records: int) -> None:
        """Guarda un juego de registros ya normalizados bajo su huella."""
        with self._connection:
            # Se borra y se vuelve a insertar en lugar de actualizar: así la
            # caché recién guardada es siempre la última por orden de
            # inserción, que es lo que mira la poda. La marca de tiempo tiene
            # resolución de segundos y no sirve para desempatar.
            self._connection.execute(
                "DELETE FROM record_cache WHERE fingerprint = ?", (fingerprint,)
            )
            self._connection.execute(
                "INSERT INTO record_cache(fingerprint, n_records, n_bytes, saved_at, payload)"
                " VALUES(?, ?, ?, ?, ?)",
                (fingerprint, n_records, len(payload), _now(), payload),
            )
            self._connection.execute(
                "DELETE FROM record_cache WHERE rowid NOT IN ("
                " SELECT rowid FROM record_cache ORDER BY rowid DESC LIMIT ?)",
                (self.MAX_CACHES,),
            )

    def load_records(self, fingerprint: str) -> bytes | None:
        row = self._connection.execute(
            "SELECT payload FROM record_cache WHERE fingerprint = ?", (fingerprint,)
        ).fetchone()
        return bytes(row["payload"]) if row else None

    def caches(self) -> list[CachedRecords]:
        rows = self._connection.execute(
            "SELECT fingerprint, n_records, n_bytes, saved_at FROM record_cache"
            " ORDER BY rowid DESC"
        ).fetchall()
        return [
            CachedRecords(
                fingerprint=r["fingerprint"],
                n_records=r["n_records"],
                n_bytes=r["n_bytes"],
                saved_at=r["saved_at"],
            )
            for r in rows
        ]

    def forget_caches(self) -> int:
        """Borra todas las cachés. Nunca se pierde nada: se vuelven a calcular."""
        with self._connection:
            cursor = self._connection.execute("DELETE FROM record_cache")
        return cursor.rowcount or 0

    def summary(self) -> list[str]:
        counts = self.counts()
        precision = self.precision()
        runs = self.runs()
        return [
            f"archivo           {self.path.name}",
            f"creado            {self.meta('created_at', '—')}",
            f"perfiles guardados {len(self.profile_history())}",
            f"ejecuciones       {len(runs)}",
            f"decisiones        {sum(counts.values()):,}"
            f"  ({counts.get('confirmado', 0):,} confirmadas,"
            f" {counts.get('rechazado', 0):,} rechazadas)",
            f"aciertos          {'—' if precision is None else f'{precision:.0%}'}",
        ] + [f"caché             {c.describe()}" for c in self.caches()]


def _ordered(left: str, right: str) -> tuple[str, str]:
    """Una pareja se guarda siempre en el mismo orden.

    Sin esto, decidir sobre (a, b) y luego sobre (b, a) crearía dos registros
    contradictorios de la misma decisión.
    """
    return (left, right) if left <= right else (right, left)


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
