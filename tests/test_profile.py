"""El perfil: validación, valores por omisión y mensajes de error."""

from __future__ import annotations

import pytest

from cotejo.core.model import FieldRole
from cotejo.core.profile import DEFAULT_EXTRACTION, DEFAULT_NORMALIZATION, Profile, load_profile
from cotejo.errors import ProfileError
from cotejo.profiles import available, path_of

MINIMO = """
meta: { name: minimo }
fields:
  - { column: id, role: key }
  - { column: descripcion, role: text }
"""


def test_a_minimal_profile_is_enough_to_start() -> None:
    profile = Profile.from_yaml(MINIMO)
    assert profile.meta.name == "minimo"
    assert profile.mode == "deduplicate"
    assert profile.key_field.column == "id"


def test_fields_inherit_the_defaults_of_their_role() -> None:
    field = Profile.from_yaml(MINIMO).field("descripcion")
    assert [s.rule for s in field.normalization_steps()] == DEFAULT_NORMALIZATION[FieldRole.TEXT]
    assert [s.extractor for s in field.extraction_steps()] == DEFAULT_EXTRACTION[FieldRole.TEXT]


def test_an_explicit_empty_list_disables_the_defaults() -> None:
    """Omitir la clave hereda; declararla vacía es una decisión y se respeta."""
    profile = Profile.from_yaml(
        """
        meta: { name: x }
        fields:
          - { column: id, role: key }
          - { column: sku, role: code, normalize: [], extract: [] }
        """
    )
    field = profile.field("sku")
    assert field.normalization_steps() == []
    assert field.extraction_steps() == []
    assert field.pipeline().apply("  SiN ToCaR  ") == "  SiN ToCaR  "


def test_exactly_one_key_field_is_required() -> None:
    with pytest.raises(ProfileError, match="exactamente un campo con rol 'key'"):
        Profile.from_yaml("meta: {name: x}\nfields: [{column: a, role: text}]")
    with pytest.raises(ProfileError, match="exactamente un campo con rol 'key'"):
        Profile.from_yaml(
            "meta: {name: x}\nfields: [{column: a, role: key}, {column: b, role: key}]"
        )


def test_duplicate_columns_are_rejected() -> None:
    with pytest.raises(ProfileError, match="más de una vez"):
        Profile.from_yaml(
            "meta: {name: x}\nfields: [{column: id, role: key}, {column: id, role: text}]"
        )


def test_unknown_rule_names_fail_at_load_time_with_the_available_ones() -> None:
    with pytest.raises(ProfileError) as exc:
        Profile.from_yaml(
            "meta: {name: x}\n"
            "fields: [{column: id, role: key}, {column: a, role: text, normalize: [mayusculas]}]"
        )
    assert "no existe el normalizador 'mayusculas'" in str(exc.value)


def test_thresholds_must_be_ordered() -> None:
    with pytest.raises(ProfileError, match="orden"):
        Profile.from_yaml(MINIMO + "\nthresholds: { review: 95, safe_duplicate: 90 }")


def test_signals_must_reference_declared_columns() -> None:
    with pytest.raises(ProfileError, match="no está declarada"):
        Profile.from_yaml(
            MINIMO
            + "\nscoring:\n  signals:\n    - { comparator: exact, column: inexistente, points: 10 }"
        )


def test_unknown_keys_are_not_silently_ignored() -> None:
    """Una errata en el nombre de una clave debe fallar, no desaparecer."""
    with pytest.raises(ProfileError):
        Profile.from_yaml(MINIMO + "\numbrales: { review: 70 }")


def test_a_malformed_yaml_says_so() -> None:
    with pytest.raises(ProfileError, match="no se pudo interpretar"):
        Profile.from_yaml("meta: {name: x\nfields: [")


def test_profile_round_trips_through_yaml() -> None:
    original = Profile.from_yaml(MINIMO)
    again = Profile.from_yaml(original.to_yaml())
    assert again.meta.name == original.meta.name
    assert again.columns() == original.columns()


@pytest.mark.parametrize("name", available())
def test_every_bundled_profile_is_valid(name: str) -> None:
    profile = load_profile(path_of(name))
    assert profile.meta.description.strip(), f"el perfil '{name}' no explica para qué sirve"
    assert profile.fields


def test_the_four_bundled_profiles_cover_different_domains() -> None:
    """Cuatro dominios sobre el mismo motor es la prueba de que es genérico."""
    assert set(available()) == {
        "bibliography",
        "crm_contacts",
        "industrial_catalog",
        "retail_inventory",
    }


def test_load_profile_reports_a_missing_file() -> None:
    with pytest.raises(ProfileError, match="No existe el perfil"):
        load_profile("no_existe.yaml")


def test_a_profile_can_bring_its_own_rules(tmp_path) -> None:
    (tmp_path / "reglas.py").write_text(
        "from cotejo import normalizer\n\n"
        "@normalizer('regla_del_perfil')\n"
        "def regla_del_perfil(value: str) -> str:\n"
        "    '''Regla propia del dominio.'''\n"
        "    return value.replace('X', 'POR')\n",
        encoding="utf-8",
    )
    perfil = tmp_path / "perfil.yaml"
    perfil.write_text(
        "meta: { name: con_reglas }\n"
        "plugins: [reglas.py]\n"
        "fields:\n"
        "  - { column: id, role: key }\n"
        "  - { column: medida, role: text, normalize: [regla_del_perfil] }\n",
        encoding="utf-8",
    )
    profile = load_profile(perfil)
    assert profile.field("medida").pipeline().apply("40X20") == "40POR20"


def test_unknown_veto_names_now_fail_validation() -> None:
    """Los vetos ya están implementados, así que sus nombres se comprueban.

    Hasta la fase 1 esta comprobación estaba apagada, para que un perfil
    pudiera escribirse completo antes de que el motor supiera ejecutarlo. La
    bandera `implemented` del catálogo es la que decide, y al implementarse la
    familia se activó sola.
    """
    with pytest.raises(ProfileError, match="no existe la regla"):
        Profile.from_yaml(MINIMO + "\nvetoes:\n  - { rule: veto_inexistente }")


def test_unknown_comparator_names_now_fail_validation() -> None:
    with pytest.raises(ProfileError, match="no existe el comparador"):
        Profile.from_yaml(
            MINIMO
            + "\nscoring:\n  signals:\n"
            + "    - { comparator: inexistente, column: descripcion, points: 10 }"
        )


def test_unknown_blocker_names_now_fail_validation() -> None:
    with pytest.raises(ProfileError, match="no existe el bloqueador"):
        Profile.from_yaml(MINIMO + "\nblocking:\n  - { blocker: inexistente, column: descripcion }")


def test_all_rule_families_are_implemented() -> None:
    """Al cerrar la fase 2 no debe quedar ninguna familia por implementar."""
    from cotejo.core.registry import BLOCKERS, COMPARATORS, EXTRACTORS, NORMALIZERS, VETOES

    for registry in (NORMALIZERS, EXTRACTORS, COMPARATORS, VETOES, BLOCKERS):
        assert registry.implemented, f"la familia '{registry.kind}' sigue marcada como pendiente"
        assert len(registry) > 0
