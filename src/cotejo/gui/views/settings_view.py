"""Paso 3 · Ajustes.

Tres decisiones distintas, tres pestañas: cómo se limpian los datos, qué
descarta pares y dónde están los cortes.

La pestaña de normalización muestra el efecto de cada regla sobre un valor real
del archivo mientras se edita. La de umbrales enseña la distribución de
puntajes debajo de los controles: mover un corte a ciegas es adivinar.
"""

from __future__ import annotations


from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.explain import render_features, render_trace
from ...core.model import FieldRole
from ...core.profile import RuleSpec, VetoSpec
from ...core.registry import NORMALIZERS, VETOES
from ..state import ProjectState
from ..theme import PALETTE
from ..widgets import ParamsEditor, ScoreHistogram, hint, section_title

__all__ = ["SettingsView"]


class SettingsView(QTabWidget):
    """Normalización, heurísticas y umbrales."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state
        self.normalization = NormalizationTab(state)
        self.vetoes = VetoesTab(state)
        self.thresholds = ThresholdsTab(state)
        self.addTab(self.normalization, "Normalización")
        self.addTab(self.vetoes, "Heurísticas")
        self.addTab(self.thresholds, "Umbrales")

        state.profile_changed.connect(self.reload)
        state.result_ready.connect(self.thresholds.reload)

    def reload(self) -> None:
        self.normalization.reload()
        self.vetoes.reload()
        self.thresholds.reload()


# ---------------------------------------------------------------------------


class NormalizationTab(QWidget):
    """Qué se le hace a cada columna antes de compararla."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state
        self._loading = False
        self._applying = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)

        top = QHBoxLayout()
        top.addWidget(QLabel("Columna:"))
        self.column_box = QComboBox()
        self.column_box.currentIndexChanged.connect(self._column_changed)
        top.addWidget(self.column_box, 1)
        outer.addLayout(top)
        outer.addWidget(
            hint(
                "Las reglas se aplican en orden, de arriba abajo. Desmarca lo que no quieras y "
                "usa las flechas para cambiar el orden: el resultado se actualiza al instante."
            )
        )

        splitter = QSplitter(Qt.Horizontal)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(section_title("Reglas"))
        self.rules = QListWidget()
        self.rules.itemChanged.connect(self._rules_changed)
        self.rules.currentRowChanged.connect(self._show_params)
        left_layout.addWidget(self.rules, 1)

        buttons = QHBoxLayout()
        up = QPushButton("↑")
        up.setFixedWidth(36)
        up.clicked.connect(lambda: self._move(-1))
        down = QPushButton("↓")
        down.setFixedWidth(36)
        down.clicked.connect(lambda: self._move(1))
        buttons.addWidget(up)
        buttons.addWidget(down)
        buttons.addStretch(1)
        left_layout.addLayout(buttons)

        self.params_area = QScrollArea()
        self.params_area.setWidgetResizable(True)
        self.params_area.setFixedHeight(150)
        left_layout.addWidget(QLabel("Parámetros de la regla seleccionada"))
        left_layout.addWidget(self.params_area)
        splitter.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(section_title("Vista previa"))
        self.sample = QLineEdit()
        self.sample.setPlaceholderText("escribe un valor para ver qué le pasa")
        self.sample.textChanged.connect(self._refresh_preview)
        right_layout.addWidget(self.sample)
        self.preview = QTextEdit()
        self.preview.setObjectName("Mono")
        self.preview.setReadOnly(True)
        right_layout.addWidget(self.preview, 1)
        splitter.addWidget(right)

        splitter.setSizes([420, 520])
        outer.addWidget(splitter, 1)

        self._editor: ParamsEditor | None = None

    # -- carga --------------------------------------------------------------

    def reload(self) -> None:
        profile = self.state.profile
        if profile is None or self._applying:
            return
        current = self.column_box.currentText()
        self._loading = True
        self.column_box.clear()
        for field in profile.fields:
            if field.role in (FieldRole.KEY, FieldRole.DISPLAY):
                continue
            self.column_box.addItem(field.column)
        if current:
            index = self.column_box.findText(current)
            if index >= 0:
                self.column_box.setCurrentIndex(index)
        self._loading = False
        self._column_changed()

    def _current_field(self):
        profile = self.state.profile
        column = self.column_box.currentText()
        if profile is None or not column:
            return None
        try:
            return profile.field(column)
        except Exception:  # noqa: BLE001 - la columna pudo cambiar de nombre
            return None

    def _column_changed(self) -> None:
        if self._loading:
            return
        field = self._current_field()
        if field is None:
            self.rules.clear()
            self.preview.clear()
            return

        active = [step.rule for step in field.normalization_steps()]
        params = {step.rule: step.params for step in field.normalization_steps()}
        ordered = active + [name for name in NORMALIZERS.names() if name not in active]

        self._loading = True
        self.rules.clear()
        for name in ordered:
            info = NORMALIZERS.get(name)
            item = QListWidgetItem(f"{name} — {info.summary}")
            item.setData(Qt.UserRole, name)
            item.setData(Qt.UserRole + 1, params.get(name, {}))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if name in active else Qt.Unchecked)
            self.rules.addItem(item)
        self._loading = False

        self.sample.setText(self._sample_value(field.column))
        self.rules.setCurrentRow(0)
        self._refresh_preview()

    def _sample_value(self, column: str) -> str:
        table = self.state.table
        if table is None:
            return ""
        for row in table.rows[:200]:
            value = row.get(column)
            if value not in (None, ""):
                return str(value)
        return ""

    # -- edición ------------------------------------------------------------

    def _rules_changed(self, _item: QListWidgetItem) -> None:
        if self._loading:
            return
        self._apply()

    def _move(self, delta: int) -> None:
        row = self.rules.currentRow()
        target = row + delta
        if row < 0 or not 0 <= target < self.rules.count():
            return
        item = self.rules.takeItem(row)
        self.rules.insertItem(target, item)
        self.rules.setCurrentRow(target)
        self._apply()

    def _apply(self) -> None:
        field = self._current_field()
        if field is None:
            return
        steps: list[RuleSpec] = []
        for index in range(self.rules.count()):
            item = self.rules.item(index)
            if item.checkState() is not Qt.Checked:
                continue
            steps.append(
                RuleSpec(rule=item.data(Qt.UserRole), params=dict(item.data(Qt.UserRole + 1) or {}))
            )
        field.normalize = steps
        self._applying = True
        try:
            self.state.touch_profile()
        finally:
            self._applying = False
        self._refresh_preview()

    def _show_params(self, row: int) -> None:
        if row < 0 or row >= self.rules.count():
            self.params_area.setWidget(QWidget())
            return
        item = self.rules.item(row)
        info = NORMALIZERS.get(item.data(Qt.UserRole))
        editor = ParamsEditor(info, item.data(Qt.UserRole + 1) or {})
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(editor)
        apply_button = QPushButton("Aplicar parámetros")
        apply_button.clicked.connect(lambda: self._apply_params(item, editor))
        layout.addWidget(apply_button)
        layout.addStretch(1)
        self.params_area.setWidget(container)
        self._editor = editor

    def _apply_params(self, item: QListWidgetItem, editor: ParamsEditor) -> None:
        item.setData(Qt.UserRole + 1, editor.values())
        self._apply()

    # -- vista previa -------------------------------------------------------

    def _refresh_preview(self) -> None:
        field = self._current_field()
        builder = self.state.builder
        if field is None or builder is None:
            return
        value = self.sample.text()
        try:
            trace = builder.trace(field.column, value)
            features = builder.features_of(field.column, trace.result)
        except Exception as exc:  # noqa: BLE001 - una regla del usuario puede fallar
            self.preview.setPlainText(f"No se pudo aplicar la normalización:\n{exc}")
            return
        partes = ["normalización", render_trace(trace)]
        if features:
            partes += ["", "rasgos extraídos", render_features(features)]
        self.preview.setPlainText("\n".join(partes))


