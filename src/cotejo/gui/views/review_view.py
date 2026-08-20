"""Paso 5 · Revisión.

Lo que el sistema propone y lo que una persona decide son cosas distintas. Esta
pantalla es donde se juntan: cada grupo con su registro original arriba y sus
posibles duplicados debajo, la explicación completa a un clic, y dos botones
para confirmar o rechazar.

Esas decisiones no son solo para el informe. Son la primera métrica honesta del
sistema: de lo revisado, cuánto era duplicado de verdad.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...core.explain import pair_summary, render_pair
from ...core.model import FieldRole
from ..state import ProjectState
from ..theme import BAND_COLORS, BAND_LABELS, PALETTE
from ..widgets import StatRow, hint, summary_to_html

__all__ = ["ReviewView"]

ORIGINAL_LABEL = "original"

HELP_GROUPS = (
    "El registro marcado como original es el más antiguo del grupo. Selecciona un posible "
    "duplicado para ver por qué el sistema lo propuso, y decide. Tus veredictos se guardan "
    "en el proyecto y alimentan la pantalla de mejora."
)

HELP_QUERIES = (
    "Cada consulta con lo que se encontró en el otro archivo, del candidato más parecido al "
    "menos. Selecciona uno para ver por qué se propuso, y decide si es el mismo. Las consultas "
    "sin ninguna coincidencia también están en la lista: no encontrarlas suele ser el resultado."
)


class ReviewView(QWidget):
    """Revisar grupo por grupo y decidir."""

    def __init__(self, state: ProjectState) -> None:
        super().__init__()
        self.state = state

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("Revisión")
        title.setObjectName("Title")
        layout.addWidget(title)
        self.help = hint(HELP_GROUPS)
        layout.addWidget(self.help)

        selector = QHBoxLayout()
        selector.addWidget(QLabel("Mostrar:"))
        self.mode = QComboBox()
        self.mode.addItem("Grupos propuestos", "grupos")
        # Revisar lo descartado es la única forma de descubrir que un veto está
        # tirando duplicados reales: si no se mira, no se entera nadie.
        self.mode.addItem("Descartados por un veto", "descartados")
        self.mode.currentIndexChanged.connect(self.reload)
        selector.addWidget(self.mode)
        selector.addStretch(1)
        layout.addLayout(selector)

        self.stats = StatRow()
        self.stats.add("groups", "Grupos")
        self.stats.add("confirmed", "Confirmados", accent=PALETTE.good)
        self.stats.add("rejected", "Rechazados", accent=PALETTE.critical)
        self.stats.add("precision", "Aciertos", "de lo revisado hasta ahora")
        layout.addWidget(self.stats)

        splitter = QSplitter(Qt.Horizontal)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Registro", "Coincidencia", "Decisión", "Datos"])
        self.tree.setAlternatingRowColors(True)
        # Anchos fijos en las tres primeras columnas para que la de datos —la
        # que de verdad se lee al revisar— se quede con el espacio sobrante.
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        self.tree.setColumnWidth(0, 150)
        self.tree.setColumnWidth(1, 95)
        self.tree.setColumnWidth(2, 85)
        self.tree.currentItemChanged.connect(self._selection_changed)
        splitter.addWidget(self.tree)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(10, 0, 0, 0)

        header = QHBoxLayout()
        header.addWidget(QLabel("Por qué se propuso"))
        header.addStretch(1)
        # Dos públicos, un panel: quien revisa el catálogo lee el resumen; quien
        # está afinando el perfil necesita ver los comparadores y los umbrales.
        self.technical = QCheckBox("Ver detalle técnico")
        self.technical.toggled.connect(self._selection_changed)
        header.addWidget(self.technical)
        right_layout.addLayout(header)

        self.explanation = QTextEdit()
        self.explanation.setReadOnly(True)
        right_layout.addWidget(self.explanation, 1)

        buttons = QHBoxLayout()
        self.confirm_button = QPushButton("Confirmar duplicado")
        self.confirm_button.clicked.connect(lambda: self._decide("confirmado"))
        self.reject_button = QPushButton("No es duplicado")
        self.reject_button.clicked.connect(lambda: self._decide("rechazado"))
        self.clear_button = QPushButton("Dejar pendiente")
        self.clear_button.clicked.connect(lambda: self._decide("pendiente"))
        for button in (self.confirm_button, self.reject_button, self.clear_button):
            button.setEnabled(False)
            buttons.addWidget(button)
        right_layout.addLayout(buttons)
        splitter.addWidget(right)
        splitter.setSizes([760, 400])

        layout.addWidget(splitter, 1)

        state.result_ready.connect(self.reload)
        state.decisions_changed.connect(self._update_stats)

    # -- carga --------------------------------------------------------------

    @property
    def showing_rejected(self) -> bool:
        return self.mode.currentData() == "descartados"

    def reload(self) -> None:
        result = self.state.result
        self.tree.clear()
        self.explanation.clear()
        self._retitle()
        self._update_buttons_text()
        if result is None:
            return
        if self.showing_rejected:
            self._fill_rejected(result)
            self._update_stats()
            return
        if result.is_cross:
            self._fill_queries(result)
            self._update_stats()
            return

        columns = [
            f.column
            for f in result.profile.fields
            if f.role not in (FieldRole.KEY, FieldRole.DISPLAY)
        ][:3]
        records = result.by_key

        for group in result.groups:
            canonical = records.get(group.canonical)
            parent = QTreeWidgetItem(
                [
                    f"Grupo {group.group_id}  ·  {group.canonical}",
                    ORIGINAL_LABEL,
                    "",
                    _summary(canonical, columns),
                ]
            )
            parent.setData(0, Qt.UserRole, ("group", group.group_id))
            font = parent.font(0)
            font.setBold(True)
            parent.setFont(0, font)
            self.tree.addTopLevelItem(parent)

            for key in group.members:
                score = group.scores.get(key, 0.0)
                band = result.band_of(score)
                child = QTreeWidgetItem(
                    [key, f"{score:.0f}%", "pendiente", _summary(records.get(key), columns)]
                )
                child.setData(0, Qt.UserRole, ("member", group.canonical, key))
                # El color de la franja acompaña al porcentaje, que ya está
                # escrito: la identidad nunca depende solo del color.
                child.setForeground(1, Qt.GlobalColor.black)
                child.setToolTip(1, BAND_LABELS[band])
                child.setBackground(1, _soft(BAND_COLORS[band]))
                parent.addChild(child)

            parent.setExpanded(True)

        self._update_stats()

    def _retitle(self) -> None:
        """Las etiquetas dicen lo que hay debajo: grupos o consultas."""
        cruzado = self.state.result is not None and self.state.result.is_cross
        self.mode.setItemText(0, "Coincidencias por consulta" if cruzado else "Grupos propuestos")
        self.tree.setHeaderLabels(
            ["Consulta y candidatos", "Parecido", "Decisión", "Datos"]
            if cruzado
            else ["Registro", "Coincidencia", "Decisión", "Datos"]
        )
        self.tree.setColumnWidth(0, 190 if cruzado else 150)
        self.tree.setColumnWidth(1, 120 if cruzado else 95)
        self.stats.relabel("groups", "Consultas" if cruzado else "Grupos")
        self.help.setText(HELP_QUERIES if cruzado else HELP_GROUPS)

    def _fill_queries(self, result) -> None:
        """Cada consulta con sus candidatos debajo, del más parecido al menos.

        Las que no encontraron nada también aparecen, y con todas sus letras:
        al buscar en un catálogo ajeno, *no está* suele ser justo lo que se fue
        a averiguar."""
        columns = [
            f.column
            for f in result.profile.fields
            if f.role not in (FieldRole.KEY, FieldRole.DISPLAY)
        ][:3]
        records = result.by_key

        for query in result.queries:
            asked = records.get(query.query)
            etiqueta = asked.key if asked is not None else query.query
            parent = QTreeWidgetItem(
                [
                    f"Consulta {etiqueta}",
                    _how_many(len(query.matches)),
                    "",
                    _summary(asked, columns),
                ]
            )
            parent.setData(0, Qt.UserRole, ("query", query.query))
            font = parent.font(0)
            font.setBold(True)
            parent.setFont(0, font)
            if not query.found:
                parent.setForeground(1, _pen(PALETTE.ink_muted))
            self.tree.addTopLevelItem(parent)

            for pair in query.matches:
                candidate = records.get(pair.right)
                band = result.band_of(pair.score)
                child = QTreeWidgetItem(
                    [
                        candidate.key if candidate is not None else pair.right,
                        f"{pair.score:.0f}%",
                        self.state.verdict_of(query.query, pair.right),
                        _summary(candidate, columns),
                    ]
                )
                child.setData(0, Qt.UserRole, ("member", query.query, pair.right))
                child.setToolTip(1, BAND_LABELS[band])
                child.setBackground(1, _soft(BAND_COLORS[band]))
                parent.addChild(child)
            parent.setExpanded(True)

    def _fill_rejected(self, result) -> None:
        """Los pares que algún veto descartó, agrupados por la regla que lo hizo."""
        columns = [
            f.column
            for f in result.profile.fields
            if f.role not in (FieldRole.KEY, FieldRole.DISPLAY)
        ][:3]
        records = result.by_key

        por_regla: dict[str, list] = {}
        for pair in result.rejected:
            veto = pair.explanation.veto_applied
            if veto is not None:
                por_regla.setdefault(veto.rule, []).append(pair)

        if not por_regla:
            vacio = QTreeWidgetItem(["Ningún veto descartó pares en esta ejecución", "", "", ""])
            self.tree.addTopLevelItem(vacio)
            return

        for rule, pares in sorted(por_regla.items(), key=lambda kv: -len(kv[1])):
            total = result.stats.vetoed.get(rule, len(pares))
            mostrados = (
                f"{len(pares)} de {total:,}" if total > len(pares) else f"{len(pares)}"
            )
            parent = QTreeWidgetItem([rule, mostrados, "", "ejemplos de lo que descartó"])
            font = parent.font(0)
            font.setBold(True)
            parent.setFont(0, font)
            self.tree.addTopLevelItem(parent)

            for pair in pares:
                left, right = pair.left, pair.right
                child = QTreeWidgetItem(
                    [
                        f"{left} · {right}",
                        "descartado",
                        self.state.verdict_of(left, right),
                        _summary(records.get(right), columns),
                    ]
                )
                child.setData(0, Qt.UserRole, ("member", left, right))
                parent.addChild(child)
            parent.setExpanded(True)

    # -- interacción --------------------------------------------------------

    def _selection_changed(self) -> None:
        item = self.tree.currentItem()
        data = item.data(0, Qt.UserRole) if item else None
        enabled = bool(data and data[0] == "member")
        for button in (self.confirm_button, self.reject_button, self.clear_button):
            button.setEnabled(enabled)

        result = self.state.result
        if not enabled or result is None:
            self.explanation.clear()
            return

        _, canonical, key = data
        objetivo = {canonical, key}
        pair = next(
            (p for p in list(result.pairs) + list(result.rejected) if {p.left, p.right} == objetivo),
            None,
        )
        if pair is None:
            self.explanation.setPlainText(
                "Este registro entró al grupo por encadenamiento con otro miembro, "
                "no por un par directo con el original."
            )
            return
        if self.technical.isChecked():
            columns = [
                f.column
                for f in result.profile.fields
                if f.role not in (FieldRole.KEY, FieldRole.DISPLAY)
            ]
            self.explanation.setObjectName("Mono")
            self.explanation.setPlainText(render_pair(pair, result.by_key, columns))
        else:
            # El resumen es prosa: va en la fuente de texto, no en la de código.
            self.explanation.setObjectName("")
            self.explanation.setHtml(
                summary_to_html(pair_summary(pair, result.by_key, result.profile))
            )
        self.explanation.style().unpolish(self.explanation)
        self.explanation.style().polish(self.explanation)

    def _decide(self, verdict: str) -> None:
        item = self.tree.currentItem()
        data = item.data(0, Qt.UserRole) if item else None
        if not data or data[0] != "member":
            return
        _, canonical, key = data
        self.state.decide(canonical, key, verdict)
        item.setText(2, verdict)
        if verdict == "confirmado":
            item.setForeground(2, _pen(PALETTE.good))
        elif verdict == "rechazado":
            item.setForeground(2, _pen(PALETTE.critical))
        else:
            item.setForeground(2, _pen(PALETTE.ink_secondary))

    def _update_buttons_text(self) -> None:
        """Las etiquetas dicen lo que significa decidir en cada modo.

        Sobre un grupo, confirmar es "sí, son el mismo". Sobre un descartado,
        confirmar es "el veto se equivocó" — la misma decisión, con una
        consecuencia distinta, y conviene que se lea así.
        """
        cruzado = self.state.result is not None and self.state.result.is_cross
        if self.showing_rejected:
            self.confirm_button.setText("Sí era duplicado")
            self.reject_button.setText("Bien descartado")
        elif cruzado:
            self.confirm_button.setText("Es el mismo")
            self.reject_button.setText("No es el mismo")
        else:
            self.confirm_button.setText("Confirmar duplicado")
            self.reject_button.setText("No es duplicado")

    def _update_stats(self) -> None:
        result = self.state.result
        counts = self.state.decision_counts()
        if result is None:
            self.stats.set("groups", "—")
        elif result.is_cross:
            self.stats.set(
                "groups",
                f"{len(result.queries):,}",
                f"{len(result.not_found()):,} sin coincidencias",
            )
        else:
            self.stats.set("groups", f"{len(result.groups):,}")
        counts = self.state.historic_counts() if self.state.store else counts
        self.stats.set("confirmed", f"{counts['confirmado']:,}")
        self.stats.set("rejected", f"{counts['rechazado']:,}")
        precision = self.state.precision_so_far()
        self.stats.set(
            "precision",
            "—" if precision is None else f"{precision:.0%}",
            "de lo revisado hasta ahora",
        )


def _how_many(n: int) -> str:
    """Cuántos candidatos trae la consulta, dicho en palabras."""
    if n == 0:
        return "ninguno"
    return "1 candidato" if n == 1 else f"{n} candidatos"


def _summary(record, columns: list[str]) -> str:
    if record is None:
        return ""
    partes = [str(record.raw.get(c, "")) for c in columns]
    return "  ·  ".join(p for p in partes if p)


def _soft(hex_color: str):
    from PySide6.QtGui import QBrush, QColor

    color = QColor(hex_color)
    color.setAlpha(60)
    return QBrush(color)


def _pen(hex_color: str):
    from PySide6.QtGui import QBrush, QColor

    return QBrush(QColor(hex_color))
