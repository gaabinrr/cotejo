"""Tokens visuales de la interfaz.

Los colores no se eligen por gusto: vienen de una paleta validada para
daltonismo y contraste. Están aquí en un solo lugar para que la ventana, las
tablas y el histograma hablen el mismo idioma, y para que cambiarlos sea una
edición y no una cacería.

Dos reglas que conviene no romper al tocar este archivo:

* El color nunca carga significado solo. Cada franja de puntaje y cada estado
  llevan además su etiqueta escrita.
* Las franjas de puntaje son una escala **ordinal** —dudoso, revisar, seguro—
  así que usan un solo tono de claro a oscuro, no tres colores distintos. Tres
  colores dirían "categorías"; un tono creciente dice "más confianza".
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["Palette", "PALETTE", "BAND_COLORS", "BAND_LABELS", "STYLESHEET", "FONT_STACK"]

FONT_STACK = '"Segoe UI", system-ui, -apple-system, sans-serif'


@dataclass(frozen=True)
class Palette:
    """Los colores de la aplicación, por el papel que juegan."""

    # superficies
    surface: str = "#fcfcfb"
    page: str = "#f9f9f7"
    raised: str = "#ffffff"

    # tinta
    ink: str = "#0b0b0b"
    ink_secondary: str = "#52514e"
    ink_muted: str = "#898781"

    # trazos
    grid: str = "#e1e0d9"
    baseline: str = "#c3c2b7"
    border: str = "#e1e0d9"

    # acento (primer tono categórico)
    accent: str = "#2a78d6"
    accent_soft: str = "#cde2fb"

    # estado — siempre acompañados de su etiqueta
    good: str = "#0ca30c"
    warning: str = "#fab219"
    serious: str = "#ec835a"
    critical: str = "#d03b3b"


PALETTE = Palette()

#: Rampa ordinal de una sola hue: a más oscuro, más confianza.
BAND_COLORS: dict[str, str] = {
    "dudoso": "#86b6ef",
    "revisar": "#3987e5",
    "duplicado_seguro": "#1c5cab",
}

#: El color nunca va solo: cada franja tiene su nombre escrito.
BAND_LABELS: dict[str, str] = {
    "dudoso": "Dudoso",
    "revisar": "Revisar",
    "duplicado_seguro": "Duplicado seguro",
}


STYLESHEET = f"""
QWidget {{
    background: {PALETTE.page};
    color: {PALETTE.ink};
    font-family: {FONT_STACK};
    font-size: 13px;
}}
QLabel#Title {{ font-size: 22px; font-weight: 600; }}
QLabel#Subtitle {{ color: {PALETTE.ink_secondary}; font-size: 13px; }}
QLabel#SectionTitle {{ font-size: 15px; font-weight: 600; margin-top: 4px; }}
QLabel#Hint {{ color: {PALETTE.ink_muted}; font-size: 12px; }}
QLabel#Mono, QPlainTextEdit#Mono, QTextEdit#Mono {{
    font-family: "Cascadia Mono", "Consolas", "DejaVu Sans Mono", monospace;
    font-size: 12px;
}}

QFrame#Card {{
    background: {PALETTE.raised};
    border: 1px solid {PALETTE.border};
    border-radius: 10px;
}}
QFrame#Separator {{ background: {PALETTE.border}; max-height: 1px; border: none; }}

QPushButton {{
    background: {PALETTE.raised};
    border: 1px solid {PALETTE.border};
    border-radius: 6px;
    padding: 7px 14px;
}}
QPushButton:hover {{ border-color: {PALETTE.accent}; }}
QPushButton:disabled {{ color: {PALETTE.ink_muted}; border-color: {PALETTE.border}; }}
QPushButton#Primary {{
    background: {PALETTE.accent};
    border-color: {PALETTE.accent};
    color: #ffffff;
    font-weight: 600;
}}
QPushButton#Primary:hover {{ background: #256abf; }}
QPushButton#Primary:disabled {{ background: {PALETTE.accent_soft}; border-color: {PALETTE.accent_soft}; color: #ffffff; }}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background: {PALETTE.raised};
    border: 1px solid {PALETTE.border};
    border-radius: 6px;
    padding: 5px 8px;
    selection-background-color: {PALETTE.accent_soft};
    selection-color: {PALETTE.ink};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {PALETTE.accent}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}

QHeaderView::section {{
    background: {PALETTE.page};
    color: {PALETTE.ink_secondary};
    border: none;
    border-bottom: 1px solid {PALETTE.border};
    padding: 6px 8px;
    font-weight: 600;
}}
QTableWidget, QTableView, QTreeWidget {{
    background: {PALETTE.raised};
    border: 1px solid {PALETTE.border};
    border-radius: 8px;
    gridline-color: {PALETTE.grid};
    alternate-background-color: {PALETTE.page};
}}
QTableWidget::item:selected, QTreeWidget::item:selected {{
    background: {PALETTE.accent_soft};
    color: {PALETTE.ink};
}}

QTabWidget::pane {{ border: 1px solid {PALETTE.border}; border-radius: 8px; background: {PALETTE.raised}; }}
QTabBar::tab {{
    background: transparent;
    padding: 8px 16px;
    color: {PALETTE.ink_secondary};
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {PALETTE.ink}; border-bottom-color: {PALETTE.accent}; font-weight: 600; }}

QListWidget#Steps {{
    background: {PALETTE.surface};
    border: none;
    border-right: 1px solid {PALETTE.border};
    padding: 10px 6px;
    font-size: 13px;
}}
QListWidget#Steps::item {{ padding: 10px 12px; border-radius: 6px; color: {PALETTE.ink_secondary}; }}
QListWidget#Steps::item:selected {{ background: {PALETTE.accent_soft}; color: {PALETTE.ink}; font-weight: 600; }}
QListWidget#Steps::item:disabled {{ color: {PALETTE.ink_muted}; }}

QProgressBar {{
    background: {PALETTE.page};
    border: 1px solid {PALETTE.border};
    border-radius: 6px;
    height: 10px;
    text-align: center;
}}
QProgressBar::chunk {{ background: {PALETTE.accent}; border-radius: 5px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {PALETTE.baseline}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QCheckBox {{ spacing: 8px; }}
QSplitter::handle {{ background: {PALETTE.border}; }}
"""
