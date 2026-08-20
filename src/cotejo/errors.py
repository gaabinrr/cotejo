"""Excepciones del paquete.

Todas heredan de :class:`CotejoError`, de modo que una aplicación anfitriona
(la GUI, la CLI) puede capturar un solo tipo y mostrar el mensaje al usuario.
"""

from __future__ import annotations


class CotejoError(Exception):
    """Error base de Cotejo."""


class ProfileError(CotejoError):
    """El perfil es inválido o no se pudo cargar."""


class UnknownRuleError(CotejoError):
    """Se pidió una regla que no está registrada.

    El mensaje incluye las reglas disponibles del mismo tipo para que el
    usuario detecte de inmediato una errata en su perfil.
    """

    def __init__(self, kind: str, name: str, available: list[str]) -> None:
        self.kind = kind
        self.name = name
        self.available = available
        opciones = ", ".join(sorted(available)) or "(ninguna registrada)"
        super().__init__(
            f"No existe {kind} con el nombre '{name}'. Disponibles: {opciones}"
        )


class RuleParameterError(CotejoError):
    """Una regla recibió parámetros que no admite o que son inválidos."""


class PluginLoadError(CotejoError):
    """Falló la carga de un archivo de reglas del usuario."""


class RunError(CotejoError):
    """La ejecución no se puede hacer con lo que se le dio.

    Típicamente: el perfil declara un modo que cruza dos archivos y solo se
    entregó uno, o al revés.
    """
