"""Punto de entrada del ejecutable.

PyInstaller necesita un archivo que ejecutar, no un módulo. Este es ese
archivo, y no hace nada más que arrancar la ventana: toda la lógica sigue
viviendo en el paquete, que es lo que se instala con pip.

Se importa el paquete completo a propósito. Los submódulos de reglas se
registran al importarse, y en un ejecutable congelado nadie va a descubrirlos
por su cuenta.
"""

from __future__ import annotations

import multiprocessing
import sys

import cotejo  # noqa: F401  (registra el catálogo de reglas)
from cotejo.gui.app import main

def self_check() -> int:
    """Comprueba que el ejecutable se llevó todo lo que necesita.

    Es lo que corre la integración continua después de construirlo: abrir una
    ventana no se puede en una máquina sin pantalla, pero sí se puede exigir
    que el paquete esté entero. Sin esto, un ejecutable al que le falten los
    perfiles se descubre en la máquina de quien lo descargó.
    """
    from cotejo.core.registry import catalog
    from cotejo.doctor import run_checks
    from cotejo.profiles import available

    perfiles = available()
    reglas = {familia: len(lista) for familia, lista in catalog().items()}
    print(f"cotejo {cotejo.__version__}")
    print(f"perfiles incluidos: {', '.join(perfiles) or 'ninguno'}")
    print(f"reglas registradas: {reglas}")

    faltan = [c.name for c in run_checks() if not c.ok]
    print("del entorno falta: " + (", ".join(faltan) if faltan else "nada"))

    # Quien descarga el ejecutable es justo quien no puede instalar un extra
    # después. Si aquí falta algo, tiene que fallar la construcción, no la
    # máquina de quien lo descargó.
    if not perfiles or not all(reglas.values()) or faltan:
        print("FALTA ALGO: este ejecutable saldría incompleto.")
        return 1
    return 0


if __name__ == "__main__":
    # En Windows, sin esto, cualquier proceso hijo volvería a abrir la ventana.
    multiprocessing.freeze_support()
    if "--comprobar" in sys.argv:
        sys.exit(self_check())
    sys.exit(main())
