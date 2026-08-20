"""El proyecto guardado en disco."""

from __future__ import annotations

import pytest

from cotejo.core.engine import Engine
from cotejo.core.profile import load_profile
from cotejo.io import read_table
from cotejo.io.project import SCHEMA_VERSION, ProjectStore
from cotejo.profiles import path_of

from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture()
def store(tmp_path):
    with ProjectStore(tmp_path / "prueba.cotejo") as s:
        yield s


def test_sqlite_comes_with_python() -> None:
    """No hay nada que instalar: el motor viene dentro del intérprete."""
    import sqlite3

    assert sqlite3.sqlite_version_info >= (3, 24), "hace falta SQLite con soporte de UPSERT"


def test_a_new_project_records_its_schema_version(store) -> None:
    assert store.meta("schema_version") == str(SCHEMA_VERSION)
    assert store.meta("created_at")


def test_a_project_from_the_future_refuses_to_open(tmp_path) -> None:
    """Mejor negarse que leer mal un archivo escrito por una versión posterior."""
    ruta = tmp_path / "futuro.cotejo"
    with ProjectStore(ruta) as s:
        s.set_meta("schema_version", str(SCHEMA_VERSION + 1))
    with pytest.raises(ValueError, match="más nueva"):
        ProjectStore(ruta)


def test_profiles_are_kept_as_history_not_overwritten(store) -> None:
    """Poder volver atrás importa justo cuando un ajuste empeoró las cosas."""
    profile = load_profile(path_of("retail_inventory"))
    store.save_profile(profile)
    profile.thresholds.minimum_report = 42
    store.save_profile(profile)

    assert len(store.profile_history()) == 2
    assert store.last_profile().thresholds.minimum_report == 42


def test_decisions_survive_closing_the_file(tmp_path) -> None:
    ruta = tmp_path / "prueba.cotejo"
    with ProjectStore(ruta) as s:
        s.record_decision("1", "2", "confirmado")
        s.record_decision("3", "4", "rechazado")

    with ProjectStore(ruta) as s:
        assert s.counts() == {"confirmado": 1, "rechazado": 1}
        assert s.precision() == 0.5


def test_a_pair_is_the_same_pair_in_either_order(store) -> None:
    """Sin esto, decidir sobre (a,b) y sobre (b,a) daría dos registros que se contradicen."""
    store.record_decision("b", "a", "confirmado")
    store.record_decision("a", "b", "rechazado")

    assert len(store.decisions()) == 1
    assert store.verdict_of("a", "b") == "rechazado"
    assert store.verdict_of("b", "a") == "rechazado"


def test_a_decision_can_be_taken_back(store) -> None:
    store.record_decision("1", "2", "confirmado")
    store.forget_decision("2", "1")
    assert store.verdict_of("1", "2") == "pendiente"


def test_what_the_system_said_is_stored_next_to_what_the_person_said(store) -> None:
    """Sin eso no se puede preguntar después en qué se equivoca cada regla."""
    profile = load_profile(path_of("retail_inventory"))
    result = Engine(profile).run(read_table(EXAMPLES / "retail.csv"))
    pair = result.pairs[0]

    store.record_decision(pair.left, pair.right, "confirmado", pair=pair)
    guardada = store.decisions()[0]

    assert guardada.score == pytest.approx(pair.score)
    assert guardada.signals, "las señales activas son lo que permite diagnosticar"
    assert guardada.veto == ""


def test_a_vetoed_pair_records_which_rule_stopped_it(store) -> None:
    profile = load_profile(path_of("retail_inventory"))
    result = Engine(profile).run(read_table(EXAMPLES / "retail.csv"))
    assert result.rejected, "el motor debe conservar ejemplos de lo que descartó"

    pair = result.rejected[0]
    store.record_decision(pair.left, pair.right, "confirmado", pair=pair)
    guardada = store.decisions()[0]
    assert guardada.veto == pair.explanation.veto_applied.rule


def test_runs_are_recorded_with_their_statistics(store) -> None:
    profile_id = store.save_profile(load_profile(path_of("retail_inventory")))
    store.add_run(profile_id, 120, 30, 8, 1.25, {"vetoed": {"measure_differs": 4}})

    runs = store.runs()
    assert len(runs) == 1
    assert runs[0].n_records == 120
    assert runs[0].stats["vetoed"]["measure_differs"] == 4


def test_precision_is_none_before_anything_is_reviewed(store) -> None:
    assert store.precision() is None


def test_the_summary_is_readable(store) -> None:
    store.record_decision("1", "2", "confirmado")
    texto = "\n".join(store.summary())
    assert "decisiones" in texto and "aciertos" in texto
