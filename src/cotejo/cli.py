"""Línea de comandos de Cotejo.

Cubre lo que hace falta para trabajar con perfiles y entender qué le pasa a los
datos antes de que exista interfaz gráfica::

    cotejo rules                          catálogo de reglas disponibles
    cotejo profiles                       perfiles incluidos
    cotejo validate mi_perfil.yaml        valida un perfil
    cotejo explain PERFIL -c COL -v VALOR normalización paso a paso de un valor
    cotejo preview PERFIL datos.csv       cómo queda cada registro
    cotejo prepare PERFIL datos.csv -o salida.csv
    cotejo run     PERFIL datos.csv       detecta duplicados de punta a punta
    cotejo link    PERFIL propio.csv proveedor.csv   cruza dos archivos
    cotejo search  PERFIL consultas.csv catalogo.csv ¿ya existe esto en el catálogo?
    cotejo pair    PERFIL datos.csv A B   por qué dos registros son o no el mismo
                                          (añade -t para el detalle técnico)
    cotejo gui     [datos.csv]            abre la aplicación de escritorio
    cotejo sample  DOMINIO -n 2000        genera un catálogo de prueba
    cotejo evaluate PERFIL datos.csv      mide contra la verdad sembrada
    cotejo doctor                         revisa que el entorno esté completo
    cotejo project datos.cotejo           qué se ha revisado y qué conviene ajustar

Usa ``rich`` si está instalado, y si no, texto plano. El comportamiento es el
mismo en ambos casos: la presentación nunca cambia el resultado.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .core.engine import Engine
from .core.explain import (
    explain_value,
    render_group,
    render_matches,
    render_pair,
    render_record,
    summarize_pair,
)
from .core.prepare import RecordBuilder, duplicate_keys
from .core.profile import Profile, load_profile
from .core.registry import catalog
from .errors import CotejoError
from .io import read_table, write_groups, write_matches, write_pairs, write_summary
from .profiles import available as bundled_profiles
from .profiles import path_of as bundled_path
from .samples import DOMAINS, generate, read_truth, write_sample

try:  # pragma: no cover - depende del entorno
    from rich.console import Console
    from rich.table import Table as RichTable

    _console: "Console | None" = Console()
except ImportError:  # pragma: no cover
    _console = None


# ---------------------------------------------------------------------------
# Presentación
# ---------------------------------------------------------------------------


def _print(text: str = "") -> None:
    if _console is not None:
        _console.print(text, highlight=False, markup=False)
    else:
        print(text)


def _heading(text: str) -> None:
    if _console is not None:
        _console.rule(f"[bold]{text}", align="left")
    else:
        print(f"\n== {text} " + "=" * max(0, 60 - len(text)))


def _error(text: str) -> None:
    if _console is not None:
        _console.print(f"[bold red]error[/] {text}", highlight=False)
    else:
        print(f"error: {text}", file=sys.stderr)


def _rules_table(kind: str, rules: list[dict[str, Any]]) -> None:
    if _console is not None:
        table = RichTable(title=kind, title_justify="left", show_lines=False)
        table.add_column("regla", style="bold")
        table.add_column("parámetros")
        table.add_column("qué hace")
        for rule in rules:
            params = ", ".join(
                f"{p['name']}={p['default']!r}" if not p["required"] else f"{p['name']}*"
                for p in rule["params"]
            )
            table.add_row(rule["name"], params or "-", rule["summary"])
        _console.print(table)
        return
    print(f"\n{kind}")
    for rule in rules:
        params = ", ".join(p["name"] for p in rule["params"])
        print(f"  {rule['name']:32} {rule['summary']}")
        if params:
            print(f"  {'':32} parámetros: {params}")


# ---------------------------------------------------------------------------
# Resolución de perfiles
# ---------------------------------------------------------------------------


def _resolve_profile(reference: str) -> Profile:
    """Acepta una ruta a un archivo o el nombre de un perfil incluido."""
    candidate = Path(reference)
    if candidate.exists():
        return load_profile(candidate)
    try:
        return load_profile(bundled_path(reference))
    except FileNotFoundError as exc:
        raise CotejoError(str(exc)) from None


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------


def cmd_rules(args: argparse.Namespace) -> int:
    data = catalog()
    if args.kind:
        data = {k: v for k, v in data.items() if k == args.kind}
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    titulos = {
        "normalizers": "normalizadores",
        "extractors": "extractores",
        "comparators": "comparadores",
        "vetoes": "vetos",
        "blockers": "bloqueadores",
    }
    for key, rules in data.items():
        if not rules:
            _print(f"\n{titulos.get(key, key)}: (aún no hay reglas registradas)")
            continue
        _rules_table(titulos.get(key, key), rules)
    return 0


def cmd_profiles(args: argparse.Namespace) -> int:
    _heading("perfiles incluidos")
    for name in bundled_profiles():
        profile = load_profile(bundled_path(name))
        _print(f"  {name:22} {profile.meta.description.strip().splitlines()[0]}")
    _print("\nCópialos y ajústalos: los nombres de columna casi nunca coinciden.")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    profile = _resolve_profile(args.profile)
    _heading(f"perfil '{profile.meta.name}' — válido")
    _print(f"  modo         {profile.mode}")
    _print(f"  campos       {len(profile.fields)}")
    for field in profile.fields:
        pasos = len(field.normalization_steps())
        rasgos = ", ".join(s.feature_name for s in field.extraction_steps()) or "-"
        plural = "regla" if pasos == 1 else "reglas"
        _print(f"    {field.column:24} {field.role.value:10} {pasos} {plural} · rasgos: {rasgos}")
    _print(f"  bloqueo      {len(profile.blocking)} estrategias")
    _print(f"  vetos        {len(profile.vetoes)}")
    _print(f"  señales      {len(profile.scoring.signals)}")
    t = profile.thresholds
    _print(f"  umbrales     seguro {t.safe_duplicate} · revisar {t.review} · mínimo {t.minimum_report}")
    if profile.plugins:
        # Se dice en voz alta, y con la palabra "ejecuta", porque es lo único
        # de un perfil que no es configuración: es código que va a correr.
        _print("")
        _print(f"  Este perfil EJECUTA {len(profile.plugins)} archivo(s) de reglas propias:")
        for archivo in profile.plugins:
            _print(f"    {archivo}")
        _print("  Ábrelos antes de usar un perfil que no hayas escrito tú.")
    return 0


def cmd_explain(args: argparse.Namespace) -> int:
    profile = _resolve_profile(args.profile)
    builder = RecordBuilder(profile)
    value = sys.stdin.read().strip() if args.value == "-" else args.value
    _heading(f"perfil '{profile.meta.name}'")
    _print(explain_value(builder, args.column, value))
    return 0


def cmd_preview(args: argparse.Namespace) -> int:
    profile = _resolve_profile(args.profile)
    builder = RecordBuilder(profile)
    table = read_table(args.input, limit=args.limit)

    _heading(table.describe())
    missing = builder.missing_columns(table.columns)
    if missing:
        _error(
            "El archivo no trae estas columnas que el perfil espera: "
            + ", ".join(missing)
            + "\n       Ajusta los nombres en el perfil o revisa el archivo."
        )
        return 2

    records = list(builder.build_many(table))
    for record in records:
        _print("")
        _print(render_record(record))

    repeated = duplicate_keys(records)
    if repeated:
        _print("")
        _error(f"Hay claves repetidas ({len(repeated)}): {', '.join(repeated[:10])}")
    return 0


def cmd_prepare(args: argparse.Namespace) -> int:
    profile = _resolve_profile(args.profile)
    builder = RecordBuilder(profile)
    table = read_table(args.input, limit=args.limit)

    missing = builder.missing_columns(table.columns)
    if missing:
        _error("Faltan columnas en el archivo: " + ", ".join(missing))
        return 2

    columns = profile.columns()
    feature_names: list[tuple[str, str]] = []
    for plan in builder.plans:
        for spec in plan.extractors:
            feature_names.append((plan.column, spec.feature_name))

    header = ["key"]
    header += [f"{c}__raw" for c in columns]
    header += [f"{c}__norm" for c in columns]
    header += [f"{c}__{name}" for c, name in feature_names]

    destination = Path(args.output)
    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        total = 0
        for record in builder.build_many(table):
            row: list[Any] = [record.key]
            row += [record.raw.get(c, "") for c in columns]
            row += [record.normalized.get(c, "") for c in columns]
            row += ["|".join(record.feature(c, n) or []) for c, n in feature_names]
            writer.writerow(row)
            total += 1

    _heading("preparación terminada")
    _print(f"  registros procesados  {total}")
    _print(f"  columnas de salida    {len(header)}")
    _print(f"  archivo               {destination}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    profile = _resolve_profile(args.profile)
    table = read_table(args.input, limit=args.limit)

    engine = Engine(profile, progress=_progress if not args.quiet else None)
    missing = engine.builder.missing_columns(table.columns)
    if missing:
        _error("Faltan columnas en el archivo: " + ", ".join(missing))
        return 2

    _heading(f"{profile.meta.name} sobre {table.describe()}")
    result = engine.run(table)

    _print("")
    for line in result.stats.lines():
        _print("  " + line)

    prefix = Path(args.output) if args.output else Path(args.input).with_suffix("")
    pares = write_pairs(prefix.with_name(prefix.name + "_pares.csv"), result)
    grupos = write_groups(prefix.with_name(prefix.name + "_grupos.csv"), result)
    resumen = write_summary(prefix.with_name(prefix.name + "_resumen.txt"), result)

    _print("")
    _heading("salidas")
    _print(f"  pares    {pares}")
    _print(f"  grupos   {grupos}")
    _print(f"  resumen  {resumen}")

    if args.explain:
        _print("")
        _heading(f"los {min(args.explain, len(result.pairs))} pares de mayor puntaje")
        columnas = _interesting_columns(profile)
        for pair in result.pairs[: args.explain]:
            _print("")
            if args.technical:
                _print(render_pair(pair, result.by_key, columnas))
            else:
                _print(summarize_pair(pair, result.by_key, profile))

    if args.show_groups:
        _print("")
        _heading("grupos")
        columnas = _interesting_columns(profile)
        for group in result.groups[: args.show_groups]:
            _print("")
            _print(render_group(group, result.by_key, columnas))

    return 0


def cmd_link(args: argparse.Namespace) -> int:
    """Cruza dos archivos: a qué corresponde cada fila del primero en el segundo."""
    return _cross(args, mode="link")


def cmd_search(args: argparse.Namespace) -> int:
    """Busca unas consultas dentro de un catálogo."""
    return _cross(args, mode="search")


def _cross(args: argparse.Namespace, mode: str) -> int:
    """Cuerpo común de ``link`` y ``search``.

    El modo lo manda la orden que se escribió, no el perfil: el mismo perfil
    describe cómo se comparan los datos, y desde la consola se decide qué se le
    está preguntando esta vez.
    """
    profile = _resolve_profile(args.profile)
    profile = profile.model_copy(update={"mode": mode})
    if args.top_n is not None or args.min_score is not None:
        profile.search = profile.search.model_copy(
            update={
                k: v
                for k, v in (("top_n", args.top_n), ("minimum_score", args.min_score))
                if v is not None
            }
        )

    queries = read_table(args.input, limit=args.limit)
    catalog = read_table(args.catalog)

    engine = Engine(profile, progress=_progress if not args.quiet else None)
    for etiqueta, tabla in (("consultas", queries), ("catálogo", catalog)):
        missing = engine.builder.missing_columns(tabla.columns)
        if missing:
            _error(f"Faltan columnas en el archivo de {etiqueta}: " + ", ".join(missing))
            return 2

    verbo = "cruzando" if mode == "link" else "buscando"
    _heading(f"{profile.meta.name} · {verbo} {queries.describe()} contra {catalog.describe()}")
    result = engine.run(queries, catalog)

    _print("")
    for line in result.stats.lines():
        _print("  " + line)

    prefix = Path(args.output) if args.output else Path(args.input).with_suffix("")
    coincidencias = write_matches(prefix.with_name(prefix.name + "_coincidencias.csv"), result)
    pares = write_pairs(prefix.with_name(prefix.name + "_pares.csv"), result)
    resumen = write_summary(prefix.with_name(prefix.name + "_resumen.txt"), result)

    _print("")
    _heading("salidas")
    _print(f"  coincidencias  {coincidencias}")
    _print(f"  pares          {pares}")
    _print(f"  resumen        {resumen}")

    cuantas = args.show if args.show else 0
    if cuantas:
        # Al buscar se leen muchas filas seguidas: con tres columnas se
        # reconoce el producto de un vistazo, con doce hay que descifrarlo.
        columnas = _interesting_columns(profile)[:3]
        mostradas = result.not_found() if args.only_missing else result.queries
        titulo = "consultas sin coincidencia" if args.only_missing else "consultas"
        _print("")
        _heading(f"las primeras {min(cuantas, len(mostradas))} {titulo}")
        for query in mostradas[:cuantas]:
            _print("")
            _print(render_matches(query, result.by_key, profile, columnas,
                                  limit=profile.search.top_n))

    faltantes = result.not_found()
    if faltantes and not cuantas:
        _print("")
        _print(f"  {len(faltantes)} consultas no encontraron nada. "
               "Añade --show N para verlas.")
    return 0


def cmd_pair(args: argparse.Namespace) -> int:
    profile = _resolve_profile(args.profile)
    table = read_table(args.input)
    engine = Engine(profile)

    records = list(engine.builder.build_many(table))
    by_key = {r.key: r for r in records}

    faltantes = [k for k in (args.left, args.right) if k not in by_key]
    if faltantes:
        _error(
            "No encontré estas claves en el archivo: "
            + ", ".join(faltantes)
            + f"\n       Hay {len(by_key)} registros; la primera clave es '{records[0].key}'."
            if records
            else "El archivo no tiene registros."
        )
        return 2

    pair = engine.compare(by_key[args.left], by_key[args.right], records)
    _heading(f"perfil '{profile.meta.name}'")
    if args.technical:
        _print(render_pair(pair, by_key, _interesting_columns(profile)))
    else:
        _print(summarize_pair(pair, by_key, profile))
    return 0


def cmd_project(args: argparse.Namespace) -> int:
    """Muestra qué guarda un proyecto y qué se puede aprender de ello."""
    from .core.tuning import LabelledPair, diagnose_rules, suggest_threshold
    from .io.project import ProjectStore

    path = Path(args.path)
    if not path.exists():
        _error(f"No existe el proyecto: {path}")
        return 2

    with ProjectStore(path) as store:
        if args.forget_cache:
            borradas = store.forget_caches()
            _print(f"  Cachés borradas: {borradas}. Se volverán a calcular al ejecutar.")
            return 0

        _heading("proyecto")
        for line in store.summary():
            _print("  " + line)

        decisiones = store.decisions()
        if not decisiones:
            _print("")
            _print("  Todavía no hay nada revisado. Abre la ventana y revisa unos pares.")
            return 0

        etiquetados = [
            LabelledPair(score=d.score, confirmed=d.confirmed, veto=d.veto, signals=d.signals)
            for d in decisiones
        ]

        perfil = store.last_profile()
        actual = perfil.thresholds.minimum_report if perfil else 50.0
        sugerencia = suggest_threshold(etiquetados, current=actual)
        _print("")
        _heading("dónde poner el corte")
        for line in sugerencia.lines():
            _print("  " + line)

        hallazgos = diagnose_rules(etiquetados)
        _print("")
        _heading("reglas que conviene revisar")
        if not hallazgos:
            _print("  Ninguna regla contradice de forma sistemática lo que has decidido.")
        for hallazgo in hallazgos:
            _print(f"  [{hallazgo.kind}] {hallazgo.message}")

    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    """Revisa el entorno y dice qué falta, si es que falta algo."""
    from .doctor import run_checks

    checks = run_checks()
    _heading("entorno")
    for check in checks:
        marca = {"ok": "  ok  ", "falta": " FALTA", "opcional": "  --  "}[check.status]
        _print(f"{marca}  {check.name:34} {check.detail}")

    faltan = [c for c in checks if not c.ok and c.required]
    opcionales = [c for c in checks if not c.ok and not c.required]

    if faltan:
        _print("")
        _heading("hace falta instalar")
        for check in faltan:
            _print(f"  {check.name}")
            _print(f"      {check.remedy}")
    if opcionales:
        _print("")
        _heading("opcional, no cambia los resultados")
        for check in opcionales:
            _print(f"  {check.name}")
            _print(f"      {check.remedy}")

    if not faltan:
        _print("")
        _print("  Todo lo necesario está. Puedes ejecutar el proyecto.")
    return 1 if faltan else 0


def cmd_sample(args: argparse.Namespace) -> int:
    """Genera un catálogo sintético con duplicados y trampas sembrados."""
    sample = generate(args.domain, args.rows, seed=args.seed)
    destino = Path(args.output) if args.output else Path(f"{args.domain}.csv")
    verdad = Path(args.truth) if args.truth else destino.with_name(
        destino.stem + "_verdad.csv"
    )
    write_sample(sample, destino, truth_path=verdad)

    _heading(sample.describe())
    _print(f"  catálogo  {destino}")
    _print(f"  verdad    {verdad}")
    _print("")
    _print("  La verdad va aparte a propósito: si viviera dentro de los datos,")
    _print("  medir el resultado dejaría de significar algo.")
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    """Compara lo detectado con las parejas que el generador sembró."""
    from .evaluate import evaluate

    profile = _resolve_profile(args.profile)
    table = read_table(args.input)
    truth_path = Path(args.truth) if args.truth else Path(args.input).with_name(
        Path(args.input).stem + "_verdad.csv"
    )
    if not truth_path.exists():
        _error(
            f"No encontré el archivo de verdad: {truth_path}\n"
            "       Genera el catálogo con 'cotejo sample' o indica la ruta con --truth."
        )
        return 2

    seeded = read_truth(truth_path)
    engine = Engine(profile, progress=None if args.quiet else _progress)
    result = engine.run(table)
    evaluation = evaluate(result, seeded)

    _heading(f"{profile.meta.name} sobre {table.describe()}")
    _print("")
    for line in evaluation.lines():
        _print("  " + line)

    if evaluation.missed and args.detail:
        _print("")
        _heading("duplicados que no encontró")
        for pair in evaluation.missed[: args.detail]:
            _print(f"  {pair.left} y {pair.right}  ({pair.reason})")
    if evaluation.fallen and args.detail:
        _print("")
        _heading("trampas en las que cayó")
        for pair in evaluation.fallen[: args.detail]:
            _print(f"  {pair.left} y {pair.right}  ({pair.reason})")

    _print("")
    _print(
        "  Estas cifras dicen que el sistema entiende las deformaciones que el\n"
        "  generador produce. No sustituyen a una prueba con datos reales."
    )
    return 0


def cmd_gui(args: argparse.Namespace) -> int:
    """Abre la ventana. Qt se importa aquí y no antes, a propósito.

    Quien use Cotejo como librería o desde la consola no tiene por qué cargar
    —ni tener instalado— un kit gráfico completo.
    """
    try:
        from .gui.app import main as gui_main
    except ImportError:
        _error(
            "La interfaz gráfica necesita PySide6.\n"
            "       Instálalo con:  pip install \"cotejo[gui]\""
        )
        return 1
    argv = ["cotejo-gui"] + ([args.input] if args.input else [])
    return int(gui_main(argv))


def _interesting_columns(profile: "Profile") -> list[str]:
    """Las columnas que aportan a la comparación, sin las decorativas."""
    from .core.model import FieldRole

    omitidos = {FieldRole.KEY, FieldRole.DISPLAY}
    return [f.column for f in profile.fields if f.role not in omitidos]


def _progress(phase: str, done: int, total: int) -> None:
    if total and done < total:
        _print(f"  {phase}: {done:,} / {total:,}")


# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cotejo",
        description="Detección de duplicados y búsqueda por similitud con reglas propias.",
    )
    parser.add_argument("--version", action="version", version=f"cotejo {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_rules = sub.add_parser("rules", help="lista el catálogo de reglas disponibles")
    p_rules.add_argument(
        "--kind",
        choices=["normalizers", "extractors", "comparators", "vetoes", "blockers"],
        help="mostrar solo una familia",
    )
    p_rules.add_argument("--json", action="store_true", help="salida en JSON")
    p_rules.set_defaults(func=cmd_rules)

    p_profiles = sub.add_parser("profiles", help="lista los perfiles incluidos")
    p_profiles.set_defaults(func=cmd_profiles)

    p_validate = sub.add_parser("validate", help="valida un perfil y resume su contenido")
    p_validate.add_argument("profile", help="ruta a un archivo .yaml o nombre de perfil incluido")
    p_validate.set_defaults(func=cmd_validate)

    p_explain = sub.add_parser(
        "explain", help="muestra la normalización paso a paso de un valor"
    )
    p_explain.add_argument("profile")
    p_explain.add_argument("-c", "--column", required=True, help="columna del perfil")
    p_explain.add_argument("-v", "--value", required=True, help="valor a explicar ('-' para stdin)")
    p_explain.set_defaults(func=cmd_explain)

    p_preview = sub.add_parser("preview", help="muestra cómo queda cada registro")
    p_preview.add_argument("profile")
    p_preview.add_argument("input", help="archivo .csv o .xlsx")
    p_preview.add_argument("-n", "--limit", type=int, default=5, help="cuántas filas mostrar")
    p_preview.set_defaults(func=cmd_preview)

    p_prepare = sub.add_parser(
        "prepare", help="normaliza y extrae rasgos de un archivo completo"
    )
    p_prepare.add_argument("profile")
    p_prepare.add_argument("input")
    p_prepare.add_argument("-o", "--output", required=True, help="archivo .csv de salida")
    p_prepare.add_argument("-n", "--limit", type=int, default=None)
    p_prepare.set_defaults(func=cmd_prepare)

    p_run = sub.add_parser("run", help="detecta duplicados de punta a punta")
    p_run.add_argument("profile")
    p_run.add_argument("input", help="archivo .csv o .xlsx")
    p_run.add_argument("-o", "--output", help="prefijo de los archivos de salida")
    p_run.add_argument("-n", "--limit", type=int, default=None, help="procesar solo N filas")
    p_run.add_argument("--explain", type=int, default=0, metavar="N",
                       help="mostrar la explicación de los N pares de mayor puntaje")
    p_run.add_argument("-t", "--technical", action="store_true",
                       help="explicar con el detalle técnico en vez del resumen")
    p_run.add_argument("--show-groups", type=int, default=0, metavar="N",
                       help="mostrar los primeros N grupos")
    p_run.add_argument("-q", "--quiet", action="store_true", help="sin avance por fase")
    p_run.set_defaults(func=cmd_run)

    for nombre, ayuda, func in (
        ("link", "cruza dos archivos: a qué corresponde cada fila del primero", cmd_link),
        ("search", "busca unas consultas dentro de un catálogo", cmd_search),
    ):
        p_cross = sub.add_parser(nombre, help=ayuda)
        p_cross.add_argument("profile")
        p_cross.add_argument(
            "input", help="archivo con las filas que se preguntan" if nombre == "search"
            else "primer archivo, el que se quiere ubicar en el otro"
        )
        p_cross.add_argument("catalog", help="archivo contra el que se busca")
        p_cross.add_argument("-o", "--output", help="prefijo de los archivos de salida")
        p_cross.add_argument("-n", "--limit", type=int, default=None,
                             help="usar solo las primeras N consultas")
        p_cross.add_argument("--top-n", type=int, default=None,
                             help="cuántos candidatos guardar por consulta")
        p_cross.add_argument("--min-score", type=float, default=None,
                             help="puntaje mínimo para que un candidato cuente")
        p_cross.add_argument("--show", type=int, default=0, metavar="N",
                             help="mostrar en pantalla las primeras N consultas")
        p_cross.add_argument("--only-missing", action="store_true",
                             help="mostrar solo las consultas que no encontraron nada")
        p_cross.add_argument("-q", "--quiet", action="store_true", help="sin avance por fase")
        p_cross.set_defaults(func=func)

    p_pair = sub.add_parser(
        "pair", help="explica por qué dos registros son o no el mismo"
    )
    p_pair.add_argument("profile")
    p_pair.add_argument("input")
    p_pair.add_argument("left", help="clave del primer registro")
    p_pair.add_argument("right", help="clave del segundo registro")
    p_pair.add_argument(
        "-t",
        "--technical",
        action="store_true",
        help="mostrar el detalle con comparadores, umbrales y puntos",
    )
    p_pair.set_defaults(func=cmd_pair)

    p_gui = sub.add_parser("gui", help="abre la aplicación de escritorio")
    p_gui.add_argument("input", nargs="?", help="archivo que quieres abrir de entrada")
    p_gui.set_defaults(func=cmd_gui)

    p_sample = sub.add_parser("sample", help="genera un catálogo de prueba con la verdad conocida")
    p_sample.add_argument("domain", choices=sorted(DOMAINS), help="dominio a generar")
    p_sample.add_argument("-n", "--rows", type=int, default=2000, help="cuántas filas")
    p_sample.add_argument("-o", "--output", help="archivo de salida")
    p_sample.add_argument("--truth", help="archivo donde escribir las parejas sembradas")
    p_sample.add_argument("--seed", type=int, default=20260814, help="semilla")
    p_sample.set_defaults(func=cmd_sample)

    p_eval = sub.add_parser(
        "evaluate", help="mide el perfil contra la verdad de un catálogo sintético"
    )
    p_eval.add_argument("profile")
    p_eval.add_argument("input")
    p_eval.add_argument("--truth", help="archivo de verdad (por omisión, <datos>_verdad.csv)")
    p_eval.add_argument("-d", "--detail", type=int, default=0, metavar="N",
                        help="listar hasta N aciertos fallidos y trampas caídas")
    p_eval.add_argument("-q", "--quiet", action="store_true")
    p_eval.set_defaults(func=cmd_evaluate)

    p_doctor = sub.add_parser("doctor", help="revisa que el entorno esté completo")
    p_doctor.set_defaults(func=cmd_doctor)

    p_project = sub.add_parser(
        "project", help="qué se ha revisado en un proyecto y qué conviene ajustar"
    )
    p_project.add_argument("path", help="archivo .cotejo")
    p_project.add_argument(
        "--forget-cache",
        action="store_true",
        help="borra los registros normalizados guardados (se recalculan solos)",
    )
    p_project.set_defaults(func=cmd_project)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except CotejoError as exc:
        _error(str(exc))
        return 1
    except KeyboardInterrupt:  # pragma: no cover
        _error("interrumpido")
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
