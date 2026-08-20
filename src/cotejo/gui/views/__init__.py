"""Las pantallas de la aplicación, una por paso del trabajo."""

from __future__ import annotations

from .data_view import DataView
from .export_view import ExportView
from .lab_view import LabView
from .learn_view import LearnView
from .mapping_view import MappingView
from .review_view import ReviewView
from .run_view import RunView
from .settings_view import SettingsView

__all__ = [
    "DataView",
    "MappingView",
    "SettingsView",
    "LabView",
    "LearnView",
    "RunView",
    "ReviewView",
    "ExportView",
]
