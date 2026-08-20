"""La ventana principal.

Una barra de pasos a la izquierda y la pantalla correspondiente a la derecha.
El orden de los pasos es el orden real del trabajo —datos, mapeo, ajustes,
ejecutar, revisar, exportar— y los que aún no tienen sentido aparecen
desactivados, para que la ventana enseñe el camino en lugar de exigir que uno
lo conozca.

El laboratorio queda aparte, al final: no es un paso, es una herramienta a la
que se vuelve una y otra vez.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QStackedWidget,
    QStatusBar,
    QWidget,
)

from .. import __version__
from .state import ProjectState
from .theme import STYLESHEET
from .views import (
    DataView,
    ExportView,
    LabView,
    LearnView,
    MappingView,
    ReviewView,
    RunView,
    SettingsView,
)

__all__ = ["MainWindow", "main"]

#: (etiqueta, requiere datos cargados, requiere un resultado)
STEPS: tuple[tuple[str, bool, bool], ...] = (
    ("1 · Datos", False, False),
    ("2 · Mapeo de campos", True, False),
    ("3 · Ajustes", True, False),
    ("4 · Ejecución", True, False),
    ("5 · Revisión", True, True),
    ("6 · Mejora", True, False),
    ("7 · Exportar", True, False),
    ("Laboratorio de reglas", True, False),
)


class MainWindow(QMainWindow):
    """Ventana principal de Cotejo."""

    def __init__(self, state: ProjectState | None = None) -> None:
        super().__init__()
        self.state = state or ProjectState()
        self.setWindowTitle(f"Cotejo {__version__}")
        self.resize(1280, 800)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.steps = QListWidget()
        self.steps.setObjectName("Steps")
        self.steps.setFixedWidth(210)
        self.steps.currentRowChanged.connect(self._step_changed)
        layout.addWidget(self.steps)

        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)

        self.data_view = DataView(self.state)
        self.mapping_view = MappingView(self.state)
        self.settings_view = SettingsView(self.state)
        self.run_view = RunView(self.state)
        self.review_view = ReviewView(self.state)
        self.learn_view = LearnView(self.state)
        self.export_view = ExportView(self.state)
        self.lab_view = LabView(self.state)

        for view in (
            self.data_view,
            self.mapping_view,
            self.settings_view,
            self.run_view,
            self.review_view,
            self.learn_view,
            self.export_view,
            self.lab_view,
        ):
            self.pages.addWidget(view)

        for label, _, _ in STEPS:
            self.steps.addItem(QListWidgetItem(label))

        self.setCentralWidget(central)
        self.setStatusBar(QStatusBar())
        self._set_status("Abre un archivo para empezar.")

        self.state.table_loaded.connect(self._on_table_loaded)
        self.state.mode_changed.connect(self._refresh_steps)
        self.state.result_ready.connect(self._on_result)
        self.state.profile_changed.connect(self._refresh_steps)
        self.state.decisions_changed.connect(self._refresh_status)

        self._add_shortcuts()
        self._refresh_steps()
        self.steps.setCurrentRow(0)

    # -- navegación ---------------------------------------------------------

    def _add_shortcuts(self) -> None:
        for index in range(len(STEPS)):
            action = QAction(self)
            action.setShortcut(QKeySequence(f"Ctrl+{index + 1}"))
            action.triggered.connect(lambda _checked=False, i=index: self.go_to(i))
            self.addAction(action)

    def step_enabled(self, index: int) -> bool:
        item = self.steps.item(index)
        return bool(item is not None and (item.flags() & Qt.ItemIsEnabled))

    def go_to(self, index: int) -> None:
        if self.step_enabled(index):
            self.steps.setCurrentRow(index)

    def _step_changed(self, index: int) -> None:
        if index < 0:
            return
        self.pages.setCurrentIndex(index)
        page = self.pages.currentWidget()
        reload = getattr(page, "reload", None)
        if callable(reload):
            reload()

    def _refresh_steps(self) -> None:
        for index, (_, needs_data, needs_result) in enumerate(STEPS):
            item = self.steps.item(index)
            if item is None:
                continue
            enabled = True
            if needs_data and not self.state.has_data:
                enabled = False
            if needs_result and not self.state.has_result:
                enabled = False
            flags = item.flags()
            if enabled:
                item.setFlags(flags | Qt.ItemIsEnabled)
            else:
                item.setFlags(flags & ~Qt.ItemIsEnabled)

    # -- estado -------------------------------------------------------------

    def _on_table_loaded(self) -> None:
        table = self.state.table
        if table is not None:
            proyecto = self.state.project_path
            partes = [table.describe()]
            if self.state.needs_catalog:
                segundo = self.state.catalog
                partes.append(
                    f"contra {segundo.describe()}" if segundo is not None
                    else "falta el segundo archivo"
                )
            partes.append(
                f"proyecto: {proyecto.name}" if proyecto else "sin proyecto (los cambios no se guardan)"
            )
            self._set_status("  ·  ".join(partes))
        self._refresh_steps()
        self.go_to(1)

    def _on_result(self) -> None:
        # Deliberadamente no se cambia de pantalla: quien acaba de ejecutar
        # está mirando el resumen, y ahí está el recuento de vetos que dice si
        # el perfil se comportó como esperaba. Revisión queda habilitado.
        self._refresh_steps()
        self._refresh_status()

    def _refresh_status(self) -> None:
        result = self.state.result
        if result is None:
            return
        counts = self.state.historic_counts()
        precision = self.state.historic_precision()
        partes = [
            f"{len(result.found()):,} consultas resueltas"
            if result.is_cross
            else f"{len(result.groups):,} grupos",
            f"{counts.get('confirmado', 0):,} confirmados",
            f"{counts.get('rechazado', 0):,} rechazados",
        ]
        if precision is not None:
            partes.append(f"{precision:.0%} de aciertos")
        proyecto = self.state.project_path
        if proyecto is not None:
            partes.append(f"guardado en {proyecto.name}")
        self._set_status("  ·  ".join(partes))

    def _set_status(self, text: str) -> None:
        self.statusBar().showMessage(text)

    # -- utilidades ---------------------------------------------------------

    def closeEvent(self, event) -> None:  # noqa: N802 - lo nombra Qt
        """Cierra el archivo del proyecto antes de salir."""
        self.state.close_project()
        super().closeEvent(event)

    def load_file(self, path: Path | str) -> None:
        """Carga un archivo directamente, sin pasar por el diálogo."""
        self.data_view.load(Path(path))


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada de la aplicación de escritorio."""
    args = list(sys.argv if argv is None else argv)
    app = QApplication.instance() or QApplication(args)
    app.setApplicationName("Cotejo")
    app.setStyleSheet(STYLESHEET)

    window = MainWindow()
    window.show()

    archivos = [a for a in args[1:] if not a.startswith("-")]
    if archivos and Path(archivos[0]).exists():
        window.load_file(archivos[0])

    return app.exec()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
