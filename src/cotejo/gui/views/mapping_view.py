"""Paso 2 · Mapeo de campos.

La pantalla que sostiene todo el diseño: aquí la persona declara qué papel
juega cada columna de *su* archivo. El motor no conoce nombres de columnas de
ningún dominio, solo roles, y esta tabla es donde se hace la traducción.

Cada fila llega con una propuesta y con la razón por la que se propuso, para
que corregirla sea una decisión informada.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...core.model import FieldRole, PartitionScope
from ...io.profiling import suggest_profile
from ..state import ProjectState
from ..theme import PALETTE
from ..widgets import hint

__all__ = ["MappingView"]

ROLE_LABELS: dict[FieldRole, str] = {
    FieldRole.KEY: "Clave — identifica la fila",
    FieldRole.CODE: "Código — SKU, número de parte, ISBN",
    FieldRole.TEXT: "Descripción — texto libre",
    FieldRole.ATTRIBUTE: "Atributo — color, talla, marca",
    FieldRole.MEASURE: "Medida — 355 ML, 40x20 MM",
    FieldRole.QUANTITY: "Cantidad — existencia, precio",
    FieldRole.DATE: "Fecha — para elegir el original",
    FieldRole.PARTITION: "Partición — tienda, centro, país",
    FieldRole.DISPLAY: "Solo mostrar — no se compara",
}

#: Nombres cortos para el resumen del pie.
ROLE_SHORT: dict[FieldRole, str] = {
    FieldRole.KEY: "clave",
    FieldRole.CODE: "código",
    FieldRole.TEXT: "descripción",
    FieldRole.ATTRIBUTE: "atributo",
    FieldRole.MEASURE: "medida",
    FieldRole.QUANTITY: "cantidad",
    FieldRole.DATE: "fecha",
    FieldRole.PARTITION: "partición",
    FieldRole.DISPLAY: "solo mostrar",
}

SCOPE_LABELS: dict[PartitionScope, str] = {
    PartitionScope.IGNORE: "No restringe",
    PartitionScope.WITHIN: "Solo dentro de la misma",
    PartitionScope.ACROSS: "Solo entre distintas",
}


class MappingView(QWidget):
    """Asignar un rol a cada columna."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state
        self._loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("Mapeo de campos")
        title.setObjectName("Title")
        layout.addWidget(title)
        layout.addWidget(
            hint(
                "Cotejo propuso un papel para cada columna y explica por qué. Corrige lo que haga "
                "falta: de esto depende cómo se normaliza, qué se compara y qué se descarta."
            )
        )

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Columna", "Papel", "Alcance", "Por qué se propuso", "Ejemplos"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        self.reset_button = QPushButton("Volver a la propuesta automática")
        self.reset_button.clicked.connect(self.resuggest)
        actions.addWidget(self.reset_button)
        actions.addStretch(1)
        self.summary = QLabel("")
        self.summary.setStyleSheet(f"color: {PALETTE.ink_secondary};")
        actions.addWidget(self.summary)
        layout.addLayout(actions)

        state.table_loaded.connect(self.reload)

    # -- carga --------------------------------------------------------------

    def reload(self) -> None:
        profile = self.state.profile
        if profile is None:
            return
        profiles = {p.name: p for p in self.state.column_profiles}

        self._loading = True
        # Vaciar de verdad antes de reconstruir: cambiar el número de filas no
        # destruye los combos que ya había, y quedarían widgets huérfanos
        # flotando bajo la tabla.
        self.table.clearContents()
        self.table.setRowCount(0)
        self.table.setRowCount(len(profile.fields))
        for row, field in enumerate(profile.fields):
            column_profile = profiles.get(field.column)

            name = QTableWidgetItem(field.column)
            name.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.table.setItem(row, 0, name)

            role_box = QComboBox()
            for role, label in ROLE_LABELS.items():
                role_box.addItem(label, role)
            role_box.setCurrentIndex(list(ROLE_LABELS).index(field.role))
            role_box.currentIndexChanged.connect(
                lambda _index, r=row: self._role_changed(r)
            )
            self.table.setCellWidget(row, 1, role_box)

            scope_box = QComboBox()
            for scope, label in SCOPE_LABELS.items():
                scope_box.addItem(label, scope)
            scope_box.setCurrentIndex(list(SCOPE_LABELS).index(field.scope))
            scope_box.setEnabled(field.role is FieldRole.PARTITION)
            scope_box.currentIndexChanged.connect(lambda _index, r=row: self._apply())
            self.table.setCellWidget(row, 2, scope_box)

            reason = QTableWidgetItem(field.description or (column_profile.reason if column_profile else ""))
            reason.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            reason.setForeground(Qt.GlobalColor.darkGray)
            self.table.setItem(row, 3, reason)

            samples = ", ".join((column_profile.samples if column_profile else [])[:3])
            sample_item = QTableWidgetItem(samples)
            sample_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.table.setItem(row, 4, sample_item)

        self.table.resizeRowsToContents()
        self._loading = False
        self._update_summary()

    def resuggest(self) -> None:
        if self.state.table is None:
            return
        name = self.state.profile.meta.name if self.state.profile else "mi_perfil"
        profile, profiles = suggest_profile(self.state.table, name=name)
        self.state.column_profiles = profiles
        self.state.update_profile(profile)
        self.reload()

    # -- edición ------------------------------------------------------------

    def _role_changed(self, row: int) -> None:
        widget = self.table.cellWidget(row, 2)
        role_box = self.table.cellWidget(row, 1)
        if widget is not None and role_box is not None:
            widget.setEnabled(FieldRole(role_box.currentData()) is FieldRole.PARTITION)
        self._apply()

    def _apply(self) -> None:
        """Vuelca los combos al perfil vigente."""
        if self._loading or self.state.profile is None:
            return
        for row, field in enumerate(self.state.profile.fields):
            role_box = self.table.cellWidget(row, 1)
            scope_box = self.table.cellWidget(row, 2)
            if role_box is None or scope_box is None:
                continue
            # currentData devuelve el valor tal cual lo guardó Qt, y como
            # FieldRole hereda de str puede volver como cadena. Se reconstruye
            # el enumerado para que el perfil no se llene de cadenas sueltas.
            new_role = FieldRole(role_box.currentData())
            if new_role is not field.role:
                # Al cambiar de papel, la normalización y los rasgos vuelven a
                # los del rol nuevo: mantener los del anterior sería peor que
                # empezar de cero.
                field.normalize = None
                field.extract = None
                field.role = new_role
            field.scope = PartitionScope(scope_box.currentData())
        self.state.touch_profile()
        self._update_summary()

    def _update_summary(self) -> None:
        profile = self.state.profile
        if profile is None:
            return
        counts: dict[FieldRole, int] = {}
        for field in profile.fields:
            counts[field.role] = counts.get(field.role, 0) + 1
        partes = [
            f"{n} {ROLE_SHORT[role]}" + ("" if n == 1 else "s")
            for role, n in sorted(counts.items(), key=lambda kv: ROLE_SHORT[kv[0]])
        ]
        keys = len(profile.fields_by_role(FieldRole.KEY))
        aviso = "" if keys == 1 else "  ·  se necesita exactamente una clave"
        self.summary.setText("  ·  ".join(partes) + aviso)
