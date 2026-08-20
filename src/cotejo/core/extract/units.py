"""Unidades de medida reconocidas por omisión.

La lista es deliberadamente conservadora: solo unidades inequívocas. Una
unidad mal reconocida convierte un rasgo en ruido, y los rasgos alimentan
vetos que descartan pares. Cada perfil amplía la lista con lo suyo.
"""

from __future__ import annotations

#: Unidades reconocidas por omisión, agrupadas por magnitud.
DEFAULT_UNITS: tuple[str, ...] = (
    # longitud
    "MM", "CM", "M", "IN", "FT",
    # masa
    "MG", "G", "GR", "KG", "LB", "OZ",
    # volumen
    "ML", "L", "LT", "GAL",
    # conteo
    "PZ", "PZA", "PZAS", "U", "UD", "UDS",
    # otras
    "NM", "MICRAS", "MICRA", "V", "W", "HZ", "RPM", "BAR", "PSI",
)

#: Formas equivalentes que deben colapsar a una sola.
DEFAULT_EQUIVALENCES: dict[str, str] = {
    "GR": "G",
    "GRS": "G",
    "GRAMOS": "G",
    "LT": "L",
    "LTS": "L",
    "LITROS": "L",
    "MTS": "M",
    "METROS": "M",
    "PULG": "IN",
    "PULGADAS": "IN",
    "PZA": "PZ",
    "PZAS": "PZ",
    "PIEZAS": "PZ",
    "PIEZA": "PZ",
    "UD": "U",
    "UDS": "U",
    "MICRA": "MICRAS",
}
