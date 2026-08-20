"""Estado compartido de la ventana.

Un solo objeto guarda en qué punto está el trabajo: qué archivo se cargó, qué
perfil se está editando, qué resultado se obtuvo y qué ha decidido la persona
que revisa. Las pantallas no se hablan entre ellas; todas hablan con este
objeto y escuchan sus señales.

Es la única concesión de la interfaz a tener estado global, y a cambio evita
que seis pantallas tengan que conocerse entre sí.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from ..core.engine import RunResult
from ..core.model import Record
from ..core.prepare import RecordBuilder
from ..core.profile import Profile
from ..core.tuning import LabelledPair, RuleDiagnosis, ThresholdSuggestion
from ..core.tuning import diagnose_rules, suggest_threshold
from ..core.engine import CATALOG_SOURCE, QUERY_SOURCE
from ..io import RecordCache, Table
from ..io.cache import data_digest, fingerprint_of
from ..io.profiling import ColumnProfile
from ..io.project import ProjectStore

__all__ = ["Decision", "ProjectState"]


@dataclass
class Decision:
    """El veredicto de una persona sobre un par o un miembro de un grupo."""

    verdict: str  # "confirmado" | "rechazado"
    note: str = ""


class ProjectState(QObject):
    """Lo que la sesión de trabajo sabe hasta ahora."""

    table_loaded = Signal()
    mode_changed = Signal()
    profile_changed = Signal()
    result_ready = Signal()
    decisions_changed = Signal()
    project_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.source: Path | None = None
        self.table: Table | None = None
        self.mode: str = "deduplicate"
        """Qué se le está preguntando a los datos.

        ``deduplicate`` limpia un archivo; ``link`` lo cruza con otro; ``search``
        pregunta si unas cuantas filas ya existen en un catálogo. Vive aquí y no
        en el perfil porque es de la sesión: el mismo perfil sirve para los tres."""
        self.catalog: Table | None = None
        self.catalog_source: Path | None = None
        self._digests: dict[str, str] = {}
        """Resumen de cada archivo, tomado **al leerlo**.

        Si alguien edita el archivo con la ventana abierta, lo que hay en
        memoria es lo de antes; guardar eso bajo la huella del archivo de ahora
        haría que mañana se sirviera como bueno. Por eso el resumen se toma
        una vez, al cargar, y no se vuelve a mirar el disco."""
        self.column_profiles: list[ColumnProfile] = []
        self.profile: Profile | None = None
        self.result: RunResult | None = None
        self.decisions: dict[tuple[str, str], Decision] = {}
        self.store: ProjectStore | None = None
        self.cache = RecordCache(None)
        self.cache_hits: dict[str, bool] = {}
        """Si el último trabajo de preparar registros se ahorró o se rehízo.

        Solo para poder decirlo en pantalla: una caché que no se nota es una
        caché en la que no se puede confiar."""
        self.run_id: int | None = None
        self._builder: RecordBuilder | None = None
        self._preview_cache: list[Record] = []

    # -- datos --------------------------------------------------------------

    def set_table(
        self, table: Table, profiles: list[ColumnProfile], profile: Profile, source: Path
    ) -> None:
        self.source = source
        self.table = table
        self._digests["principal"] = self._digest_of(table, source)
        self.column_profiles = profiles
        self.profile = profile
        self.result = None
        self.decisions.clear()
        self.run_id = None
        self._invalidate()
        self.open_project(source.with_suffix(".cotejo"))
        if self.store is not None:
            self.store.add_source(source, len(table))
            guardado = self.store.last_profile()
            if guardado is not None:
                # Un proyecto que ya existía trae el perfil con el que se
                # trabajó: recuperarlo es lo que hace que volver mañana sea
                # continuar y no empezar de nuevo.
                self.profile = guardado
            self._load_decisions()
        self.table_loaded.emit()
        self.profile_changed.emit()

    def set_catalog(self, table: Table | None, source: Path | None) -> None:
        """El segundo archivo: contra el que se cruza o dentro del que se busca."""
        self.catalog = table
        self.catalog_source = source
        self._digests.pop("catalogo", None)
        if table is not None:
            self._digests["catalogo"] = self._digest_of(table, source)
        self.result = None
        self.table_loaded.emit()

    def set_mode(self, mode: str) -> None:
        if mode == self.mode:
            return
        self.mode = mode
        self.result = None
        if mode == "deduplicate":
            self.set_catalog(None, None)
        self.mode_changed.emit()

    @property
    def needs_catalog(self) -> bool:
        return self.mode != "deduplicate"

    @property
    def has_data(self) -> bool:
        """Hay con qué trabajar: mapear campos, ajustar reglas, probar valores.

        No exige el segundo archivo aunque el modo lo pida: el perfil se puede
        preparar entero con el primero, y obligar a tenerlo todo antes de poder
        mirar nada sería una puerta cerrada sin motivo."""
        return self.table is not None and self.profile is not None

    @property
    def ready_to_run(self) -> bool:
        """Además, está lo que el modo elegido necesita para ejecutarse."""
        if not self.has_data:
            return False
        return self.catalog is not None if self.needs_catalog else True

    @property
    def has_result(self) -> bool:
        return self.result is not None

    # -- perfil -------------------------------------------------------------

    def update_profile(self, profile: Profile) -> None:
        """Sustituye el perfil y avisa. Invalida lo que dependía del anterior."""
        self.profile = profile
        self.result = None
        self._invalidate()
        self.profile_changed.emit()

    def touch_profile(self) -> None:
        """El perfil se editó en el sitio; hay que rehacer lo que dependía de él."""
        self.result = None
        self._invalidate()
        self.profile_changed.emit()

    def _invalidate(self) -> None:
        self._builder = None
        self._preview_cache = []

    @property
    def builder(self) -> RecordBuilder | None:
        """Constructor de registros del perfil vigente, creado bajo demanda."""
        if self.profile is None:
            return None
        if self._builder is None:
            self._builder = RecordBuilder(self.profile)
        return self._builder

    def preview_records(self, limit: int = 400) -> list[Record]:
        """Registros ya normalizados de las primeras filas, para las vistas previas.

        Se cachean porque el laboratorio y la pantalla de ajustes los piden a
        cada tecla, y rehacerlos cada vez se nota.
        """
        if not self._preview_cache and self.table is not None and self.builder is not None:
            self._preview_cache = list(self.builder.build_many(self.table.rows[:limit]))
        return self._preview_cache

    # -- registros ya normalizados ------------------------------------------

    def prepared_records(self, *, catalog: bool = False) -> list[Record] | None:
        """Los registros de un archivo, si el proyecto ya los tenía preparados.

        Devuelve ``None`` cuando no hay nada aprovechable —otro archivo, otra
        normalización, o sencillamente la primera vez—, y entonces el motor
        los prepara como siempre.
        """
        lado = "catalogo" if catalog else "principal"
        self.cache_hits[lado] = False
        huella = self._fingerprint(catalog=catalog)
        tabla = self.catalog if catalog else self.table
        if huella is None or tabla is None or self.builder is None:
            return None
        origen = ""
        if self.needs_catalog:
            origen = CATALOG_SOURCE if catalog else QUERY_SOURCE
        registros = self.cache.load(huella, tabla.rows, self.builder, source=origen)
        self.cache_hits[lado] = registros is not None
        return registros

    def remember_records(self, result: RunResult) -> None:
        """Deja guardado lo que costó preparar, para la próxima vez.

        Lo que vino de la caché no se vuelve a guardar: sería escribir lo mismo
        encima de lo mismo, y comprimir un catálogo grande no es gratis.
        """
        if not self.cache.available:
            return
        if result.records and not self.cache_hits.get("principal"):
            huella = self._fingerprint(catalog=False)
            if huella is not None:
                self.cache.save(huella, result.records)
        if result.catalog and not self.cache_hits.get("catalogo"):
            huella = self._fingerprint(catalog=True)
            if huella is not None:
                self.cache.save(huella, result.catalog)

    def _fingerprint(self, *, catalog: bool) -> str | None:
        """La huella del archivo cargado con la normalización vigente.

        El perfil cambia durante la sesión; los datos que se leyeron, no. Por
        eso se combina el perfil de ahora con el resumen de entonces.
        """
        lado = "catalogo" if catalog else "principal"
        resumen = self._digests.get(lado)
        tabla = self.catalog if catalog else self.table
        if self.profile is None or tabla is None or resumen is None:
            return None
        return fingerprint_of(self.profile, digest=resumen)

    @staticmethod
    def _digest_of(table: Table, source: Path | None) -> str:
        """Resume el archivo si sigue ahí, y si no, lo que se leyó de él."""
        try:
            if source is not None and Path(source).exists():
                return data_digest(path=source)
        except OSError:
            pass
        return data_digest(rows=table.rows)

    # -- resultado ----------------------------------------------------------

    def set_result(self, result: RunResult) -> None:
        self.result = result
        self.remember_records(result)
        if self.store is not None:
            profile_id = self.store.save_profile(result.profile)
            self.run_id = self.store.add_run(
                profile_id,
                result.stats.n_records,
                result.stats.n_reported,
                result.stats.cluster.groups,
                result.stats.total_time,
                {"vetoed": dict(result.stats.vetoed), "bands": dict(result.stats.by_band)},
            )
            # Las decisiones no se borran: son de las parejas, no de la
            # ejecución. Volver a ejecutar con otro perfil no invalida el
            # criterio de quien ya revisó.
            self._load_decisions()
        self.result_ready.emit()
        self.decisions_changed.emit()

    # -- revisión -----------------------------------------------------------

    def decide(self, canonical: str, other: str, verdict: str, note: str = "") -> None:
        key = (canonical, other)
        if verdict == "pendiente":
            self.decisions.pop(key, None)
            if self.store is not None:
                self.store.forget_decision(canonical, other)
        else:
            self.decisions[key] = Decision(verdict=verdict, note=note)
            if self.store is not None:
                self.store.record_decision(
                    canonical,
                    other,
                    verdict,
                    note=note,
                    pair=self._pair_for(canonical, other),
                    run_id=self.run_id,
                )
        self.decisions_changed.emit()

    def verdict_of(self, canonical: str, other: str) -> str:
        decision = self.decisions.get((canonical, other))
        if decision:
            return decision.verdict
        # La pareja pudo decidirse en el otro orden, o en otra sesión.
        inverso = self.decisions.get((other, canonical))
        return inverso.verdict if inverso else "pendiente"

    def decision_counts(self) -> dict[str, int]:
        counts = {"confirmado": 0, "rechazado": 0}
        for decision in self.decisions.values():
            counts[decision.verdict] = counts.get(decision.verdict, 0) + 1
        return counts

    def precision_so_far(self) -> float | None:
        """De lo revisado, qué proporción resultó ser duplicado de verdad.

        Es la primera métrica honesta del sistema: deja de ser "creo que
        funciona bien" y pasa a ser un número que alguien verificó a mano.
        """
        counts = self.decision_counts()
        total = counts["confirmado"] + counts["rechazado"]
        return counts["confirmado"] / total if total else None

    # -- proyecto -----------------------------------------------------------

    def open_project(self, path: Path | str) -> bool:
        """Abre o crea el archivo del proyecto junto a los datos.

        Se hace sin preguntar: guardar el trabajo no debería ser una decisión
        que alguien tenga que acordarse de tomar. Si el archivo no se puede
        crear —una carpeta de solo lectura, por ejemplo— la sesión sigue
        funcionando en memoria y se avisa.
        """
        self.close_project()
        try:
            self.store = ProjectStore(path)
        except Exception:  # noqa: BLE001 - permisos, disco, archivo corrupto
            self.store = None
            self.cache = RecordCache(None)
            self.project_changed.emit()
            return False
        self.cache = RecordCache(self.store)
        self.project_changed.emit()
        return True

    def close_project(self) -> None:
        if self.store is not None:
            self.store.close()
            self.store = None
        self.cache = RecordCache(None)

    @property
    def project_path(self) -> Path | None:
        return self.store.path if self.store is not None else None

    def _load_decisions(self) -> None:
        """Trae a la sesión las decisiones que ya estaban guardadas."""
        if self.store is None:
            return
        self.decisions = {
            (d.left, d.right): Decision(verdict=d.verdict, note=d.note)
            for d in self.store.decisions()
        }

    def _pair_for(self, left: str, right: str):
        """Busca el par evaluado, esté entre los reportados o entre los descartados."""
        if self.result is None:
            return None
        objetivo = {left, right}
        for pair in list(self.result.pairs) + list(self.result.rejected):
            if {pair.left, pair.right} == objetivo:
                return pair
        return None

    # -- aprendizaje --------------------------------------------------------

    def labelled_pairs(self) -> list[LabelledPair]:
        """Lo revisado, en la forma que esperan las funciones de ajuste."""
        if self.store is None:
            return []
        return [
            LabelledPair(
                score=d.score,
                confirmed=d.confirmed,
                veto=d.veto,
                signals=d.signals,
            )
            for d in self.store.decisions()
        ]

    def threshold_suggestion(self) -> ThresholdSuggestion | None:
        if self.profile is None:
            return None
        return suggest_threshold(
            self.labelled_pairs(), current=self.profile.thresholds.minimum_report
        )

    def rule_diagnosis(self) -> list[RuleDiagnosis]:
        return diagnose_rules(self.labelled_pairs())

    def historic_counts(self) -> dict[str, int]:
        """Decisiones de todo el proyecto, no solo de esta sesión."""
        return self.store.counts() if self.store is not None else self.decision_counts()

    def historic_precision(self) -> float | None:
        return self.store.precision() if self.store is not None else self.precision_so_far()
