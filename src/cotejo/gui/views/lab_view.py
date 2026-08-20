"""Laboratorio de reglas.

La pantalla que responde a la pregunta incómoda: *¿por qué el sistema dice eso?*

Dos modos. Con un valor suelto se ve la normalización paso a paso y los rasgos
que salen de ella. Con dos registros se ve la cuenta completa del par: cada
señal con su puntaje y cada veto con su veredicto.

Sirve para entender el sistema, para depurar un perfil y para demostrar que
detrás del número hay un razonamiento y no una corazonada.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.engine import Engine
from ...core.explain import pair_summary, render_features, render_pair, render_trace
from ...core.model import FieldRole
from ..state import ProjectState
from ..widgets import hint, summary_to_html

__all__ = ["LabView"]


class LabView(QTabWidget):
    """Un valor o un par, explicados hasta el final."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state
        self.value_tab = ValueLab(state)
        self.pair_tab = PairLab(state)
        self.addTab(self.value_tab, "Un valor")
        self.addTab(self.pair_tab, "Dos registros")
        state.profile_changed.connect(self.reload)

    def reload(self) -> None:
        self.value_tab.reload()
        self.pair_tab.reload()


class ValueLab(QWidget):
    """Qué le hace la normalización a un valor concreto."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        layout.addWidget(
            hint(
                "Escribe cualquier valor y mira qué regla lo cambia y en qué. El asterisco marca "
                "las que hicieron algo; las demás también se aplicaron, y se muestran para que "
                "quede claro que nada ocurre a tus espaldas."
            )
        )

        row = QHBoxLayout()
        row.addWidget(QLabel("Columna:"))
        self.column_box = QComboBox()
        self.column_box.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.column_box)
        self.value = QLineEdit()
        self.value.setPlaceholderText("valor a examinar")
        self.value.textChanged.connect(self.refresh)
        row.addWidget(self.value, 1)
        layout.addLayout(row)

        self.output = QTextEdit()
        self.output.setObjectName("Mono")
        self.output.setReadOnly(True)
        layout.addWidget(self.output, 1)

    def reload(self) -> None:
        profile = self.state.profile
        if profile is None:
            return
        current = self.column_box.currentText()
        self.column_box.blockSignals(True)
        self.column_box.clear()
        for field in profile.fields:
            if field.role in (FieldRole.KEY, FieldRole.DISPLAY):
                continue
            self.column_box.addItem(field.column)
        index = self.column_box.findText(current)
        if index >= 0:
            self.column_box.setCurrentIndex(index)
        self.column_box.blockSignals(False)
        self.refresh()

    def refresh(self) -> None:
        builder = self.state.builder
        column = self.column_box.currentText()
        if builder is None or not column:
            self.output.clear()
            return
        try:
            trace = builder.trace(column, self.value.text())
            features = builder.features_of(column, trace.result)
        except Exception as exc:  # noqa: BLE001 - reglas del usuario
            self.output.setPlainText(f"No se pudo normalizar:\n{exc}")
            return
        partes = [f"columna: {column}", "", "normalización", render_trace(trace)]
        if features:
            partes += ["", "rasgos extraídos", render_features(features)]
        self.output.setPlainText("\n".join(partes))


class PairLab(QWidget):
    """Por qué dos registros son, o no son, el mismo."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        layout.addWidget(
            hint(
                "Escribe las claves de dos registros del archivo. Verás en qué coinciden, en qué "
                "se diferencian y por qué el sistema concluyó lo que concluyó. Marca el detalle "
                "técnico si estás afinando el perfil y necesitas ver comparadores y umbrales."
            )
        )

        row = QHBoxLayout()
        row.addWidget(QLabel("Clave A:"))
        self.left = QLineEdit()
        row.addWidget(self.left, 1)
        row.addWidget(QLabel("Clave B:"))
        self.right = QLineEdit()
        row.addWidget(self.right, 1)
        self.button = QPushButton("Comparar")
        self.button.setObjectName("Primary")
        self.button.clicked.connect(self.compare)
        row.addWidget(self.button)
        layout.addLayout(row)

        opciones = QHBoxLayout()
        self.technical = QCheckBox("Ver detalle técnico")
        self.technical.toggled.connect(self._rerender)
        opciones.addWidget(self.technical)
        opciones.addStretch(1)
        layout.addLayout(opciones)

        self.hint_label = QLabel("")
        self.hint_label.setObjectName("Hint")
        layout.addWidget(self.hint_label)

        self.output = QTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(self.output, 1)

        self._last: tuple = ()

    def _rerender(self) -> None:
        """Redibuja lo último comparado, sin recalcularlo."""
        if self._last:
            self._show(*self._last)

    def reload(self) -> None:
        records = self.state.preview_records()
        if records and not self.left.text() and not self.right.text():
            self.left.setText(records[0].key)
            if len(records) > 1:
                self.right.setText(records[1].key)
        if records:
            self.hint_label.setText(
                f"Claves disponibles en la vista previa: {', '.join(r.key for r in records[:12])}"
                + (" …" if len(records) > 12 else "")
            )

    def compare(self) -> None:
        profile = self.state.profile
        if profile is None or self.state.table is None:
            return
        records = self.state.preview_records(limit=len(self.state.table.rows))
        by_key = {r.key: r for r in records}

        faltantes = [k for k in (self.left.text().strip(), self.right.text().strip()) if k not in by_key]
        if faltantes:
            self.output.setPlainText(
                "No encontré estas claves en el archivo: " + ", ".join(faltantes)
            )
            return

        try:
            pair = Engine(profile).compare(
                by_key[self.left.text().strip()], by_key[self.right.text().strip()], records
            )
        except Exception as exc:  # noqa: BLE001 - perfil incompleto o regla propia
            self.output.setPlainText(f"No se pudo comparar:\n{exc}")
            return

        self._last = (pair, by_key, profile)
        self._show(pair, by_key, profile)

    def _show(self, pair, by_key, profile) -> None:
        if self.technical.isChecked():
            columns = [
                f.column
                for f in profile.fields
                if f.role not in (FieldRole.KEY, FieldRole.DISPLAY)
            ]
            self.output.setObjectName("Mono")
            self.output.setPlainText(render_pair(pair, by_key, columns))
        else:
            self.output.setObjectName("")
            self.output.setHtml(summary_to_html(pair_summary(pair, by_key, profile)))
        self.output.style().unpolish(self.output)
        self.output.style().polish(self.output)
