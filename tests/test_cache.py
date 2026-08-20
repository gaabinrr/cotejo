"""La caché de registros normalizados.

Lo que se guarda tiene que ser indistinguible de rehacer el trabajo, y tiene
que dejar de encontrarse en cuanto algo cambie. Un resultado viejo servido como
nuevo sería peor que no tener caché.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from cotejo.core.engine import Engine
from cotejo.core.prepare import RecordBuilder
from cotejo.core.profile import load_profile
from cotejo.io import read_table
from cotejo.io.cache import CACHE_FORMAT, RecordCache, fingerprint_of
from cotejo.io.project import ProjectStore
from cotejo.profiles import path_of

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture()
def datos(tmp_path):
    destino = tmp_path / "abarrotes.csv"
    shutil.copy(EXAMPLES / "abarrotes.csv", destino)
    return destino


@pytest.fixture()
def perfil():
    return load_profile(path_of("retail_inventory"))


@pytest.fixture()
def proyecto(tmp_path):
    with ProjectStore(tmp_path / "prueba.cotejo") as store:
        yield store


def _preparados(perfil, tabla):
    return list(RecordBuilder(perfil).build_many(tabla.rows))


# ---------------------------------------------------------------------------
# Ida y vuelta
# ---------------------------------------------------------------------------


def test_what_comes_back_is_what_went_in(perfil, datos, proyecto) -> None:
    tabla = read_table(datos)
    originales = _preparados(perfil, tabla)
    cache = RecordCache(proyecto)
    huella = fingerprint_of(perfil, path=datos)

    assert cache.save(huella, originales)
    recuperados = cache.load(huella, tabla.rows, RecordBuilder(perfil))

    assert recuperados is not None
    assert len(recuperados) == len(originales)
    for antes, despues in zip(originales, recuperados):
        assert despues.key == antes.key
        assert despues.normalized == antes.normalized
        assert despues.features == antes.features
        assert despues.raw == antes.raw


def test_the_original_values_come_from_the_file_not_from_the_cache(
    perfil, datos, proyecto
) -> None:
    """La caché guarda lo caro de calcular, no una copia de los datos."""
    tabla = read_table(datos)
    cache = RecordCache(proyecto)
    huella = fingerprint_of(perfil, path=datos)
    cache.save(huella, _preparados(perfil, tabla))

    guardado = proyecto.load_records(huella)
    assert guardado is not None
    import json
    import zlib

    contenido = json.loads(zlib.decompress(guardado).decode("utf-8"))
    assert contenido["format"] == CACHE_FORMAT
    assert set(contenido["records"][0]) == {"key", "normalized", "features"}


def test_the_source_is_applied_when_reading(perfil, datos, proyecto) -> None:
    """El mismo archivo sirve de catálogo o de consulta sin guardarlo dos veces."""
    tabla = read_table(datos)
    cache = RecordCache(proyecto)
    huella = fingerprint_of(perfil, path=datos)
    cache.save(huella, _preparados(perfil, tabla))

    como_catalogo = cache.load(huella, tabla.rows, RecordBuilder(perfil), source="catalogo")
    assert como_catalogo[0].uid == "catalogo:1"
    assert len(proyecto.caches()) == 1


# ---------------------------------------------------------------------------
# Cuándo deja de valer
# ---------------------------------------------------------------------------


def test_changing_the_data_invalidates_it(perfil, datos, proyecto) -> None:
    tabla = read_table(datos)
    cache = RecordCache(proyecto)
    huella = fingerprint_of(perfil, path=datos)
    cache.save(huella, _preparados(perfil, tabla))

    datos.write_text(datos.read_text(encoding="utf-8") + "8,REF-1004,Nuevo,Marca,1 L,1,2025-01-01,Centro\n", encoding="utf-8")
    assert fingerprint_of(perfil, path=datos) != huella


def test_changing_the_normalization_invalidates_it(perfil, datos) -> None:
    huella = fingerprint_of(perfil, path=datos)
    from cotejo.core.profile import RuleSpec

    otro = perfil.model_copy(deep=True)
    campo = otro.fields[1]
    campo.normalize = list(campo.normalize or []) + [RuleSpec(rule="strip_accents")]
    assert fingerprint_of(otro, path=datos) != huella


def test_changing_a_threshold_does_not(perfil, datos) -> None:
    """Mover un umbral es lo que uno hace todo el rato al calibrar.

    Si eso tirara la normalización guardada, la caché estorbaría justo cuando
    más se trabaja."""
    huella = fingerprint_of(perfil, path=datos)
    otro = perfil.model_copy(
        update={"thresholds": perfil.thresholds.model_copy(update={"review": 42.0})}
    )
    assert fingerprint_of(otro, path=datos) == huella


def test_a_shorter_file_is_never_reused(perfil, datos, proyecto) -> None:
    """Aunque la huella coincidiera, el número de filas se comprueba igual."""
    tabla = read_table(datos)
    cache = RecordCache(proyecto)
    huella = fingerprint_of(perfil, path=datos)
    cache.save(huella, _preparados(perfil, tabla))
    assert cache.load(huella, tabla.rows[:3], RecordBuilder(perfil)) is None


def test_a_corrupt_cache_is_ignored_not_fatal(perfil, datos, proyecto) -> None:
    huella = fingerprint_of(perfil, path=datos)
    proyecto.save_records(huella, b"esto no es zlib", 7)
    tabla = read_table(datos)
    assert RecordCache(proyecto).load(huella, tabla.rows, RecordBuilder(perfil)) is None


def test_without_a_project_everything_still_works(perfil, datos) -> None:
    cache = RecordCache(None)
    tabla = read_table(datos)
    assert not cache.available
    assert not cache.save("x", _preparados(perfil, tabla))
    assert cache.load("x", tabla.rows, RecordBuilder(perfil)) is None
    assert cache.forget() == 0


# ---------------------------------------------------------------------------
# Cuántas se guardan
# ---------------------------------------------------------------------------


def test_only_the_last_caches_are_kept(perfil, datos, proyecto) -> None:
    """Dos archivos a la vez sí; un historial infinito, no."""
    tabla = read_table(datos)
    registros = _preparados(perfil, tabla)
    cache = RecordCache(proyecto)
    for i in range(ProjectStore.MAX_CACHES + 2):
        cache.save(f"huella-{i}", registros)
    assert len(proyecto.caches()) == ProjectStore.MAX_CACHES


def test_forgetting_leaves_the_decisions_alone(perfil, datos, proyecto) -> None:
    tabla = read_table(datos)
    cache = RecordCache(proyecto)
    cache.save("h", _preparados(perfil, tabla))
    proyecto.record_decision("1", "2", "confirmado")

    assert cache.forget() == 1
    assert proyecto.caches() == []
    assert len(proyecto.decisions()) == 1


# ---------------------------------------------------------------------------
# El motor
# ---------------------------------------------------------------------------


def test_the_engine_accepts_prepared_records(perfil, datos) -> None:
    """Con registros dados, el resultado es el mismo que preparándolos."""
    tabla = read_table(datos)
    normal = Engine(perfil).run(tabla.rows)
    con_cache = Engine(perfil).run(tabla.rows, prepared=_preparados(perfil, tabla))

    assert [(p.left, p.right, p.score) for p in con_cache.pairs] == [
        (p.left, p.right, p.score) for p in normal.pairs
    ]
    assert [g.canonical for g in con_cache.groups] == [g.canonical for g in normal.groups]


def test_a_project_from_an_older_version_still_opens(tmp_path) -> None:
    """Un .cotejo de la versión anterior se pone al día sin perder nada."""
    ruta = tmp_path / "viejo.cotejo"
    with ProjectStore(ruta) as store:
        store.record_decision("1", "2", "confirmado", note="de antes")
        store.set_meta("schema_version", "1")

    with ProjectStore(ruta) as store:
        assert store.meta("schema_version") == "2"
        assert store.decisions()[0].note == "de antes"
        assert store.caches() == []
