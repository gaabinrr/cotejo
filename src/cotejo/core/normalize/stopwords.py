"""Listas de palabras vacías por idioma.

Son un punto de partida razonable, no una verdad universal: cada dominio tiene
las suyas. El perfil puede sustituirlas por completo con el parámetro
``words`` de la regla ``remove_stopwords``.
"""

from __future__ import annotations

SPANISH: frozenset[str] = frozenset(
    {
        "A", "AL", "ANTE", "CON", "CONTRA", "DE", "DEL", "DESDE", "EL", "EN",
        "ENTRE", "ES", "ESA", "ESE", "ESTA", "ESTE", "HACIA", "HASTA", "LA",
        "LAS", "LO", "LOS", "PARA", "POR", "SE", "SEGUN", "SIN", "SOBRE",
        "SU", "SUS", "TRAS", "UN", "UNA", "UNO", "Y", "O",
    }
)

ENGLISH: frozenset[str] = frozenset(
    {
        "A", "AN", "AND", "AT", "BY", "FOR", "FROM", "IN", "OF", "ON", "OR",
        "THE", "TO", "WITH",
    }
)

#: Abreviaturas y unidades que rara vez discriminan en catálogos técnicos.
#: Se ofrecen aparte para que sea una decisión explícita del perfil incluirlas.
TECHNICAL_NOISE: frozenset[str] = frozenset({"NR", "NO", "REF", "TIPO", "MOD", "PZA"})

BY_LANGUAGE: dict[str, frozenset[str]] = {
    "es": SPANISH,
    "en": ENGLISH,
}
