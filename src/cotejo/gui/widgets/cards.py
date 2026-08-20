"""Tarjetas de cifras y contenedores con borde."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..theme import PALETTE

__all__ = ["Card", "StatCard", "StatRow", "section_title", "hint"]


class Card(QFrame):
    """Un recuadro con borde fino. La unidad de composición de la ventana."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 14)
        self.body.setSpacing(8)


class StatCard(Card):
    """Una cifra con su etiqueta y, si hace falta, una aclaración.

    La cifra usa figuras proporcionales: a tamaño grande, forzar el ancho de
    todos los dígitos hace que un número como 121 se vea desarmado.
    """

    def __init__(
        self, label: str, value: str = "—", hint_text: str = "", accent: str | None = None
    ) -> None:
        super().__init__()
        self.body.setSpacing(2)

        self._label = QLabel(label)
        self._label.setStyleSheet(f"color: {PALETTE.ink_secondary}; font-size: 12px;")

        self._value = QLabel(value)
        color = accent or PALETTE.ink
        self._value.setStyleSheet(f"color: {color}; font-size: 26px; font-weight: 600;")

        self._hint = QLabel(hint_text)
        self._hint.setStyleSheet(f"color: {PALETTE.ink_muted}; font-size: 11px;")
        self._hint.setVisible(bool(hint_text))

        self.body.addWidget(self._label)
        self.body.addWidget(self._value)
        self.body.addWidget(self._hint)

    def set_label(self, label: str) -> None:
        """Cambia la etiqueta. La misma tarjeta cuenta cosas distintas según el
        modo: al limpiar un catálogo cuenta grupos; al cruzar dos, consultas."""
        self._label.setText(label)

    def set_value(self, value: str, hint_text: str = "") -> None:
        self._value.setText(value)
        self._hint.setText(hint_text)
        self._hint.setVisible(bool(hint_text))


class StatRow(QWidget):
    """Una fila de tarjetas de cifras."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(10)
        self.cards: dict[str, StatCard] = {}

    def add(self, key: str, label: str, hint_text: str = "", accent: str | None = None) -> StatCard:
        card = StatCard(label, hint_text=hint_text, accent=accent)
        self.cards[key] = card
        self._layout.addWidget(card)
        return card

    def set(self, key: str, value: str, hint_text: str = "") -> None:
        if key in self.cards:
            self.cards[key].set_value(value, hint_text)

    def relabel(self, key: str, label: str) -> None:
        if key in self.cards:
            self.cards[key].set_label(label)


def section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("SectionTitle")
    return label


def hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Hint")
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return label
