"""Trabajo pesado fuera del hilo de la ventana.

Comparar un catálogo tarda; si eso ocurriera en el hilo de la interfaz, la
ventana se congelaría y el sistema operativo la marcaría como "no responde".
Aquí vive la única frontera entre el motor y Qt: el motor informa su avance
llamando a una función normal, y este envoltorio la convierte en señales.

El motor no sabe que existe Qt, y eso es a propósito.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from PySide6.QtCore import QThread, Signal

from ..core.engine import Engine, RunResult
from ..core.profile import Profile

__all__ = ["RunWorker"]

#: Nombres legibles de las fases que informa el motor.
PHASE_LABELS = {
    "preparar": "Normalizando registros",
    "bloquear": "Buscando pares candidatos",
    "comparar": "Comparando",
    "agrupar": "Agrupando",
    "resolver": "Resolviendo consultas",
}


class RunWorker(QThread):
    """Ejecuta el motor en su propio hilo."""

    progress = Signal(str, int, int)   # fase legible, hechos, total
    finished_ok = Signal(object)       # RunResult
    failed = Signal(str)

    def __init__(
        self,
        profile: Profile,
        rows: Sequence[Mapping[str, Any]],
        other: Sequence[Mapping[str, Any]] | None = None,
        prepared: Sequence[Any] | None = None,
        prepared_other: Sequence[Any] | None = None,
    ) -> None:
        super().__init__()
        self._profile = profile
        self._rows = rows
        self._other = other
        # Los registros ya normalizados vienen del hilo de la ventana, que es
        # el único que puede hablar con el archivo del proyecto. Aquí llegan
        # como una lista corriente: este hilo no toca SQLite.
        self._prepared = prepared
        self._prepared_other = prepared_other
        self._cancelled = False

    def cancel(self) -> None:
        """Pide detener. El motor se corta en el siguiente aviso de avance."""
        self._cancelled = True

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def run(self) -> None:  # noqa: D102 - lo documenta QThread
        try:
            engine = Engine(self._profile, progress=self._report)
            result: RunResult = engine.run(
                self._rows,
                self._other,
                prepared=self._prepared,
                prepared_other=self._prepared_other,
            )
        except _Cancelled:
            return
        except Exception as exc:  # noqa: BLE001 - se muestra en la ventana
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.finished_ok.emit(result)

    def _report(self, phase: str, done: int, total: int) -> None:
        if self._cancelled:
            raise _Cancelled
        self.progress.emit(PHASE_LABELS.get(phase, phase), done, total)


class _Cancelled(Exception):
    """Señal interna para abandonar la ejecución sin tratarla como error."""
