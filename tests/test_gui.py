"""La interfaz gráfica, probada sin pantalla.

Qt puede renderizar en un búfer en memoria (``QT_QPA_PLATFORM=offscreen``), lo
que permite construir la ventana entera, cargar datos, ejecutar el motor y
comprobar el resultado en integración continua, sin monitor.

No se prueba cómo se ve —eso se revisa mirando—, sino lo que hace: que las
pantallas se construyan, que el mapeo modifique el perfil de verdad, que el
laboratorio explique, y que la ventana no conozca los detalles del motor más
allá de lo que este expone.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6", reason="la interfaz gráfica necesita PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cotejo.core.model import FieldRole  # noqa: E402
from cotejo.gui.app import STEPS, MainWindow  # noqa: E402
from cotejo.gui.state import ProjectState  # noqa: E402
from cotejo.gui.theme import BAND_COLORS, BAND_LABELS, STYLESHEET  # noqa: E402
from cotejo.gui.widgets import ParamsEditor, ScoreHistogram  # noqa: E402

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    application.setStyleSheet(STYLESHEET)
    return application


@pytest.fixture()
def window(app):
    win = MainWindow()
    win.resize(1200, 760)
    yield win
    win.state.close_project()
    win.close()


@pytest.fixture()
def loaded(window, tmp_path):
    """Los datos se copian fuera del repositorio.

    Cargar un archivo crea su proyecto al lado, y las pruebas no tienen por qué
    dejar archivos sueltos en `examples/` ni compartir decisiones entre sí.
    """
    import shutil

    destino = tmp_path / "abarrotes.csv"
    shutil.copy(EXAMPLES / "abarrotes.csv", destino)
    window.load_file(destino)
    yield window
    window.state.close_project()


# ---------------------------------------------------------------------------
# Arranque y navegación
# ---------------------------------------------------------------------------


def test_the_window_opens_without_data(window) -> None:
    assert window.steps.count() == len(STEPS)
    assert window.step_enabled(0)
    assert not window.step_enabled(1), "sin datos no hay nada que mapear"


def test_loading_a_file_unlocks_the_workflow(loaded) -> None:
    assert loaded.state.has_data
    assert loaded.state.profile is not None
    for index in (1, 2, 3, 5, 6):
        assert loaded.step_enabled(index), f"el paso {STEPS[index][0]} debería estar disponible"


def test_review_stays_locked_until_there_is_a_result(loaded) -> None:
    assert not loaded.step_enabled(4)


def test_every_screen_can_be_opened(loaded) -> None:
    for index in range(len(STEPS)):
        if loaded.step_enabled(index):
            loaded.go_to(index)
            assert loaded.pages.currentIndex() == index


# ---------------------------------------------------------------------------
# Mapeo
# ---------------------------------------------------------------------------


def test_the_mapping_shows_one_row_per_column(loaded) -> None:
    loaded.go_to(1)
    view = loaded.mapping_view
    assert view.table.rowCount() == len(loaded.state.profile.fields)


def test_changing_a_role_changes_the_profile(loaded) -> None:
    loaded.go_to(1)
    view = loaded.mapping_view
    row = next(
        i for i, f in enumerate(loaded.state.profile.fields) if f.role is not FieldRole.KEY
    )
    combo = view.table.cellWidget(row, 1)
    target = combo.findData(FieldRole.DISPLAY)
    combo.setCurrentIndex(target)

    assert loaded.state.profile.fields[row].role is FieldRole.DISPLAY
    assert loaded.state.profile.fields[row].normalize is None, (
        "al cambiar de papel, la normalización vuelve a la del rol nuevo"
    )


def test_the_scope_control_only_applies_to_partitions(loaded) -> None:
    loaded.go_to(1)
    view = loaded.mapping_view
    for row, field in enumerate(loaded.state.profile.fields):
        scope = view.table.cellWidget(row, 2)
        assert scope.isEnabled() == (field.role is FieldRole.PARTITION)


# ---------------------------------------------------------------------------
# Ajustes
# ---------------------------------------------------------------------------


def test_the_normalization_tab_previews_a_real_value(loaded) -> None:
    loaded.go_to(2)
    tab = loaded.settings_view.normalization
    tab.column_box.setCurrentText("descripcion")
    tab.sample.setText("Jugo del Vallé 355ml")
    assert "normalización" in tab.preview.toPlainText()
    assert "JUGO DEL VALLE" in tab.preview.toPlainText()


def test_unchecking_a_rule_removes_it_from_the_profile(loaded) -> None:
    loaded.go_to(2)
    tab = loaded.settings_view.normalization
    tab.column_box.setCurrentText("descripcion")
    antes = len(loaded.state.profile.field("descripcion").normalization_steps())

    for index in range(tab.rules.count()):
        item = tab.rules.item(index)
        if item.checkState() is Qt.Checked:
            item.setCheckState(Qt.Unchecked)
            break

    despues = len(loaded.state.profile.field("descripcion").normalization_steps())
    assert despues == antes - 1


def test_the_veto_list_offers_every_rule_in_the_catalog(loaded) -> None:
    from cotejo.core.registry import VETOES

    loaded.go_to(2)
    tab = loaded.settings_view.vetoes
    nombres = {tab.list.item(i).data(Qt.UserRole) for i in range(tab.list.count())}
    assert set(VETOES.names()) <= nombres


def test_enabling_a_veto_adds_it_to_the_profile(loaded) -> None:
    loaded.go_to(2)
    tab = loaded.settings_view.vetoes
    for index in range(tab.list.count()):
        item = tab.list.item(index)
        if item.checkState() is Qt.Unchecked:
            item.setCheckState(Qt.Checked)
            assert item.data(Qt.UserRole) in {v.rule for v in loaded.state.profile.vetoes}
            return
    pytest.skip("todos los vetos ya estaban activos")


def test_thresholds_cannot_cross_each_other(loaded) -> None:
    """El perfil exige mínimo <= revisar <= seguro; la ventana lo respeta."""
    loaded.go_to(2)
    tab = loaded.settings_view.thresholds
    tab.reload()
    tab.safe.setValue(60)
    assert tab.review.value() <= 60
    assert tab.minimum.value() <= tab.review.value()
    loaded.state.profile.validate_rules()


# ---------------------------------------------------------------------------
# Laboratorio
# ---------------------------------------------------------------------------


def test_the_lab_explains_a_single_value(loaded) -> None:
    loaded.go_to(6)
    tab = loaded.lab_view.value_tab
    tab.column_box.setCurrentText("descripcion")
    tab.value.setText("Jugo del Vallé Naránja")
    salida = tab.output.toPlainText()
    assert "normalización" in salida
    assert "strip_accents" in salida


def test_the_lab_explains_a_pair_in_plain_language(loaded) -> None:
    """Por omisión se lee, no se descifra."""
    loaded.go_to(6)
    tab = loaded.lab_view.pair_tab
    tab.left.setText("1")
    tab.right.setText("2")
    tab.compare()
    salida = tab.output.toPlainText()
    assert "Coinciden en" in salida
    assert "Por qué se propuso" in salida
    assert "umbral" not in salida, "el resumen no debe contener jerga interna"
    assert "«" not in salida, "las marcas del núcleo se convierten en formato, no se muestran"


def test_the_lab_can_switch_to_the_technical_detail(loaded) -> None:
    loaded.go_to(6)
    tab = loaded.lab_view.pair_tab
    tab.left.setText("1")
    tab.right.setText("2")
    tab.compare()
    tab.technical.setChecked(True)
    salida = tab.output.toPlainText()
    assert "par 1 <-> 2" in salida
    assert "señales" in salida
    assert "umbral" in salida


def test_switching_the_detail_does_not_recompute(loaded) -> None:
    """Alternar la vista redibuja lo ya calculado; no vuelve a comparar."""
    loaded.go_to(6)
    tab = loaded.lab_view.pair_tab
    tab.left.setText("1")
    tab.right.setText("2")
    tab.compare()
    primero = tab._last
    tab.technical.setChecked(True)
    assert tab._last is primero


def test_the_lab_says_when_a_key_does_not_exist(loaded) -> None:
    loaded.go_to(6)
    tab = loaded.lab_view.pair_tab
    tab.left.setText("1")
    tab.right.setText("no-existe")
    tab.compare()
    assert "No encontré" in tab.output.toPlainText()


# ---------------------------------------------------------------------------
# Ejecución y revisión
# ---------------------------------------------------------------------------


def run_engine(window) -> None:
    """Ejecuta el motor por la ventana y espera al hilo."""
    window.go_to(3)
    window.run_view.start()
    worker = window.run_view._worker
    assert worker is not None
    assert worker.wait(60_000), "la ejecución no terminó a tiempo"
    QApplication.processEvents()


def test_running_produces_a_result_and_unlocks_review(loaded) -> None:
    run_engine(loaded)
    assert loaded.state.has_result
    assert loaded.step_enabled(4)


def test_the_run_screen_reports_what_each_veto_discarded(loaded) -> None:
    run_engine(loaded)
    filas = loaded.run_view.vetoes.rowCount()
    assert filas == len(loaded.state.result.stats.vetoed)


def test_finishing_does_not_hijack_the_screen(loaded) -> None:
    """Quien acaba de ejecutar está leyendo el resumen; no se le cambia de vista."""
    run_engine(loaded)
    assert loaded.pages.currentIndex() == 3


def test_review_lists_the_groups_with_their_duplicates(loaded) -> None:
    run_engine(loaded)
    loaded.go_to(4)
    tree = loaded.review_view.tree
    assert tree.topLevelItemCount() == len(loaded.state.result.groups)
    primero = tree.topLevelItem(0)
    assert primero.childCount() >= 1


def test_selecting_a_duplicate_shows_why(loaded) -> None:
    run_engine(loaded)
    loaded.go_to(4)
    tree = loaded.review_view.tree
    tree.setCurrentItem(tree.topLevelItem(0).child(0))
    assert loaded.review_view.confirm_button.isEnabled()
    salida = loaded.review_view.explanation.toPlainText()
    assert "Por qué se propuso" in salida

    loaded.review_view.technical.setChecked(True)
    assert "señales" in loaded.review_view.explanation.toPlainText()


def test_decisions_are_recorded_and_produce_a_precision(loaded) -> None:
    run_engine(loaded)
    loaded.go_to(4)
    tree = loaded.review_view.tree
    tree.setCurrentItem(tree.topLevelItem(0).child(0))
    loaded.review_view._decide("confirmado")

    assert loaded.state.decision_counts()["confirmado"] == 1
    assert loaded.state.precision_so_far() == 1.0

    loaded.review_view._decide("rechazado")
    assert loaded.state.decision_counts()["confirmado"] == 0
    assert loaded.state.precision_so_far() == 0.0


# ---------------------------------------------------------------------------
# Exportación y piezas sueltas
# ---------------------------------------------------------------------------


def test_export_shows_the_profile_as_yaml(loaded) -> None:
    loaded.go_to(5)
    texto = loaded.export_view.preview.toPlainText()
    assert "meta:" in texto and "fields:" in texto


def test_export_buttons_wait_for_a_result(loaded) -> None:
    loaded.go_to(5)
    assert not loaded.export_view.results_button.isEnabled()
    run_engine(loaded)
    loaded.go_to(5)
    assert loaded.export_view.results_button.isEnabled()


def test_the_histogram_classifies_by_band(app) -> None:
    histogram = ScoreHistogram()
    histogram.set_thresholds(90, 70, 55)
    histogram.set_scores([95.0, 80.0, 60.0, 60.0])
    assert histogram.counts_by_band() == {"duplicado_seguro": 1, "revisar": 1, "dudoso": 2}


def test_every_band_has_a_written_label() -> None:
    """El color nunca carga significado solo."""
    assert set(BAND_COLORS) == set(BAND_LABELS)
    assert all(BAND_LABELS[key] for key in BAND_COLORS)


def test_the_parameter_form_is_built_from_the_catalog(app) -> None:
    """La ventana no conoce ninguna regla: le pregunta al catálogo."""
    from cotejo.core.registry import VETOES

    editor = ParamsEditor(VETOES.get("protected_tokens"), {"column": "d", "tokens": ["6", "8"]})
    assert editor.values() == {"column": "d", "tokens": ["6", "8"]}


def test_a_user_rule_appears_in_the_interface(app, tmp_path) -> None:
    """Una regla propia se ve en la ventana sin tocar código de interfaz."""
    from cotejo.core.registry import VETOES, load_plugins

    plugin = tmp_path / "reglas.py"
    plugin.write_text(
        "from cotejo import veto, VetoResult\n\n"
        "@veto('veto_de_prueba_gui')\n"
        "def veto_de_prueba_gui(left, right, umbral: int = 3):\n"
        "    '''Veto de prueba.'''\n"
        "    return VetoResult(False)\n",
        encoding="utf-8",
    )
    load_plugins([plugin])

    editor = ParamsEditor(VETOES.get("veto_de_prueba_gui"))
    assert [p.name for p in editor.info.params] == ["umbral"]


def test_the_state_starts_empty() -> None:
    state = ProjectState()
    assert not state.has_data and not state.has_result
    assert state.precision_so_far() is None


# ---------------------------------------------------------------------------
# El proyecto guardado
# ---------------------------------------------------------------------------


@pytest.fixture()
def con_proyecto(app, tmp_path):
    """Una ventana con los datos copiados a una carpeta temporal escribible."""
    import shutil

    destino = tmp_path / "retail.csv"
    shutil.copy(EXAMPLES / "retail.csv", destino)
    win = MainWindow()
    win.resize(1200, 760)
    win.load_file(destino)
    yield win
    win.state.close_project()
    win.close()


def test_loading_data_opens_a_project_beside_it(con_proyecto) -> None:
    """Guardar el trabajo no debería ser algo que alguien tenga que recordar."""
    assert con_proyecto.state.store is not None
    assert con_proyecto.state.project_path.name == "retail.cotejo"
    assert con_proyecto.state.project_path.exists()


def test_decisions_survive_reopening_the_file(con_proyecto, app) -> None:
    run_engine(con_proyecto)
    con_proyecto.go_to(4)
    tree = con_proyecto.review_view.tree
    tree.setCurrentItem(tree.topLevelItem(0).child(0))
    con_proyecto.review_view._decide("confirmado")

    ruta = con_proyecto.state.source
    con_proyecto.state.close_project()

    otra = MainWindow()
    otra.load_file(ruta)
    try:
        assert otra.state.historic_counts()["confirmado"] == 1
    finally:
        otra.state.close_project()
        otra.close()


def test_the_run_is_recorded_in_the_project(con_proyecto) -> None:
    run_engine(con_proyecto)
    assert len(con_proyecto.state.store.runs()) == 1
    assert con_proyecto.state.store.profile_history(), "el perfil usado se guarda con la ejecución"


def test_review_can_show_what_the_vetoes_discarded(con_proyecto) -> None:
    """Si no se mira lo descartado, un veto mal calibrado no se descubre nunca."""
    run_engine(con_proyecto)
    con_proyecto.go_to(4)
    review = con_proyecto.review_view

    review.mode.setCurrentIndex(1)
    assert review.showing_rejected
    assert review.tree.topLevelItemCount() >= 1
    assert review.confirm_button.text() == "Sí era duplicado"


def test_deciding_on_a_discarded_pair_records_the_veto(con_proyecto) -> None:
    run_engine(con_proyecto)
    con_proyecto.go_to(4)
    review = con_proyecto.review_view
    review.mode.setCurrentIndex(1)

    item = review.tree.topLevelItem(0).child(0)
    review.tree.setCurrentItem(item)
    review._decide("confirmado")

    guardadas = con_proyecto.state.store.decisions()
    assert any(d.veto for d in guardadas), "hay que saber qué regla descartó el par"


def test_the_improvement_screen_waits_for_enough_evidence(con_proyecto) -> None:
    run_engine(con_proyecto)
    con_proyecto.go_to(5)
    con_proyecto.learn_view.reload()
    assert "Llevas" in con_proyecto.learn_view.threshold_text.text()
    assert not con_proyecto.learn_view.apply_button.isEnabled()


def test_the_improvement_screen_suggests_a_cut_once_there_is_evidence(con_proyecto) -> None:
    from cotejo.core.tuning import MIN_DECISIONS

    run_engine(con_proyecto)
    result = con_proyecto.state.result

    # Se simula una revisión coherente: lo de puntaje alto es duplicado, lo bajo no.
    for pair in result.pairs[: MIN_DECISIONS + 8]:
        veredicto = "confirmado" if pair.score >= 90 else "rechazado"
        con_proyecto.state.decide(pair.left, pair.right, veredicto)

    con_proyecto.go_to(5)
    con_proyecto.learn_view.reload()
    sugerencia = con_proyecto.state.threshold_suggestion()
    assert sugerencia.enough_evidence
    assert sugerencia.suggested is not None


def test_applying_the_suggested_cut_keeps_the_profile_valid(con_proyecto) -> None:
    from cotejo.core.tuning import MIN_DECISIONS

    run_engine(con_proyecto)
    for pair in con_proyecto.state.result.pairs[: MIN_DECISIONS + 8]:
        con_proyecto.state.decide(
            pair.left, pair.right, "confirmado" if pair.score >= 90 else "rechazado"
        )
    con_proyecto.go_to(5)
    con_proyecto.learn_view.reload()

    if con_proyecto.learn_view.apply_button.isEnabled():
        con_proyecto.learn_view.apply_threshold()
        con_proyecto.state.profile.validate_rules()


def test_without_a_project_the_session_still_works(app, tmp_path) -> None:
    """Una carpeta de solo lectura no debería impedir trabajar, solo guardar."""
    from cotejo.gui.state import ProjectState

    state = ProjectState()
    assert state.store is None
    assert state.historic_counts() == {"confirmado": 0, "rechazado": 0}
    assert state.labelled_pairs() == []
    assert state.rule_diagnosis() == []


# ---------------------------------------------------------------------------
# Los tres modos
# ---------------------------------------------------------------------------


@pytest.fixture()
def buscando(window, tmp_path):
    """La ventana con dos archivos cargados y el modo de búsqueda elegido."""
    import csv
    import shutil

    from cotejo.io import read_table

    catalogo = tmp_path / "catalogo.csv"
    shutil.copy(EXAMPLES / "abarrotes.csv", catalogo)

    consultas = tmp_path / "consultas.csv"
    columnas = "id,referencia,descripcion,marca,presentacion,existencia,alta,tienda".split(",")
    with consultas.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, columnas)
        writer.writeheader()
        writer.writerow(
            {
                "id": "C1",
                "referencia": "REF1001",
                "descripcion": "JUGO DEL VALLE NARANJA",
                "marca": "DEL VALLE",
                "presentacion": "355 ml",
                "existencia": "9",
                "alta": "2025-01-02",
                "tienda": "Sur",
            }
        )
        writer.writerow(
            {
                "id": "C2",
                "referencia": "REF-9999",
                "descripcion": "Cafe soluble Legal 200 g",
                "marca": "Legal",
                "presentacion": "200 g",
                "existencia": "7",
                "alta": "2025-01-04",
                "tienda": "Sur",
            }
        )

    window.load_file(consultas)
    window.data_view.mode_box.setCurrentIndex(2)  # buscar en un catálogo
    window.state.set_catalog(read_table(catalogo), catalogo)
    QApplication.processEvents()
    yield window
    window.state.close_project()


def test_choosing_a_mode_asks_for_the_second_file(window, tmp_path) -> None:
    import shutil

    destino = tmp_path / "abarrotes.csv"
    shutil.copy(EXAMPLES / "abarrotes.csv", destino)
    window.load_file(destino)

    assert window.state.ready_to_run
    window.data_view.mode_box.setCurrentIndex(1)  # cruzar dos archivos
    assert window.state.needs_catalog
    assert window.data_view.catalog_row.isVisibleTo(window.data_view)
    # Se puede seguir preparando el perfil; lo que falta es ejecutar.
    assert window.state.has_data
    assert not window.state.ready_to_run


def test_searching_from_the_window_answers_every_query(buscando) -> None:
    run_engine(buscando)
    result = buscando.state.result
    assert result.mode == "search"
    assert len(result.queries) == 2
    assert len(result.not_found()) == 1


def test_review_shows_one_branch_per_query(buscando) -> None:
    run_engine(buscando)
    buscando.go_to(4)
    QApplication.processEvents()
    arbol = buscando.review_view.tree
    assert arbol.topLevelItemCount() == 2
    encontrada, vacia = arbol.topLevelItem(0), arbol.topLevelItem(1)
    assert encontrada.childCount() >= 1
    assert vacia.childCount() == 0
    assert vacia.text(1) == "ninguno"
    assert buscando.review_view.confirm_button.text() == "Es el mismo"


def test_a_decision_on_a_match_is_remembered(buscando) -> None:
    run_engine(buscando)
    buscando.go_to(4)
    QApplication.processEvents()
    arbol = buscando.review_view.tree
    candidato = arbol.topLevelItem(0).child(0)
    arbol.setCurrentItem(candidato)
    buscando.review_view._decide("confirmado")
    _, consulta, otro = candidato.data(0, Qt.UserRole)
    assert buscando.state.verdict_of(consulta, otro) == "confirmado"


# ---------------------------------------------------------------------------
# La caché del proyecto
# ---------------------------------------------------------------------------


def test_the_second_run_reuses_the_normalised_records(loaded) -> None:
    """La primera ejecución paga el trabajo; la segunda lo encuentra hecho."""
    run_engine(loaded)
    assert loaded.state.cache_hits["principal"] is False
    assert loaded.state.store.caches(), "la primera ejecución debería dejar la caché"

    run_engine(loaded)
    assert loaded.state.cache_hits["principal"] is True
    assert "reaprovechados" in loaded.run_view.phase.text()


def test_the_result_is_the_same_with_and_without_cache(loaded) -> None:
    run_engine(loaded)
    primero = [(p.left, p.right, round(p.score, 6)) for p in loaded.state.result.pairs]
    run_engine(loaded)
    segundo = [(p.left, p.right, round(p.score, 6)) for p in loaded.state.result.pairs]
    assert segundo == primero


def test_touching_the_normalisation_invalidates_the_cache(loaded) -> None:
    from cotejo.core.profile import RuleSpec

    run_engine(loaded)
    campo = loaded.state.profile.fields[1]
    campo.normalize = list(campo.normalize or []) + [RuleSpec(rule="strip_accents")]
    loaded.state.touch_profile()

    run_engine(loaded)
    assert loaded.state.cache_hits["principal"] is False


def test_the_cache_report_does_not_lie_after_changing_mode(buscando, tmp_path) -> None:
    """Un acierto de un modo anterior no puede anunciarse en la ejecución de ahora."""
    run_engine(buscando)
    run_engine(buscando)                       # ahora sí acierta en los dos lados
    assert all(buscando.state.cache_hits.values())

    buscando.data_view.mode_box.setCurrentIndex(0)   # volver a buscar duplicados
    QApplication.processEvents()
    campo = buscando.state.profile.fields[1]
    from cotejo.core.profile import RuleSpec

    campo.normalize = list(campo.normalize or []) + [RuleSpec(rule="strip_accents")]
    buscando.state.touch_profile()

    run_engine(buscando)
    assert buscando.state.cache_hits == {"principal": False}
    assert "reaprovechados" not in buscando.run_view.phase.text()


def test_what_came_from_the_cache_is_not_written_again(loaded) -> None:
    run_engine(loaded)
    primera = loaded.state.store.caches()[0].saved_at
    marca = loaded.state.store.caches()[0].fingerprint

    run_engine(loaded)
    despues = loaded.state.store.caches()[0]
    assert despues.fingerprint == marca
    assert despues.saved_at == primera
