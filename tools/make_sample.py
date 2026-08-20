"""Regenera los archivos de ejemplo del repositorio.

Los cuatro dominios, con sus duplicados y sus trampas sembradas, y la verdad
de cada uno al lado. Son pequeños a propósito: se leen de un vistazo y se
pueden versionar sin engordar el repositorio.

    python tools/make_sample.py

Para generar un catálogo grande con el que probar rendimiento, la vía es el
comando de la aplicación::

    cotejo sample retail -n 20000 -o catalogo.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cotejo.samples import DOMAINS, generate  # noqa: E402
from cotejo.samples.io import write_sample  # noqa: E402

#: Cuántas filas lleva cada archivo de ejemplo del repositorio.
EXAMPLE_ROWS = 120

EXAMPLES = ROOT / "examples"


def main() -> int:
    EXAMPLES.mkdir(exist_ok=True)
    for domain in sorted(DOMAINS):
        sample = generate(domain, EXAMPLE_ROWS)
        destino = EXAMPLES / f"{domain}.csv"
        verdad = EXAMPLES / f"{domain}_verdad.csv"
        write_sample(sample, destino, truth_path=verdad)
        print(f"  {destino.relative_to(ROOT)}  ·  {sample.describe()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
