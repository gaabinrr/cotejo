"""Registros normalizados guardados en el proyecto.

Normalizar un catálogo grande cuesta tiempo, y ese trabajo se repite entero
cada vez que se vuelve a abrir el archivo aunque no haya cambiado nada. Esta
caché lo evita: guarda los registros ya preparados dentro del ``.cotejo`` y los
devuelve tal cual si —y solo si— siguen valiendo.

**Cuándo siguen valiendo.** La caché está atada a una *huella* que se calcula
sobre las dos únicas cosas que pueden invalidarla:

* la parte del perfil que interviene en preparar registros —los campos, su
  normalización, sus extractores y el **contenido** de los archivos de reglas
  propias—, no el perfil entero: cambiar un umbral no debería tirar el trabajo
  hecho;
* el contenido del archivo de datos, byte a byte.

Si algo de eso cambia, la huella cambia y la caché sencillamente no se
encuentra. Nunca se devuelve un registro que no corresponda a los datos que hay
delante: es preferible rehacer el trabajo a contestar con algo viejo.

**El resumen de los datos se toma al leerlos**, no después. Es la diferencia
entre una caché correcta y una que miente: si alguien edita el archivo mientras
la ventana está abierta, lo que hay en memoria es lo de antes, y guardarlo bajo
la huella del archivo de ahora haría que mañana se sirviera como bueno. Por eso
:func:`data_digest` se llama justo después de leer y su resultado se conserva.

**Qué se guarda.** Solo lo que cuesta calcular: la clave, los valores
normalizados y los rasgos extraídos. Los valores originales no se guardan
—vienen del archivo, que ya está abierto—, y así la caché ni engorda el
proyecto ni puede contradecir a los datos.
"""

from __future__ import annotations

import hashlib
import json
import zlib
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..core.model import Record
from ..core.prepare import RecordBuilder
from ..core.profile import Profile
from .project import ProjectStore

__all__ = ["RecordCache", "CACHE_FORMAT", "data_digest", "fingerprint_of"]

#: Formato del contenido guardado. Entra en la huella: si cambia lo que se
#: guarda, las cachés viejas dejan de encontrarse en lugar de malinterpretarse.
CACHE_FORMAT = 1


