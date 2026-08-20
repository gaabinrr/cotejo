"""Histograma de puntajes.

Responde a una pregunta concreta: si muevo el corte a 70, ¿qué estoy dejando
fuera? Sin verlo, elegir umbrales es adivinar.

Decisiones de forma, para que se lean como una sola cosa y no como adorno:

* Las tres franjas son una escala **ordinal** —a más puntaje, más confianza—,
  así que van en un solo tono de azul de claro a oscuro. Tres colores distintos
  dirían "tres categorías sin orden", que es justo lo contrario.
* El color nunca va solo: hay leyenda con el nombre de cada franja, y los
  cortes llevan su número escrito sobre la línea.
* Rejilla y ejes en tinta apagada; las barras son lo único con peso visual.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..theme import BAND_COLORS, BAND_LABELS, PALETTE

__all__ = ["ScoreHistogram"]

_BAR_RADIUS = 4.0
_BAR_GAP = 2.0
_LEGEND_HEIGHT = 22
_AXIS_HEIGHT = 18


class ScoreHistogram(QWidget):
    """Distribución de los puntajes, con los cortes del perfil marcados."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._scores: list[float] = []
        self._safe = 90.0
        self._review = 70.0
        self._minimum = 55.0
        self._bins = 25
        self.setMinimumHeight(180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    # -- datos --------------------------------------------------------------

    def set_scores(self, scores: list[float]) -> None:
        self._scores = list(scores)
        self.update()

    def set_thresholds(self, safe: float, review: float, minimum: float) -> None:
        self._safe, self._review, self._minimum = safe, review, minimum
        self.update()

    def band_of(self, score: float) -> str:
        if score >= self._safe:
            return "duplicado_seguro"
        if score >= self._review:
            return "revisar"
        return "dudoso"

    def counts_by_band(self) -> dict[str, int]:
        counts = {key: 0 for key in BAND_COLORS}
        for score in self._scores:
            counts[self.band_of(score)] += 1
        return counts

    # -- dibujo -------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802 - lo nombra Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(PALETTE.raised))

        plot = QRectF(
            12,
            10,
            max(1.0, self.width() - 24),
            max(1.0, self.height() - 10 - _AXIS_HEIGHT - _LEGEND_HEIGHT),
        )

        if not self._scores:
            self._draw_empty(painter, plot)
            self._draw_legend(painter)
            painter.end()
            return

        histogram = [0] * self._bins
        for score in self._scores:
            index = min(self._bins - 1, max(0, int(score / 100 * self._bins)))
            histogram[index] += 1
        tallest = max(histogram) or 1

        self._draw_grid(painter, plot, tallest)
        self._draw_bars(painter, plot, histogram, tallest)
        self._draw_axis(painter, plot)
        self._draw_thresholds(painter, plot)
        self._draw_legend(painter)
        painter.end()

    def _draw_empty(self, painter: QPainter, plot: QRectF) -> None:
        painter.setPen(QColor(PALETTE.ink_muted))
        painter.drawText(plot, Qt.AlignCenter, "Sin resultados todavía")

    def _draw_grid(self, painter: QPainter, plot: QRectF, tallest: int) -> None:
        painter.setPen(QPen(QColor(PALETTE.grid), 1))
        for fraction in (0.25, 0.5, 0.75, 1.0):
            y = plot.bottom() - plot.height() * fraction
            painter.drawLine(int(plot.left()), int(y), int(plot.right()), int(y))

        font = QFont(painter.font())
        font.setPointSizeF(7.5)
        painter.setFont(font)
        painter.setPen(QColor(PALETTE.ink_muted))
        painter.drawText(int(plot.left()), int(plot.top() + 9), f"{tallest:,}")

    def _draw_bars(self, painter: QPainter, plot: QRectF, histogram: list[int], tallest: int) -> None:
        width = plot.width() / self._bins
        painter.setPen(Qt.NoPen)
        for index, count in enumerate(histogram):
            if not count:
                continue
            # El color lo decide el centro del intervalo: así la barra
            # pertenece a la franja en la que realmente cae.
            center = (index + 0.5) / self._bins * 100
            painter.setBrush(QColor(BAND_COLORS[self.band_of(center)]))
            height = plot.height() * count / tallest
            bar = QRectF(
                plot.left() + index * width + _BAR_GAP / 2,
                plot.bottom() - height,
                max(1.0, width - _BAR_GAP),
                height,
            )
            # Extremo superior redondeado y base anclada a la línea del eje.
            radius = min(_BAR_RADIUS, bar.width() / 2, bar.height())
            painter.drawRoundedRect(bar, radius, radius)
            if bar.height() > radius:
                painter.drawRect(
                    QRectF(bar.left(), bar.bottom() - radius, bar.width(), radius)
                )

    def _draw_axis(self, painter: QPainter, plot: QRectF) -> None:
        painter.setPen(QPen(QColor(PALETTE.baseline), 1))
        painter.drawLine(
            int(plot.left()), int(plot.bottom()), int(plot.right()), int(plot.bottom())
        )
        font = QFont(painter.font())
        font.setPointSizeF(7.5)
        painter.setFont(font)
        painter.setPen(QColor(PALETTE.ink_muted))
        for value in (0, 25, 50, 75, 100):
            x = plot.left() + plot.width() * value / 100
            painter.drawText(QRectF(x - 14, plot.bottom() + 2, 28, 14), Qt.AlignCenter, str(value))

    def _draw_thresholds(self, painter: QPainter, plot: QRectF) -> None:
        font = QFont(painter.font())
        font.setPointSizeF(7.5)
        font.setBold(True)
        painter.setFont(font)
        for value in (self._minimum, self._review, self._safe):
            x = plot.left() + plot.width() * value / 100
            pen = QPen(QColor(PALETTE.ink_secondary), 1, Qt.DashLine)
            painter.setPen(pen)
            painter.drawLine(int(x), int(plot.top()), int(x), int(plot.bottom()))
            painter.setPen(QColor(PALETTE.ink_secondary))
            painter.drawText(QRectF(x - 16, plot.top() - 1, 32, 12), Qt.AlignCenter, f"{value:.0f}")

    def _draw_legend(self, painter: QPainter) -> None:
        """Cada franja con su nombre: la identidad nunca depende solo del color."""
        counts = self.counts_by_band()
        font = QFont(painter.font())
        font.setPointSizeF(8)
        font.setBold(False)
        painter.setFont(font)

        x = 12.0
        y = self.height() - _LEGEND_HEIGHT + 6
        for key in ("duplicado_seguro", "revisar", "dudoso"):
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(BAND_COLORS[key]))
            painter.drawRoundedRect(QRectF(x, y, 9, 9), 2, 2)
            painter.setPen(QColor(PALETTE.ink_secondary))
            text = f"{BAND_LABELS[key]} ({counts[key]:,})"
            painter.drawText(QRectF(x + 14, y - 3, 200, 15), Qt.AlignLeft | Qt.AlignVCenter, text)
            x += 16 + painter.fontMetrics().horizontalAdvance(text) + 18
