"""Genera la documentación de reglas a partir del catálogo y los casos golden.

La documentación de las reglas no se escribe a mano: se deriva del código y de
los tests. Así no puede quedar desactualizada, y cada ejemplo que aparece en
los documentos está verificado por la suite.

    python tools/build_docs.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cotejo.core.registry import catalog  # noqa: E402

GOLDEN = ROOT / "tests" / "golden"
DOCS = ROOT / "docs"

TITULOS = {
    "normalizers": ("Normalizadores", "Transforman un valor antes de compararlo."),
    "extractors": ("Extractores", "Obtienen rasgos estructurados de un valor ya normalizado."),
    "comparators": ("Comparadores", "Miden el parecido entre dos valores, de 0 a 1."),
    "vetoes": ("Vetos", "Descartan un par sin importar cuánto puntaje haya acumulado."),
    "blockers": ("Bloqueadores", "Generan claves para no comparar todo contra todo."),
}


def load_examples(file: str, key: str) -> dict[str, list[dict]]:
    """Casos golden agrupados por regla, para ilustrar la documentación."""
    path = GOLDEN / file
    if not path.exists():
        return {}
    out: dict[str, list[dict]] = {}
    for block in yaml.safe_load(path.read_text(encoding="utf-8")):
        out.setdefault(block[key], []).extend(block["cases"])
    return out


def _cell(text: str) -> str:
    """Escapa las barras verticales, que en Markdown parten la tabla."""
    return str(text).replace("|", "\\|")


def render_veto_examples(cases: list[dict]) -> list[str]:
    """Los casos de veto traen dos registros, así que necesitan otra tabla."""
    lines = ["| izquierdo | derecho | ¿descarta? | por qué |", "|---|---|---|---|"]
    for case in cases:
        veredicto = "**sí**" if case["expected"] else "no"
        lines.append(
            f"| `{_cell(_side(case['left']))}` | `{_cell(_side(case['right']))}` "
            f"| {veredicto} | {case['why']} |"
        )
    lines.append("")
    return lines


def _side(spec: dict) -> str:
    """Resume un registro de prueba en una celda de tabla."""
    partes = [f"{k}={v!r}" for k, v in (spec.get("norm") or {}).items()]
    for column, features in (spec.get("features") or {}).items():
        partes += [f"{name}={value!r}" for name, value in features.items()]
    return " ".join(partes) or "(vacío)"


def render_rule(rule: dict, examples: list[dict]) -> str:
    # Los docstrings usan "::" al estilo reStructuredText para abrir un bloque
    # literal; en Markdown basta con los dos puntos y la sangría.
    cuerpo = (rule["doc"] or rule["summary"]).replace("::\n", ":\n")
    lines = [f"### `{rule['name']}`", "", cuerpo, ""]

    if rule["params"]:
        lines += ["| parámetro | por omisión | tipo |", "|---|---|---|"]
        for p in rule["params"]:
            default = "*(obligatorio)*" if p["required"] else f"`{_cell(repr(p['default']))}`"
            lines.append(f"| `{p['name']}` | {default} | `{_cell(p['type'])}` |")
        lines.append("")

    if examples:
        if "input" in examples[0]:
            lines += ["| entrada | resultado | por qué |", "|---|---|---|"]
            for case in examples:
                entrada = f"`{_cell(repr(case['input']))}`"
                esperado = f"`{_cell(repr(case['expected']))}`"
                lines.append(f"| {entrada} | {esperado} | {case['why']} |")
            lines.append("")
        else:
            lines += render_veto_examples(examples)

    return "\n".join(lines)


def build() -> str:
    data = catalog()
    normalizacion = load_examples("normalization.yaml", "rule")
    extraccion = load_examples("extraction.yaml", "extractor")
    vetos = load_examples("vetoes.yaml", "rule")

    partes = [
        "# Catálogo de reglas",
        "",
        "> Documento generado por `tools/build_docs.py` a partir del catálogo de reglas",
        "> y de los casos golden de `tests/golden/`. No lo edites a mano: edita el",
        "> docstring de la regla o su caso de prueba, y vuelve a generarlo.",
        "",
        "Cada ejemplo de esta página está verificado por la suite de pruebas.",
        "",
    ]

    for key, rules in data.items():
        titulo, descripcion = TITULOS[key]
        partes += [f"## {titulo}", "", descripcion, ""]
        if not rules:
            partes += ["*(aún no hay reglas registradas de este tipo)*", ""]
            continue
        ejemplos = {
            "normalizers": normalizacion,
            "extractors": extraccion,
            "vetoes": vetos,
        }.get(key, {})
        for rule in rules:
            partes.append(render_rule(rule, ejemplos.get(rule["name"], [])))

    return "\n".join(partes)


def main() -> int:
    DOCS.mkdir(exist_ok=True)
    destino = DOCS / "reglas.md"
    destino.write_text(build(), encoding="utf-8")
    print(f"escrito: {destino.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
