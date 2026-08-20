"""Generadores de catálogos sintéticos con duplicados sembrados.

Sirven para tres cosas: probar el rendimiento con volúmenes realistas, tener
archivos de demostración que no contengan datos de nadie, y —la más útil—
**saber la respuesta de antemano**. Cada generador devuelve, junto a las filas,
la lista de los duplicados que sembró y de las trampas que puso.

Con esa verdad se puede medir de verdad: cuántos duplicados encontró el sistema
y cuántas parejas juntó que no debía. Deja de ser "creo que funciona bien" y
pasa a ser un número.

Viven dentro del paquete y no en `tools/` a propósito: las pruebas los usan, y
un archivo de datos que solo existe en un script no se puede importar.
"""

from __future__ import annotations

from .generator import (
    DOMAINS,
    Sample,
    SeededPair,
    generate,
    generate_bibliography,
    generate_contacts,
    generate_industrial,
    generate_retail,
)
from .io import read_truth, write_sample

__all__ = [
    "Sample",
    "SeededPair",
    "DOMAINS",
    "generate",
    "generate_retail",
    "generate_industrial",
    "generate_contacts",
    "generate_bibliography",
    "write_sample",
    "read_truth",
]
