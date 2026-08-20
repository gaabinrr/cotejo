"""Ejemplo de reglas propias.

Así se adapta Cotejo a un dominio nuevo sin bifurcar el paquete: se escribe un
archivo como este y se declara en el perfil::

    plugins: [reglas_propias.py]

Las reglas quedan registradas en el mismo catálogo que las incluidas, y la
interfaz gráfica las muestra con su documentación y sus parámetros.
"""

from __future__ import annotations

import re

from cotejo import VetoResult, extractor, normalizer, veto


@normalizer("normalizar_talla")
def normalizar_talla(value: str) -> str:
    """Unifica las formas de escribir una talla de ropa.

    ``CH``, ``Ch``, ``chica`` y ``S`` acaban todas en ``S``.
    """
    equivalencias = {
        "EXTRA CHICA": "XS", "XCH": "XS", "XS": "XS",
        "CHICA": "S", "CH": "S", "S": "S",
        "MEDIANA": "M", "MED": "M", "M": "M",
        "GRANDE": "L", "G": "L", "L": "L",
        "EXTRA GRANDE": "XL", "XG": "XL", "XL": "XL",
    }
    clave = value.strip().upper()
    return equivalencias.get(clave, clave)


@extractor("codigo_lote")
def codigo_lote(value: str, prefijo: str = "LOTE") -> list[str]:
    """Extrae los códigos de lote con el formato de la casa: LOTE AB1234."""
    patron = rf"{re.escape(prefijo)}\s*([A-Z]{{2}}\d{{4}})"
    return re.findall(patron, value.upper())


@veto("talla_diferente")
def talla_diferente(left, right, column: str = "talla") -> VetoResult:
    """Descarta el par cuando ambos registros traen talla y no coinciden.

    Dos prendas idénticas en distinta talla son artículos distintos, por más
    que su descripción y su código de referencia sean los mismos.
    """
    a, b = left.norm(column), right.norm(column)
    if a and b and a != b:
        return VetoResult(True, f"talla {a} distinta de {b}", rule="talla_diferente")
    return VetoResult(False, rule="talla_diferente")
