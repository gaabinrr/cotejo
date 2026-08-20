"""Piezas reutilizables de la interfaz."""

from __future__ import annotations

from .cards import Card, StatCard, StatRow, hint, section_title
from .histogram import ScoreHistogram
from .rule_editor import ParamsEditor, describe_rule
from .summary_panel import summary_to_html

__all__ = [
    "Card",
    "StatCard",
    "StatRow",
    "section_title",
    "hint",
    "ScoreHistogram",
    "ParamsEditor",
    "describe_rule",
    "summary_to_html",
]
