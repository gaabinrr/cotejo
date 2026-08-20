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
from cotejo.io.cache import CACHE_FORMAT, RecordCache, data_digest, fingerprint_of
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


# ---------------------------------------------------------------------------
# Lo que no puede pasar
# ---------------------------------------------------------------------------


def test_the_digest_is_taken_when_the_data_is_read(perfil, datos, proyecto) -> None:
    """Editar el archivo con el programa abierto no puede envenenar la caché.

    Lo que hay en memoria es lo de antes; guardarlo bajo la huella del archivo
    de ahora haría que mañana se sirviera como bueno.
    """
    tabla = read_table(datos)
    resumen = data_digest(path=datos)          # se toma al leer, no después

    datos.write_text(
        datos.read_text(encoding="utf-8").replace("Jugo del Valle Naranja,", "Refresco Cola,", 1),
        encoding="utf-8",
    )

    cache = RecordCache(proyecto)
    cache.save(fingerprint_of(perfil, digest=resumen), _preparados(perfil, tabla))

    # Quien vuelva a abrir el archivo editado calcula otro resumen y no
    # encuentra nada: rehacer el trabajo es lo correcto.
    nueva = fingerprint_of(perfil, digest=data_digest(path=datos))
    assert cache.load(nueva, read_table(datos).rows, RecordBuilder(perfil)) is None


def test_editing_a_rule_of_your_own_invalidates_it(perfil, datos, tmp_path) -> None:
    """Por el nombre del archivo no vale: lo que cambia el resultado es su contenido."""
    reglas = tmp_path / "reglas_propias.py"
    reglas.write_text("# primera versión\n", encoding="utf-8")
    con_reglas = perfil.model_copy(update={"plugins": [str(reglas)]})
    antes = fingerprint_of(con_reglas, path=datos)

    reglas.write_text("# segunda versión, otra normalización\n", encoding="utf-8")
    assert fingerprint_of(con_reglas, path=datos) != antes


def test_the_engine_refuses_records_from_another_file(perfil, datos) -> None:
    """Unos registros de otro archivo darían un resultado normal y falso."""
    from cotejo.errors import RunError

    tabla = read_table(datos)
    with pytest.raises(RunError, match="No son los mismos datos"):
        Engine(perfil).run(tabla.rows, prepared=_preparados(perfil, tabla)[:3])


def test_the_engine_labels_the_side_of_prepared_records(perfil, datos) -> None:
    """Al cruzar dos archivos, quien pone el origen es el motor."""
    tabla = read_table(datos)
    cruzado = perfil.model_copy(update={"mode": "search"})
    consultas = tabla.rows[:2]

    resultado = Engine(cruzado).run(
        consultas,
        tabla.rows,
        prepared=list(RecordBuilder(perfil).build_many(consultas)),
        prepared_other=_preparados(perfil, tabla),
    )
    assert resultado.records[0].uid.startswith("consulta:")
    assert resultado.catalog[0].uid.startswith("catalogo:")
    assert len(resultado.by_key) == len(consultas) + len(tabla.rows)


def test_the_newest_cache_is_the_one_that_survives(perfil, datos, proyecto) -> None:
    """Aunque se guarden varias en el mismo segundo, la última es la que queda."""
    tabla = read_table(datos)
    registros = _preparados(perfil, tabla)
    cache = RecordCache(proyecto)
    for nombre in ("aaa", "bbb", "ccc"):
        cache.save(nombre, registros)

    guardadas = [c.fingerprint for c in proyecto.caches()]
    assert guardadas[0] == "ccc"
    assert len(guardadas) == ProjectStore.MAX_CACHES


def test_the_two_version_numbers_agree() -> None:
    """El del paquete y el del código son dos literales y se olvidan por separado."""
    import re

    import cotejo

    raiz = Path(__file__).resolve().parents[1]
    pyproject = raiz / "pyproject.toml"
    if not pyproject.exists():  # pragma: no cover - instalado sin las fuentes
        pytest.skip("no hay pyproject.toml al lado")
    declarada = re.search(
        r'^version = "([^"]+)"', pyproject.read_text(encoding="utf-8"), re.M
    ).group(1)
    assert declarada == cotejo.__version__
