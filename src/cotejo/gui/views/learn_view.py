"""Paso 6 · Mejora.

Lo que el sistema aprende de quien lo usa. Nada aquí se aplica solo: son
observaciones sobre lo que ya se revisó, y la decisión sigue siendo humana.

Tres cosas, de la más general a la más concreta:

* **Cuánto acierta**, según lo que se ha confirmado y rechazado en todo el
  proyecto, no solo en esta sesión.
* **Dónde convendría poner el corte**, calculado sobre los puntajes de lo
  revisado en vez de a ojo.
* **Qué regla se equivoca**: un veto que descarta duplicados reales, una señal
  que suma puntos donde no hay evidencia.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.tuning import MIN_DECISIONS
from ..state import ProjectState
from ..theme import PALETTE
from ..widgets import Card, StatRow, hint, section_title

__all__ = ["LearnView"]


class LearnView(QWidget):
    """Métricas acumuladas, umbral sugerido y diagnóstico de reglas."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("Mejora")
        title.setObjectName("Title")
        layout.addWidget(title)
        layout.addWidget(
            hint(
                "Todo lo de esta pantalla sale de lo que tú has confirmado o rechazado. Cuantos "
                "más pares revises, más útil se vuelve — y nada se aplica sin que lo decidas."
            )
        )

        self.stats = StatRow()
        self.stats.add("reviewed", "Pares revisados")
        self.stats.add("confirmed", "Confirmados", accent=PALETTE.good)
        self.stats.add("rejected", "Rechazados", accent=PALETTE.critical)
        self.stats.add("precision", "Aciertos", "en todo el proyecto")
        layout.addWidget(self.stats)

        umbral = Card()
        umbral.body.addWidget(section_title("Dónde poner el corte"))
        self.threshold_text = QLabel("")
        self.threshold_text.setWordWrap(True)
        umbral.body.addWidget(self.threshold_text)

        fila = QHBoxLayout()
        self.apply_button = QPushButton("Aplicar el corte sugerido")
        self.apply_button.clicked.connect(self._on_apply_clicked)
        self.apply_button.setEnabled(False)
        fila.addWidget(self.apply_button)
        fila.addStretch(1)
        umbral.body.addLayout(fila)
        layout.addWidget(umbral)

        layout.addWidget(section_title("Reglas que conviene revisar"))
        self.diagnosis = QTextEdit()
        self.diagnosis.setReadOnly(True)
        layout.addWidget(self.diagnosis, 1)

        state.decisions_changed.connect(self.reload)
        state.result_ready.connect(self.reload)
        state.project_changed.connect(self.reload)

    # -- carga --------------------------------------------------------------

    def reload(self) -> None:
        counts = self.state.historic_counts()
        revisados = counts.get("confirmado", 0) + counts.get("rechazado", 0)
        precision = self.state.historic_precision()

        self.stats.set("reviewed", f"{revisados:,}")
        self.stats.set("confirmed", f"{counts.get('confirmado', 0):,}")
        self.stats.set("rejected", f"{counts.get('rechazado', 0):,}")
        self.stats.set(
            "precision",
            "—" if precision is None else f"{precision:.0%}",
            "en todo el proyecto",
        )

        self._reload_threshold()
        self._reload_diagnosis()

    def _reload_threshold(self) -> None:
        suggestion = self.state.threshold_suggestion()
        if suggestion is None:
            self.threshold_text.setText("Carga un archivo para empezar.")
            self.apply_button.setEnabled(False)
            return

        if not suggestion.enough_evidence:
            faltan = MIN_DECISIONS - suggestion.decisions_used
            self.threshold_text.setText(
                f"Llevas {suggestion.decisions_used} pares revisados con puntaje. "
                f"Con {faltan} más se puede calcular qué corte conviene, en lugar de moverlo a ojo."
            )
            self.apply_button.setEnabled(False)
            return

        self.threshold_text.setText("\n".join(suggestion.lines()))
        distinto = (
            suggestion.suggested is not None and suggestion.suggested != suggestion.current
        )
        self.apply_button.setEnabled(distinto)
        if distinto:
            self.apply_button.setText(f"Poner el corte en {suggestion.suggested:.0f}")

    def _reload_diagnosis(self) -> None:
        hallazgos = self.state.rule_diagnosis()
        if not hallazgos:
            self.diagnosis.setPlainText(
                "Ninguna regla contradice de forma sistemática lo que has decidido.\n\n"
                "Esta sección se llena cuando una regla se equivoca varias veces: un veto que "
                "descarta pares que luego confirmas, o una señal que suma puntos en pares que "
                "acabas rechazando. Revisar los descartados —en la pantalla anterior— es lo que "
                "más rápido saca a la luz un veto mal calibrado."
            )
            return
        lineas = []
        for hallazgo in hallazgos:
            lineas.append(f"[{hallazgo.kind}]  {hallazgo.message}")
            lineas.append("")
        self.diagnosis.setPlainText("\n".join(lineas).rstrip())

    # -- acciones -----------------------------------------------------------

    def apply_threshold(self) -> float | None:
        """Aplica el corte sugerido al perfil y devuelve el valor que quedó.

        No abre ningún diálogo a propósito. Una función que hace algo y además
        espera un clic no se puede probar ni automatizar; avisar es tarea de
        quien la llama.
        """
        suggestion = self.state.threshold_suggestion()
        profile = self.state.profile
        if suggestion is None or suggestion.suggested is None or profile is None:
            return None

        nuevo = suggestion.suggested
        thresholds = profile.thresholds
        thresholds.minimum_report = nuevo
        # El perfil exige mínimo <= revisar <= seguro; subir el mínimo por
        # encima de los otros dos dejaría el perfil inválido.
        thresholds.review = max(thresholds.review, nuevo)
        thresholds.safe_duplicate = max(thresholds.safe_duplicate, thresholds.review)

        self.state.touch_profile()
        self.reload()
        return nuevo

    def _on_apply_clicked(self) -> None:
        nuevo = self.apply_threshold()
        if nuevo is None:
            return
        QMessageBox.information(
            self,
            "Corte actualizado",
            f"El mínimo para reportar quedó en {nuevo:.0f}.\n\n"
            "Vuelve a ejecutar para ver el efecto sobre los grupos.",
        )
