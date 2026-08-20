"""Paso 4 · Ejecución.

Comparar tarda, así que ocurre en otro hilo y la ventana sigue respondiendo.
Mientras corre se ve en qué fase va; al terminar, las cifras que importan —y en
particular **cuántos pares descartó cada veto**, que es lo que permite calibrar
el perfil en lugar de adivinar.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...core.engine import RunResult
from ..state import ProjectState
from ..theme import PALETTE
from ..widgets import StatRow, hint, section_title
from ..workers import RunWorker

__all__ = ["RunView"]


class RunView(QWidget):
    """Lanzar la comparación y ver cómo fue."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state
        self._worker: RunWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("Ejecución")
        title.setObjectName("Title")
        layout.addWidget(title)
        layout.addWidget(
            hint(
                "Se comparan solo los pares que el bloqueo propone, se descartan los que algún "
                "veto rechaza y se puntúan los que sobreviven. Puedes detenerlo cuando quieras."
            )
        )

        controls = QHBoxLayout()
        self.start_button = QPushButton("Detectar duplicados")
        self.start_button.setObjectName("Primary")
        self.start_button.clicked.connect(self.start)
        controls.addWidget(self.start_button)

        self.cancel_button = QPushButton("Detener")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel)
        controls.addWidget(self.cancel_button)
        controls.addStretch(1)
        layout.addLayout(controls)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)

        self.phase = QLabel("Sin ejecutar")
        self.phase.setStyleSheet(f"color: {PALETTE.ink_secondary};")
        layout.addWidget(self.phase)

        self.stats = StatRow()
        self.stats.add("records", "Registros")
        self.stats.add("candidates", "Pares candidatos")
        self.stats.add("reported", "Pares reportados")
        self.stats.add("groups", "Grupos", accent=PALETTE.accent)
        layout.addWidget(self.stats)

        layout.addWidget(section_title("Descartados por veto"))
        layout.addWidget(
            hint(
                "Si un veto descarta casi todo, probablemente esté mal configurado para estos "
                "datos. Este recuento es la herramienta para darse cuenta."
            )
        )
        self.vetoes = QTableWidget(0, 2)
        self.vetoes.setHorizontalHeaderLabels(["Veto", "Pares descartados"])
        self.vetoes.verticalHeader().setVisible(False)
        self.vetoes.setEditTriggers(QTableWidget.NoEditTriggers)
        self.vetoes.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.vetoes.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        layout.addWidget(self.vetoes, 1)

        state.profile_changed.connect(self._reset_progress)
        state.mode_changed.connect(self._mode_changed)
        self._mode_changed()

    # -- modo ---------------------------------------------------------------

    def _mode_changed(self) -> None:
        """La misma pantalla, con las palabras del trabajo que se pidió."""
        mode = self.state.mode
        if mode == "deduplicate":
            self.start_button.setText("Detectar duplicados")
            self.stats.relabel("records", "Registros")
            self.stats.relabel("groups", "Grupos")
        else:
            self.start_button.setText("Cruzar archivos" if mode == "link" else "Buscar")
            self.stats.relabel("records", "Consultas")
            self.stats.relabel("groups", "Encontradas")
        self._reset_progress()

    # -- ejecución ----------------------------------------------------------

    def start(self) -> None:
        profile = self.state.profile
        table = self.state.table
        if profile is None or table is None:
            return

        try:
            profile.validate_rules()
        except Exception as exc:  # noqa: BLE001 - el perfil lo edita la persona
            QMessageBox.warning(self, "El perfil todavía no es válido", str(exc))
            return

        catalog = self.state.catalog
        if self.state.needs_catalog and catalog is None:
            QMessageBox.warning(
                self,
                "Falta el segundo archivo",
                "Para cruzar o buscar hacen falta dos archivos. Vuelve al paso de datos "
                "y abre el catálogo contra el que quieres comparar.",
            )
            return

        builder = self.state.builder
        for etiqueta, tabla in (("El archivo", table), ("El segundo archivo", catalog)):
            if tabla is None:
                continue
            missing = builder.missing_columns(tabla.columns) if builder else []
            if missing:
                QMessageBox.warning(
                    self,
                    "Faltan columnas",
                    f"{etiqueta} no trae estas columnas que el perfil espera:\n"
                    + ", ".join(missing),
                )
                return

        profile = profile.model_copy(update={"mode": self.state.mode})

        # La caché se consulta aquí, en el hilo de la ventana: el archivo del
        # proyecto es de este hilo y de ningún otro. Leerla tarda un momento en
        # un catálogo grande, así que primero se dice lo que se está haciendo.
        self.state.cache_hits.clear()
        self.start_button.setEnabled(False)
        self.progress.setRange(0, 0)
        self.phase.setText("Buscando el trabajo ya hecho…")
        QApplication.processEvents()

        preparados = self.state.prepared_records()
        preparados_catalogo = (
            self.state.prepared_records(catalog=True)
            if self.state.needs_catalog and catalog
            else None
        )
        self._worker = RunWorker(
            profile,
            table.rows,
            catalog.rows if self.state.needs_catalog and catalog else None,
            prepared=preparados,
            prepared_other=preparados_catalogo,
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._on_thread_done)

        self.cancel_button.setEnabled(True)
        self.phase.setText("Preparando…")
        self._worker.start()

    def cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.phase.setText("Deteniendo…")

    # -- avisos del hilo ----------------------------------------------------

    def _on_progress(self, phase: str, done: int, total: int) -> None:
        if total > 0:
            self.progress.setRange(0, total)
            self.progress.setValue(done)
            self.phase.setText(f"{phase}…  {done:,} de {total:,}")
        else:
            self.phase.setText(f"{phase}…")

    def _on_finished(self, result: RunResult) -> None:
        self.state.set_result(result)
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        stats = result.stats
        partes = [
            f"Listo en {stats.total_time:.1f} s",
            f"{stats.blocking.reduction:.1%} de las comparaciones posibles evitadas",
        ]
        if any(self.state.cache_hits.values()):
            partes.append("registros normalizados reaprovechados del proyecto")
        self.phase.setText("  ·  ".join(partes))
        self.stats.set("records", f"{stats.n_records:,}")
        self.stats.set("candidates", f"{stats.blocking.candidate_pairs:,}")
        self.stats.set(
            "reported",
            f"{stats.n_reported:,}",
            f"{stats.by_band.get('duplicado_seguro', 0):,} seguros",
        )
        if result.is_cross:
            self.stats.set(
                "groups",
                f"{stats.n_found:,}",
                f"{stats.n_not_found:,} sin coincidencias",
            )
        else:
            self.stats.set("groups", f"{stats.cluster.groups:,}")

        self.vetoes.setRowCount(len(stats.vetoed))
        for row, (rule, count) in enumerate(stats.vetoed.most_common()):
            self.vetoes.setItem(row, 0, QTableWidgetItem(rule))
            item = QTableWidgetItem(f"{count:,}")
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.vetoes.setItem(row, 1, item)

    def _on_failed(self, message: str) -> None:
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.phase.setText("La ejecución falló")
        QMessageBox.critical(self, "Error durante la comparación", message)

    def _on_thread_done(self) -> None:
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        if self._worker is not None and self._worker.cancelled:
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            self.phase.setText("Detenido")
        self._worker = None

    def _reset_progress(self) -> None:
        if self._worker is None:
            self.progress.setValue(0)
            self.phase.setText("El perfil cambió: vuelve a ejecutar")