# ---------------------------------------------------------------------------


class VetoesTab(QWidget):
    """Qué descarta un par sin importar cuánto puntaje tenga."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state
        self._loading = False
        self._applying = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        layout.addWidget(
            hint(
                "Un veto descarta el par aunque todo lo demás coincida. Aquí vive el conocimiento "
                "del dominio: lo que tú sabes que nunca es el mismo artículo. Todos actúan solo "
                "cuando ambos registros traen el dato."
            )
        )

        splitter = QSplitter(Qt.Horizontal)

        self.list = QListWidget()
        self.list.itemChanged.connect(self._changed)
        self.list.currentRowChanged.connect(self._show_params)
        splitter.addWidget(self.list)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(8, 0, 0, 0)
        self.description = QLabel("")
        self.description.setWordWrap(True)
        self.description.setStyleSheet(f"color: {PALETTE.ink_secondary};")
        right_layout.addWidget(self.description)
        self.params_area = QScrollArea()
        self.params_area.setWidgetResizable(True)
        right_layout.addWidget(self.params_area, 1)
        splitter.addWidget(right)
        splitter.setSizes([420, 520])

        layout.addWidget(splitter, 1)

    def reload(self) -> None:
        profile = self.state.profile
        if profile is None or self._applying:
            # El cambio lo originó esta misma pestaña: reconstruir la lista
            # destruiría el elemento sobre el que se acaba de hacer clic.
            return
        active = {v.rule: v for v in profile.vetoes}

        self._loading = True
        self.list.clear()
        for name in VETOES.names():
            info = VETOES.get(name)
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, name)
            spec = active.get(name)
            item.setData(Qt.UserRole + 1, dict(spec.params) if spec else {})
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if spec else Qt.Unchecked)
            item.setToolTip(info.summary)
            self.list.addItem(item)
        self._loading = False
        self.list.setCurrentRow(0)

    def _changed(self, _item: QListWidgetItem) -> None:
        if not self._loading:
            self._apply()

    def _apply(self) -> None:
        profile = self.state.profile
        if profile is None:
            return
        vetoes: list[VetoSpec] = []
        for index in range(self.list.count()):
            item = self.list.item(index)
            if item.checkState() is Qt.Checked:
                vetoes.append(
                    VetoSpec(
                        rule=item.data(Qt.UserRole),
                        params=dict(item.data(Qt.UserRole + 1) or {}),
                    )
                )
        profile.vetoes = vetoes
        self._applying = True
        try:
            self.state.touch_profile()
        finally:
            self._applying = False

    def _show_params(self, row: int) -> None:
        if row < 0 or row >= self.list.count():
            return
        item = self.list.item(row)
        info = VETOES.get(item.data(Qt.UserRole))
        self.description.setText(info.doc or info.summary)

        editor = ParamsEditor(info, item.data(Qt.UserRole + 1) or {})
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(editor)
        apply_button = QPushButton("Aplicar parámetros")
        apply_button.clicked.connect(lambda: self._apply_params(item, editor))
        layout.addWidget(apply_button)
        layout.addStretch(1)
        self.params_area.setWidget(container)

    def _apply_params(self, item: QListWidgetItem, editor: ParamsEditor) -> None:
        item.setData(Qt.UserRole + 1, editor.values())
        if item.checkState() is Qt.Checked:
            self._apply()


# ---------------------------------------------------------------------------


class ThresholdsTab(QWidget):
    """Dónde están los cortes, con la distribución debajo."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state
        self._loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        layout.addWidget(
            hint(
                "Por encima del corte alto, el sistema está seguro. Entre los dos, conviene revisar. "
                "Por debajo del mínimo, ni se reporta. El histograma muestra dónde estás cortando."
            )
        )

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.safe = self._spin(90)
        self.review = self._spin(70)
        self.minimum = self._spin(55)
        form.addRow("Duplicado seguro, a partir de", self.safe)
        form.addRow("Revisar, a partir de", self.review)
        form.addRow("Mínimo para reportar", self.minimum)
        layout.addLayout(form)

        self.histogram = ScoreHistogram()
        layout.addWidget(self.histogram, 1)

        self.caption = QLabel("Ejecuta una comparación para ver la distribución real.")
        self.caption.setObjectName("Hint")
        layout.addWidget(self.caption)

    def _spin(self, value: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(0, 100)
        spin.setDecimals(0)
        spin.setValue(value)
        spin.setFixedWidth(110)
        spin.valueChanged.connect(self._apply)
        return spin

    def reload(self) -> None:
        profile = self.state.profile
        if profile is None:
            return
        self._loading = True
        self.safe.setValue(profile.thresholds.safe_duplicate)
        self.review.setValue(profile.thresholds.review)
        self.minimum.setValue(profile.thresholds.minimum_report)
        self._loading = False

        result = self.state.result
        if result is not None:
            self.histogram.set_scores([p.score for p in result.pairs])
            self.caption.setText(
                f"{len(result.pairs):,} pares reportados en la última comparación."
            )
        self.histogram.set_thresholds(
            profile.thresholds.safe_duplicate,
            profile.thresholds.review,
            profile.thresholds.minimum_report,
        )

    def _apply(self) -> None:
        profile = self.state.profile
        if self._loading or profile is None:
            return
        # Se mantiene el orden mínimo <= revisar <= seguro: el perfil lo exige y
        # dejar que se crucen produciría un error al validar.
        safe = self.safe.value()
        review = min(self.review.value(), safe)
        minimum = min(self.minimum.value(), review)
        self.review.blockSignals(True)
        self.minimum.blockSignals(True)
        self.review.setValue(review)
        self.minimum.setValue(minimum)
        self.review.blockSignals(False)
        self.minimum.blockSignals(False)

        profile.thresholds.safe_duplicate = safe
        profile.thresholds.review = review
        profile.thresholds.minimum_report = minimum
        self.histogram.set_thresholds(safe, review, minimum)
