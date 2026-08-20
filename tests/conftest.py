"""Preparación común de la suite.

Qt necesita saber que va a dibujar en un búfer en memoria **antes** de que se
importe, así que la variable se fija aquí, en el archivo que pytest carga
primero. Con esto la interfaz se prueba igual en una máquina de desarrollo que
en integración continua, sin monitor y sin servidor gráfico.

Se usa ``setdefault`` para no pisar la elección de quien esté depurando la
ventana de verdad.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