def data_digest(
    path: Path | str | None = None,
    rows: Sequence[Mapping[str, Any]] | None = None,
) -> str:
    """Resumen de unos datos. **Se calcula al leerlos, no más tarde.**

    Con ``path`` se resume el archivo tal cual está en disco, que es lo barato
    y lo exacto. ``rows`` es la salida para los datos que no vienen de un
    archivo —una consulta escrita a mano, por ejemplo— y para cuando el archivo
    ya no está donde estaba.
    """
    hasher = hashlib.sha256()
    if path is not None:
        archivo = Path(path)
        hasher.update(f"file={archivo.name}\n".encode())
        with archivo.open("rb") as handle:
            for bloque in iter(lambda: handle.read(1 << 20), b""):
                hasher.update(bloque)
    elif rows is not None:
        hasher.update(f"rows={len(rows)}\n".encode())
        for row in rows:
            hasher.update(
                json.dumps(row, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
            )
            hasher.update(b"\n")
    else:  # pragma: no cover - error de programación, no de uso
        raise ValueError("Hace falta un archivo o unas filas para calcular el resumen.")
    return hasher.hexdigest()


def fingerprint_of(
    profile: Profile,
    *,
    path: Path | str | None = None,
    rows: Sequence[Mapping[str, Any]] | None = None,
    digest: str | None = None,
) -> str:
    """La huella de un juego de datos preparado con un perfil.

    ``digest`` es el resumen que se tomó al leer los datos; es la forma
    recomendada de llamarla, porque el perfil cambia durante la sesión y los
    datos no. ``path`` y ``rows`` son atajos que calculan el resumen aquí
    mismo, útiles fuera de una ventana abierta.

    El origen (consulta o catálogo) no entra en la huella a propósito: lo
    guardado es idéntico y se etiqueta al leerlo, así el mismo archivo usado
    hoy como catálogo y mañana como consulta aprovecha el mismo trabajo.
    """
    resumen = digest if digest is not None else data_digest(path=path, rows=rows)
    hasher = hashlib.sha256()
    hasher.update(f"cotejo-cache-{CACHE_FORMAT}\n".encode())
    hasher.update(_profile_part(profile).encode("utf-8"))
    hasher.update(f"data={resumen}\n".encode())
    return hasher.hexdigest()


def _profile_part(profile: Profile) -> str:
    """Lo del perfil que de verdad cambia un registro preparado.

    Deliberadamente **no** entra el perfil entero. Los umbrales, el
    agrupamiento o los vetos no tocan la normalización, y si entraran aquí,
    mover un umbral —que es justo lo que uno hace todo el rato al calibrar—
    tiraría a la basura el trabajo de normalizar el catálogo.
    """
    campos = [f.model_dump(mode="json", exclude_defaults=True) for f in profile.fields]
    return json.dumps(
        {"fields": campos, "plugins": [_plugin_part(p) for p in profile.plugins]},
        ensure_ascii=False,
        sort_keys=True,
    )


def _plugin_part(ruta: str) -> str:
    """Un archivo de reglas propias, resumido por su contenido.

    Por el nombre no vale: editar la regla cambia lo que sale de normalizar sin
    cambiar la ruta, y dos ``reglas.py`` de carpetas distintas no son el mismo
    archivo. Si no se puede leer —ya no está, o es un módulo instalado—, queda
    su nombre, que es todo lo que hay.
    """
    archivo = Path(ruta)
    try:
        return f"{archivo.name}:{hashlib.sha256(archivo.read_bytes()).hexdigest()}"
    except OSError:
        return ruta


class RecordCache:
    """La caché de registros de un proyecto.

    No decide nada por su cuenta: quien la usa pregunta si hay algo válido y,
    si no lo hay, prepara los registros como siempre y los deja guardados.
    """

    def __init__(self, store: ProjectStore | None) -> None:
        self.store = store

    @property
    def available(self) -> bool:
        """Sin proyecto no hay dónde guardar; todo lo demás sigue funcionando."""
        return self.store is not None

    # -- leer ---------------------------------------------------------------

    def load(
        self,
        fingerprint: str,
        rows: Sequence[Mapping[str, Any]],
        builder: RecordBuilder,
        source: str = "",
    ) -> list[Record] | None:
        """Los registros guardados bajo esa huella, o ``None`` si no sirven.

        Los valores originales se vuelven a tomar de las filas que se pasan:
        la caché guarda lo caro de calcular, no una copia de los datos.
        """
        if self.store is None:
            return None
        payload = self.store.load_records(fingerprint)
        if payload is None:
            return None
        try:
            datos = json.loads(zlib.decompress(payload).decode("utf-8"))
        except (zlib.error, UnicodeDecodeError, json.JSONDecodeError):
            # Un archivo corrupto no debería impedir trabajar: se ignora la
            # caché y se rehace el trabajo, que es lo que habría pasado sin ella.
            return None

        guardados = datos.get("records", [])
        if datos.get("format") != CACHE_FORMAT or len(guardados) != len(rows):
            return None

        columnas = [plan.column for plan in builder.plans]
        return [
            Record(
                key=item["key"],
                raw={column: row.get(column) for column in columnas},
                normalized=item["normalized"],
                features=item.get("features", {}),
                source=source,
            )
            for item, row in zip(guardados, rows)
        ]

    # -- escribir -----------------------------------------------------------

    def save(self, fingerprint: str, records: Sequence[Record]) -> bool:
        """Guarda los registros. Devuelve si de verdad se guardó algo."""
        if self.store is None or not records:
            return False
        datos = {
            "format": CACHE_FORMAT,
            "records": [
                {
                    "key": record.key,
                    "normalized": record.normalized,
                    "features": record.features,
                }
                for record in records
            ],
        }
        # ``default=str`` es la red de seguridad para un rasgo de una regla
        # propia que no sea de un tipo que JSON entienda. Los rasgos deberían
        # ser listas, números o texto; lo que no lo sea vuelve como texto.
        crudo = json.dumps(datos, ensure_ascii=False, default=str).encode("utf-8")
        try:
            self.store.save_records(fingerprint, zlib.compress(crudo, 6), len(records))
        except Exception:  # noqa: BLE001 - disco lleno, permisos, archivo bloqueado
            # Guardar la caché es una comodidad, no parte del resultado. Si
            # falla, la sesión continúa exactamente igual, solo más lenta.
            return False
        return True

    def forget(self) -> int:
        return self.store.forget_caches() if self.store is not None else 0
