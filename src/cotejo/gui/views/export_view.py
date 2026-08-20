"""Paso 6 · Exportar.

Dos cosas salen de aquí y conviene no confundirlas. Los **resultados** son de
esta ejecución: los pares con su explicación, los grupos para revisar y las
decisiones tomadas. El **perfil** es lo que vale para la próxima: el
conocimiento del dominio hecho archivo, que se versiona y se comparte.
"""

from __future__ import annotations

import csv
from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...io import write_groups, write_matches, write_pairs, write_summary
from ..state import ProjectState
from ..widgets import Card, hint, section_title

__all__ = ["ExportView"]


class ExportView(QWidget):
    """Guardar resultados y perfil."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("Exportar")
        title.setObjectName("Title")
        layout.addWidget(title)

        results = Card()
        results.body.addWidget(section_title("Resultados de esta ejecución"))
        results.body.addWidget(
            hint(
                "Tres archivos: los pares con su explicación desglosada para auditar, los "
                "grupos listos para revisar —o las coincidencias por consulta, si cruzaste dos "
                "archivos—, y un resumen de cómo fue la ejecución."
            )
        )
        row = QHBoxLayout()
        self.results_button = QPushButton("Guardar resultados…")
        self.results_button.setObjectName("Primary")
        self.results_button.clicked.connect(self.export_results)
        row.addWidget(self.results_button)
        self.decisions_button = QPushButton("Guardar decisiones…")
        self.decisions_button.clicked.connect(self.export_decisions)
        row.addWidget(self.decisions_button)
        row.addStretch(1)
        results.body.addLayout(row)
        layout.addWidget(results)

        profile_card = Card()
        profile_card.body.addWidget(section_title("Perfil"))
        profile_card.body.addWidget(
            hint(
                "El perfil es lo que sobrevive a esta sesión. Guárdalo junto a tus datos y "
                "podrás repetir exactamente esta comparación, o pasársela a alguien más."
            )
        )
        profile_row = QHBoxLayout()
        self.profile_button = QPushButton("Guardar perfil…")
        self.profile_button.clicked.connect(self.export_profile)
        profile_row.addWidget(self.profile_button)
        profile_row.addStretch(1)
        profile_card.body.addLayout(profile_row)
        layout.addWidget(profile_card)

        layout.addWidget(section_title("Perfil actual"))
        self.preview = QTextEdit()
        self.preview.setObjectName("Mono")
        self.preview.setReadOnly(True)
        layout.addWidget(self.preview, 1)

        state.profile_changed.connect(self.reload)
        state.result_ready.connect(self.reload)

    # -- vista --------------------------------------------------------------

    def reload(self) -> None:
        profile = self.state.profile
        self.preview.setPlainText(profile.to_yaml() if profile else "")
        tiene_resultado = self.state.has_result
        self.results_button.setEnabled(tiene_resultado)
        self.decisions_button.setEnabled(tiene_resultado)
        self.profile_button.setEnabled(profile is not None)

    # -- acciones -----------------------------------------------------------

    def export_results(self) -> None:
        result = self.state.result
        if result is None:
            return
        base = self._default_name()
        path, _ = QFileDialog.getSaveFileName(
            self, "Guardar resultados", str(base), "Archivos CSV (*.csv)"
        )
        if not path:
            return
        prefix = Path(path).with_suffix("")
        try:
            pares = write_pairs(prefix.with_name(prefix.name + "_pares.csv"), result)
            # Al cruzar dos archivos no hay grupos que exportar: lo que se
            # responde es una consulta a la vez, y esa es la hoja que sirve.
            if result.is_cross:
                segundo = write_matches(
                    prefix.with_name(prefix.name + "_coincidencias.csv"), result
                )
            else:
                segundo = write_groups(prefix.with_name(prefix.name + "_grupos.csv"), result)
            resumen = write_summary(prefix.with_name(prefix.name + "_resumen.txt"), result)
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(
            self,
            "Resultados guardados",
            "\n".join(str(p) for p in (pares, segundo, resumen)),
        )

    def export_decisions(self) -> None:
        if not self.state.decisions:
            QMessageBox.information(
                self,
                "Todavía no hay decisiones",
                "Confirma o rechaza algún par en la pantalla de revisión.",
            )
            return
        base = self._default_name().with_name(self._default_name().name + "_decisiones.csv")
        path, _ = QFileDialog.getSaveFileName(
            self, "Guardar decisiones", str(base), "Archivos CSV (*.csv)"
        )
        if not path:
            return
        try:
            with Path(path).open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["original", "posible_duplicado", "veredicto", "nota"])
                for (canonical, other), decision in sorted(self.state.decisions.items()):
                    writer.writerow([canonical, other, decision.verdict, decision.note])
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(self, "Decisiones guardadas", path)

    def export_profile(self) -> None:
        profile = self.state.profile
        if profile is None:
            return
        base = self._default_name().with_name(f"{profile.meta.name}.yaml")
        path, _ = QFileDialog.getSaveFileName(
            self, "Guardar perfil", str(base), "Perfiles de Cotejo (*.yaml)"
        )
        if not path:
            return
        try:
            Path(path).write_text(profile.to_yaml(), encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(self, "Perfil guardado", path)

    def _default_name(self) -> Path:
        source = self.state.source
        return source.with_suffix("") if source else Path("cotejo")
