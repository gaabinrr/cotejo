"""Paso 1 · Datos.

Cargar un archivo y ver qué trae. Al abrirlo, el sistema ya propone un perfil
completo: la primera impresión no debería ser un formulario en blanco.

Aquí se decide también **qué se le está preguntando** a los datos: limpiar un
archivo, cruzarlo con otro, o preguntarle a un catálogo si algo ya existe. Es
la misma maquinaria en los tres casos; lo que cambia es la pregunta, y por eso
se elige al principio y no escondida en los ajustes.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...errors import CotejoError
from ...io import read_table
from ...io.profiling import profile_table, suggest_profile
from ..state import ProjectState
from ..theme import PALETTE
from ..widgets import StatRow, hint, section_title

__all__ = ["DataView"]

PREVIEW_ROWS = 30

#: Los tres modos, con el nombre que se lee y la explicación de una línea.
MODES: list[tuple[str, str, str, str]] = [
    (
        "deduplicate",
        "Buscar duplicados dentro de un archivo",
        "Limpiar un catálogo: cada fila se compara con las demás del mismo archivo.",
        "",
    ),
    (
        "link",
        "Cruzar dos archivos",
        "Emparejar: a qué corresponde cada fila del primer archivo dentro del segundo. "
        "Ninguno de los dos se limpia por dentro.",
        "Segundo archivo",
    ),
    (
        "search",
        "Buscar unas filas dentro de un catálogo",
        "Consultar: unas pocas filas contra un catálogo grande, para saber si ya existen. "
        "Que no aparezcan también es una respuesta.",
        "Catálogo donde buscar",
    ),
]


class DataView(QWidget):
    """Elegir el archivo y echarle un primer vistazo."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("Datos")
        title.setObjectName("Title")
        layout.addWidget(title)
        layout.addWidget(
            hint(
                "Abre un archivo CSV o de Excel. Al cargarlo, Cotejo mira las columnas y propone "
                "un perfil completo: podrás revisarlo y ajustarlo en los pasos siguientes."
            )
        )

        modes = QHBoxLayout()
        modes.addWidget(QLabel("Qué quieres hacer:"))
        self.mode_box = QComboBox()
        for value, label, _, _ in MODES:
            self.mode_box.addItem(label, value)
        self.mode_box.currentIndexChanged.connect(self._mode_changed)
        modes.addWidget(self.mode_box)
        modes.addStretch(1)
        layout.addLayout(modes)

        self.mode_hint = hint(MODES[0][2])
        layout.addWidget(self.mode_hint)

        actions = QHBoxLayout()
        self.open_button = QPushButton("Abrir archivo…")
        self.open_button.setObjectName("Primary")
        self.open_button.clicked.connect(self.choose_file)
        actions.addWidget(self.open_button)

        self.path_label = QLabel("Ningún archivo cargado")
        self.path_label.setStyleSheet(f"color: {PALETTE.ink_secondary};")
        actions.addWidget(self.path_label, 1)
        layout.addLayout(actions)

        self.catalog_row = QWidget()
        catalog_actions = QHBoxLayout(self.catalog_row)
        catalog_actions.setContentsMargins(0, 0, 0, 0)
        self.catalog_button = QPushButton("Abrir segundo archivo…")
        self.catalog_button.clicked.connect(self.choose_catalog)
        catalog_actions.addWidget(self.catalog_button)
        self.catalog_label = QLabel("Ningún segundo archivo cargado")
        self.catalog_label.setStyleSheet(f"color: {PALETTE.ink_secondary};")
        catalog_actions.addWidget(self.catalog_label, 1)
        self.catalog_row.setVisible(False)
        layout.addWidget(self.catalog_row)

        self.stats = StatRow()
        self.stats.add("rows", "Filas")
        self.stats.add("columns", "Columnas")
        self.stats.add("encoding", "Codificación")
        self.stats.add("delimiter", "Separador")
        layout.addWidget(self.stats)

        layout.addWidget(section_title("Vista previa"))
        self.table = QTableWidget(0, 0)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        layout.addWidget(self.table, 1)

        # La etiqueta sigue al estado, no al botón: el segundo archivo puede
        # llegar por otra vía y la pantalla tiene que reflejarlo igual.
        state.table_loaded.connect(self._refresh_catalog_label)

    # -- modo ---------------------------------------------------------------

    def _mode_changed(self) -> None:
        value = self.mode_box.currentData()
        _, _, explicacion, boton = next(m for m in MODES if m[0] == value)
        self.mode_hint.setText(explicacion)
        self.catalog_row.setVisible(bool(boton))
        if boton:
            self.catalog_button.setText(f"{boton}…")
        self.state.set_mode(value)
        self._refresh_catalog_label()

    def choose_catalog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir el archivo contra el que se busca",
            "",
            "Datos tabulares (*.csv *.tsv *.txt *.xlsx *.xlsm);;Todos los archivos (*)",
        )
        if not path:
            return
        try:
            table = read_table(Path(path))
        except (CotejoError, OSError, ValueError) as exc:
            QMessageBox.critical(self, "No se pudo abrir el archivo", str(exc))
            return
        self.state.set_catalog(table, Path(path))
        self._refresh_catalog_label()

    def _refresh_catalog_label(self) -> None:
        table = self.state.catalog
        if table is None:
            self.catalog_label.setText("Ningún segundo archivo cargado")
            return
        nombre = self.state.catalog_source.name if self.state.catalog_source else "archivo"
        self.catalog_label.setText(f"{nombre}  ·  {len(table):,} filas")

    # -- carga --------------------------------------------------------------

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir catálogo",
            "",
            "Datos tabulares (*.csv *.tsv *.txt *.xlsx *.xlsm);;Todos los archivos (*)",
        )
        if path:
            self.load(Path(path))

    def load(self, path: Path) -> None:
        """Lee el archivo, lo perfila y propone un perfil de partida."""
        try:
            table = read_table(path)
            profiles = profile_table(table)
            profile, _ = suggest_profile(table, name=path.stem or "mi_perfil")
        except (CotejoError, OSError, ValueError) as exc:
            QMessageBox.critical(self, "No se pudo abrir el archivo", str(exc))
            return

        self.state.set_table(table, profiles, profile, path)
        self.path_label.setText(str(path))
        self.stats.set("rows", f"{len(table):,}")
        self.stats.set("columns", f"{len(table.columns):,}")
        self.stats.set("encoding", table.encoding or "—")
        self.stats.set("delimiter", repr(table.delimiter) if table.delimiter else "—")
        self._fill_preview()

    def _fill_preview(self) -> None:
        table = self.state.table
        if table is None:
            return
        rows = table.rows[:PREVIEW_ROWS]
        self.table.clear()
        self.table.setColumnCount(len(table.columns))
        self.table.setRowCount(len(rows))
        self.table.setHorizontalHeaderLabels(table.columns)
        for r, row in enumerate(rows):
            for c, column in enumerate(table.columns):
                value = row.get(column)
                item = QTableWidgetItem("" if value is None else str(value))
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()
