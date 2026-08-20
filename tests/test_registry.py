"""El catálogo de reglas y su extensibilidad."""

from __future__ import annotations

import pytest

from cotejo.core.registry import Registry, catalog
from cotejo.errors import PluginLoadError, RuleParameterError, UnknownRuleError
from cotejo.core.registry import load_plugins


@pytest.fixture()
def registry() -> Registry:
    return Registry("prueba", positional=1)


def test_register_and_call(registry: Registry) -> None:
    @registry.register("recortar")
    def recortar(value: str, n: int = 3) -> str:
        """Deja los primeros n caracteres."""
        return value[:n]

    assert registry.call("recortar", "abcdef") == "abc"
    assert registry.call("recortar", "abcdef", n=2) == "ab"
    assert "recortar" in registry
    assert len(registry) == 1


def test_registry_exposes_parameters_for_the_gui(registry: Registry) -> None:
    @registry.register("regla")
    def regla(value: str, umbral: float = 0.5, activo: bool = True) -> str:
        """Resumen de la regla."""
        return value

    info = registry.get("regla")
    assert info.summary == "Resumen de la regla."
    nombres = [p.name for p in info.params]
    assert nombres == ["umbral", "activo"]
    assert info.params[0].default == 0.5
    assert not info.params[0].required


def test_unknown_rule_lists_the_available_ones(registry: Registry) -> None:
    @registry.register("existe")
    def existe(value: str) -> str:
        """Existe."""
        return value

    with pytest.raises(UnknownRuleError) as exc:
        registry.get("no_existe")
    assert "existe" in str(exc.value)


def test_unknown_parameter_is_rejected_before_running(registry: Registry) -> None:
    @registry.register("regla")
    def regla(value: str, n: int = 1) -> str:
        """Regla."""
        return value

    with pytest.raises(RuleParameterError) as exc:
        registry.call("regla", "x", m=2)
    assert "n" in str(exc.value)


def test_registering_twice_requires_being_explicit(registry: Registry) -> None:
    @registry.register("regla")
    def primera(value: str) -> str:
        """Primera."""
        return "primera"

    with pytest.raises(RuleParameterError):

        @registry.register("regla")
        def segunda(value: str) -> str:
            """Segunda."""
            return "segunda"

    @registry.register("regla", replace=True)
    def tercera(value: str) -> str:
        """Tercera."""
        return "tercera"

    assert registry.call("regla", "x") == "tercera"


def test_catalog_is_serializable() -> None:
    data = catalog()
    assert set(data) == {"normalizers", "extractors", "comparators", "vetoes", "blockers"}
    assert data["normalizers"], "deberían existir normalizadores incluidos"
    for rule in data["normalizers"]:
        assert rule["summary"], f"el normalizador '{rule['name']}' no documenta qué hace"


def test_user_rules_load_from_a_plain_file(tmp_path) -> None:
    plugin = tmp_path / "mis_reglas.py"
    plugin.write_text(
        "from cotejo import normalizer\n\n"
        "@normalizer('solo_para_pruebas')\n"
        "def solo_para_pruebas(value: str) -> str:\n"
        "    '''Regla del usuario.'''\n"
        "    return value + '!'\n",
        encoding="utf-8",
    )
    from cotejo.core.registry import NORMALIZERS

    load_plugins([plugin])
    assert NORMALIZERS.call("solo_para_pruebas", "hola") == "hola!"


def test_a_broken_plugin_reports_its_file(tmp_path) -> None:
    plugin = tmp_path / "roto.py"
    plugin.write_text("esto no es python válido (", encoding="utf-8")
    with pytest.raises(PluginLoadError) as exc:
        load_plugins([plugin])
    assert "roto.py" in str(exc.value)
