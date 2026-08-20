"""Formularios construidos a partir del catálogo de reglas.

Aquí está la razón por la que la interfaz no conoce ninguna regla concreta: le
pregunta al catálogo qué existe, qué parámetros admite cada cosa y de qué tipo
son, y arma el formulario con esa respuesta.

La consecuencia práctica es que quien añade una regla propia en un archivo
suelto la ve aparecer en la ventana, con su documentación y sus campos, sin
tocar una línea de código de interfaz.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QWidget,
)

from ...core.registry import ParamInfo, RuleInfo
from ..theme import PALETTE

__all__ = ["ParamsEditor", "describe_rule"]


def describe_rule(info: RuleInfo) -> str:
    """El texto que se muestra bajo el nombre de una regla."""
    return info.summary or "(sin descripción)"


class ParamsEditor(QWidget):
    """Un formulario con los parámetros de una regla, del tipo que sean."""

    def __init__(self, info: RuleInfo, values: dict[str, Any] | None = None) -> None:
        super().__init__()
        self.info = info
        self._widgets: dict[str, QWidget] = {}

        layout = QFormLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        current = dict(values or {})
        if not info.params:
            empty = QLabel("Esta regla no tiene parámetros.")
            empty.setStyleSheet(f"color: {PALETTE.ink_muted}; font-size: 12px;")
            layout.addRow(empty)
            return

        for param in info.params:
            widget = self._build(param, current.get(param.name, param.default))
            self._widgets[param.name] = widget
            layout.addRow(param.name, widget)

    # -- construcción -------------------------------------------------------

    def _build(self, param: ParamInfo, value: Any) -> QWidget:
        kind = _kind_of(param, value)

        if kind == "bool":
            box = QCheckBox()
            box.setChecked(bool(value))
            return box

        if kind == "int":
            spin = QSpinBox()
            spin.setRange(-1_000_000, 1_000_000)
            spin.setValue(int(value) if value is not None else 0)
            return spin

        if kind == "float":
            spin = QDoubleSpinBox()
            spin.setRange(-1_000_000.0, 1_000_000.0)
            spin.setSingleStep(0.05)
            spin.setDecimals(2)
            spin.setValue(float(value) if value is not None else 0.0)
            return spin

        if kind == "list":
            edit = QLineEdit(", ".join(str(v) for v in (value or [])))
            edit.setPlaceholderText("valores separados por comas")
            return edit

        if kind == "dict":
            text = "\n".join(f"{k} = {v}" for k, v in (value or {}).items())
            edit = QPlainTextEdit(text)
            edit.setPlaceholderText("una equivalencia por línea:  origen = destino")
            edit.setFixedHeight(80)
            return edit

        edit = QLineEdit("" if value is None else str(value))
        return edit

    # -- lectura ------------------------------------------------------------

    def values(self) -> dict[str, Any]:
        """Los parámetros tal como quedaron, listos para guardar en el perfil.

        Solo se devuelven los que difieren del valor por omisión: así el perfil
        guardado dice lo que alguien decidió, no lo que el sistema ya sabía.
        """
        out: dict[str, Any] = {}
        for param in self.info.params:
            widget = self._widgets.get(param.name)
            if widget is None:
                continue
            value = _read(widget, param, self)
            if value is None:
                continue
            if value == param.default:
                continue
            out[param.name] = value
        return out


def _kind_of(param: ParamInfo, value: Any) -> str:
    """Deduce qué control usar, mirando primero el valor y luego la anotación."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dict"

    annotation = (param.annotation or "").lower()
    if "bool" in annotation:
        return "bool"
    if "int" in annotation:
        return "int"
    if "float" in annotation:
        return "float"
    if "dict" in annotation:
        return "dict"
    if "list" in annotation:
        return "list"
    return "str"


def _read(widget: QWidget, param: ParamInfo, editor: ParamsEditor) -> Any:
    if isinstance(widget, QCheckBox):
        return widget.isChecked()
    if isinstance(widget, QSpinBox):
        return widget.value()
    if isinstance(widget, QDoubleSpinBox):
        return round(widget.value(), 4)
    if isinstance(widget, QPlainTextEdit):
        out: dict[str, str] = {}
        for line in widget.toPlainText().splitlines():
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            if not key.strip():
                continue
            # Se quita solo el espacio de cortesía que separa el "=" del valor.
            # El resto se conserva tal cual, porque en una expansión como
            # "P/ = PARA " el espacio final es parte de la regla.
            out[key.strip()] = value[1:] if value.startswith(" ") else value
        return out or None
    if isinstance(widget, QLineEdit):
        text = widget.text().strip()
        if _kind_of(param, param.default) == "list":
            items = [t.strip() for t in text.split(",") if t.strip()]
            return items or None
        return text or None
    return None
