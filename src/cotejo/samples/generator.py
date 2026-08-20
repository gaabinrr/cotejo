"""Catálogos sintéticos con la respuesta conocida.

Cada dominio siembra dos cosas:

* **Duplicados** — el mismo elemento capturado otra vez, deformado como lo
  deforma la realidad: el código con guiones o con espacios, la descripción en
  mayúsculas o sin acentos, la unidad pegada o separada.
* **Trampas** — parejas que se parecen muchísimo y **no** son el mismo: otra
  presentación, otro multipaquete, el número consecutivo, el hijo con el mismo
  nombre que el padre.

Las trampas importan tanto como los duplicados. Un generador que solo siembra
duplicados premia al sistema que dice "sí" a todo.

La semilla es fija: los archivos generados son siempre los mismos.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Callable

__all__ = ["SeededPair", "Sample", "DOMAINS", "generate"]

#: Semilla por omisión. Fija a propósito: dos ejecuciones dan el mismo archivo.
DEFAULT_SEED = 20260814


@dataclass(frozen=True)
class SeededPair:
    """Una pareja que el generador sembró, y de qué tipo es."""

    left: str
    right: str
    kind: str  # "duplicado" | "trampa"
    reason: str = ""

    @property
    def key(self) -> frozenset[str]:
        return frozenset((self.left, self.right))


@dataclass
class Sample:
    """Las filas generadas y la verdad que las acompaña."""

    domain: str
    columns: list[str]
    rows: list[dict[str, Any]] = field(default_factory=list)
    seeded: list[SeededPair] = field(default_factory=list)

    @property
    def duplicates(self) -> list[SeededPair]:
        return [p for p in self.seeded if p.kind == "duplicado"]

    @property
    def traps(self) -> list[SeededPair]:
        return [p for p in self.seeded if p.kind == "trampa"]

    def describe(self) -> str:
        return (
            f"{self.domain}: {len(self.rows)} filas, "
            f"{len(self.duplicates)} duplicados y {len(self.traps)} trampas sembradas"
        )


# ---------------------------------------------------------------------------
# Deformaciones: cómo captura la gente el mismo dato dos veces
# ---------------------------------------------------------------------------


def deform_code(code: str, rng: random.Random) -> str:
    """El mismo código como lo escribiría otra persona."""
    return rng.choice([code, code.replace("-", " "), code.replace("-", ""), code])


def deform_text(text: str, rng: random.Random) -> str:
    """El mismo texto con otro estilo de captura."""
    roll = rng.random()
    if roll < 0.30:
        return text.upper()
    if roll < 0.55:
        return _strip_accents(text)
    if roll < 0.75:
        return text.lower()
    if roll < 0.85:
        return "  " + text + " "
    return text


def deform_measure(measure: str, rng: random.Random) -> str:
    """La misma medida pegada, separada o en mayúsculas."""
    return rng.choice([measure, measure.replace(" ", ""), measure.upper()])


def _strip_accents(text: str) -> str:
    tabla = str.maketrans("áéíóúÁÉÍÓÚ", "aeiouAEIOU")
    return text.translate(tabla)


# ---------------------------------------------------------------------------
# Inventario de tienda
# ---------------------------------------------------------------------------

_RETAIL = [
    ("Jugo del Valle", ["Naranja", "Manzana", "Durazno", "Uva"], ["355 ml", "600 ml", "1 l"], "Del Valle"),
    ("Galletas Marías", ["Clásicas", "Integrales"], ["170 g", "220 g", "500 g"], "Gamesa"),
    ("Atún Dolores", ["En agua", "En aceite", "Con chipotle"], ["140 g", "295 g"], "Dolores"),
    ("Leche Lala", ["Entera", "Deslactosada", "Light"], ["1 l", "250 ml"], "Lala"),
    ("Café Nescafé", ["Clásico", "Descafeinado"], ["50 g", "200 g"], "Nescafé"),
    ("Aceite Capullo", ["Canola", "Girasol"], ["500 ml", "1 l"], "Capullo"),
    ("Arroz Verde Valle", ["Súper extra", "Grano largo"], ["900 g", "1 kg"], "Verde Valle"),
    ("Frijol La Costeña", ["Negro", "Bayo", "Refrito"], ["440 g", "580 g"], "La Costeña"),
]
_STORES = ["Centro", "Norte", "Sur", "Poniente", "Oriente"]


def generate_retail(n: int, seed: int = DEFAULT_SEED) -> Sample:
    """Abarrotes: la referencia se repite entre presentaciones del mismo producto."""
    rng = random.Random(seed)
    sample = Sample(
        domain="retail",
        columns=[
            "id", "referencia", "descripcion", "marca",
            "presentacion", "existencia", "alta", "tienda",
        ],
    )
    next_id = 1

    while len(sample.rows) < n:
        familia, variantes, tamanos, marca = rng.choice(_RETAIL)
        variante = rng.choice(variantes)
        tamano = rng.choice(tamanos)
        anio = rng.randint(2018, 2025)
        base = {
            "id": str(next_id),
            "referencia": f"REF-{rng.randint(1000, 9999)}-{rng.randint(10, 99)}",
            "descripcion": f"{familia} {variante}",
            "marca": marca,
            "presentacion": tamano,
            "existencia": str(rng.randint(0, 300)),
            "alta": _date(rng, anio),
            "tienda": rng.choice(_STORES),
        }
        sample.rows.append(base)
        next_id += 1

        roll = rng.random()
        if roll < 0.12 and len(sample.rows) < n:
            gemelo = {
                **base,
                "id": str(next_id),
                "referencia": deform_code(base["referencia"], rng),
                "descripcion": deform_text(base["descripcion"], rng),
                "presentacion": deform_measure(tamano, rng),
                "existencia": str(rng.randint(0, 300)),
                "alta": _date(rng, min(anio + 1, 2025)),
                "tienda": rng.choice(_STORES),
            }
            sample.rows.append(gemelo)
            sample.seeded.append(
                SeededPair(base["id"], gemelo["id"], "duplicado", "mismo artículo recapturado")
            )
            next_id += 1
        elif roll < 0.22 and len(sample.rows) < n:
            otro = rng.choice([t for t in tamanos if t != tamano] or [tamano])
            variante_fila = {
                **base,
                "id": str(next_id),
                "presentacion": otro,
                "existencia": str(rng.randint(0, 300)),
            }
            sample.rows.append(variante_fila)
            sample.seeded.append(
                SeededPair(base["id"], variante_fila["id"], "trampa", "otra presentación")
            )
            next_id += 1

    sample.rows = sample.rows[:n]
    sample.seeded = _keep_present(sample)
    return sample


# ---------------------------------------------------------------------------
# Catálogo industrial
# ---------------------------------------------------------------------------

_PARTS = [
    ("TORNILLO", ["CABEZA HEXAGONAL", "CABEZA PLANA", "ALLEN"], ["M8X40", "M6X20", "M10X50"]),
    ("RODAMIENTO", ["DE BOLAS", "CONICO", "DE RODILLOS"], ["6203", "6204", "30206"]),
    ("VALVULA", ["NEUMATICA", "DE PASO", "CHECK"], ['1/2"', '3/4"', "40 X 20"]),
    ("SOPORTE", ["LATERAL", "FRONTAL", "SUPERIOR"], ["40 X 20", "60 X 30", "100X200X300"]),
    ("MANGUERA", ["HIDRAULICA", "NEUMATICA"], ["D=25", "D=32", "500 MM"]),
    ("SENSOR", ["INDUCTIVO", "CAPACITIVO", "OPTICO"], ["M12", "M18", "M30"]),
]
_PLANTS = ["1010", "1050", "2010"]


def generate_industrial(n: int, seed: int = DEFAULT_SEED) -> Sample:
    """Refacciones: el código de fabricante identifica, las dimensiones discriminan."""
    rng = random.Random(seed)
    sample = Sample(
        domain="industrial",
        columns=[
            "id", "codigo_fabricante", "descripcion", "dimensiones",
            "numero_pieza", "centro", "existencia", "creado", "material",
        ],
    )
    next_id = 1

    while len(sample.rows) < n:
        familia, variantes, medidas = rng.choice(_PARTS)
        variante = rng.choice(variantes)
        medida = rng.choice(medidas)
        anio = rng.randint(2015, 2025)
        codigo = _manufacturer_code(rng)

        base = {
            "id": str(next_id),
            "codigo_fabricante": codigo,
            "descripcion": f"{familia} {variante}",
            "dimensiones": medida,
            "numero_pieza": rng.choice(["", "", "PZA 3", "PZA 7", "POS 2"]),
            "centro": rng.choice(_PLANTS),
            "existencia": str(rng.randint(0, 500)),
            "creado": _date(rng, anio),
            "material": str(100000 + next_id),
        }
        sample.rows.append(base)
        next_id += 1

        roll = rng.random()
        if roll < 0.12 and len(sample.rows) < n:
            gemelo = {
                **base,
                "id": str(next_id),
                "codigo_fabricante": deform_code(codigo, rng),
                "descripcion": _abbreviate(f"{familia} {variante}", rng),
                "dimensiones": deform_measure(medida, rng),
                "centro": rng.choice(_PLANTS),
                "existencia": str(rng.randint(0, 500)),
                "creado": _date(rng, min(anio + 2, 2025)),
                "material": str(100000 + next_id),
            }
            sample.rows.append(gemelo)
            sample.seeded.append(
                SeededPair(base["id"], gemelo["id"], "duplicado", "mismo código capturado distinto")
            )
            next_id += 1
        elif roll < 0.20 and len(sample.rows) < n:
            hermano = {
                **base,
                "id": str(next_id),
                "codigo_fabricante": _sibling_code(codigo),
                "material": str(100000 + next_id),
                "existencia": str(rng.randint(0, 500)),
            }
            sample.rows.append(hermano)
            sample.seeded.append(
                SeededPair(base["id"], hermano["id"], "trampa", "misma familia, otro producto")
            )
            next_id += 1

    sample.rows = sample.rows[:n]
    sample.seeded = _keep_present(sample)
    return sample


def _manufacturer_code(rng: random.Random) -> str:
    forma = rng.random()
    if forma < 0.4:
        return f"M-{rng.randint(100, 999):03d}-{rng.randint(10, 99)}"
    if forma < 0.7:
        return f"N{rng.randint(100, 999)}-{rng.randint(100, 999)}-{rng.randint(10, 99)}"
    return f"{rng.randint(10, 99)}-{rng.randint(10, 99)}D {rng.randint(100000, 999999)}"


def _sibling_code(code: str) -> str:
    """El código de al lado: mismo prefijo, último tramo distinto."""
    partes = code.rsplit("-", 1)
    if len(partes) == 2 and partes[1].isdigit():
        siguiente = (int(partes[1]) + 9) % 100
        return f"{partes[0]}-{siguiente:0{len(partes[1])}d}"
    return code + "1"


_ABBREVIATIONS = {
    "TORNILLO": "TORN.",
    "CABEZA": "CAB.",
    "HEXAGONAL": "HEXAG.",
    "RODAMIENTO": "ROD.",
    "NEUMATICA": "NEUM.",
    "HIDRAULICA": "HIDR.",
}


def _abbreviate(text: str, rng: random.Random) -> str:
    """La misma descripción escrita con las abreviaturas de la casa."""
    if rng.random() < 0.4:
        return deform_text(text, rng)
    palabras = [_ABBREVIATIONS.get(p, p) for p in text.split()]
    return " ".join(palabras)


# ---------------------------------------------------------------------------
# Contactos
# ---------------------------------------------------------------------------

_FIRST = ["Juan", "María", "José", "Ana", "Luis", "Carmen", "Miguel", "Rosa", "Jorge", "Patricia"]
_LAST = ["González", "Rodríguez", "Hernández", "Martínez", "Velásquez", "Peña", "Ramírez", "Sánchez"]
_COMPANY = ["Industrias", "Grupo", "Comercializadora", "Servicios", "Distribuidora"]
_CITIES = ["Puebla", "León", "Querétaro", "Monterrey", "Guadalajara", "Toluca"]


def generate_contacts(n: int, seed: int = DEFAULT_SEED) -> Sample:
    """Clientes: nombres propios, con las confusiones fonéticas del español."""
    rng = random.Random(seed)
    sample = Sample(
        domain="contacts",
        columns=[
            "id", "identificador_fiscal", "nombre", "correo",
            "telefono", "ciudad", "alta",
        ],
    )
    next_id = 1

    while len(sample.rows) < n:
        es_empresa = rng.random() < 0.4
        if es_empresa:
            nombre = f"{rng.choice(_COMPANY)} {rng.choice(_LAST)} SA de CV"
        else:
            nombre = f"{rng.choice(_FIRST)} {rng.choice(_LAST)} {rng.choice(_LAST)}"

        rfc = _tax_id(rng)
        base = {
            "id": str(next_id),
            "identificador_fiscal": rfc,
            "nombre": nombre,
            "correo": _email(nombre, rng),
            "telefono": _phone(rng),
            "ciudad": rng.choice(_CITIES),
            "alta": _date(rng, rng.randint(2015, 2025)),
        }
        sample.rows.append(base)
        next_id += 1

        roll = rng.random()
        if roll < 0.12 and len(sample.rows) < n:
            gemelo = {
                **base,
                "id": str(next_id),
                "nombre": _misspell(nombre, rng),
                "correo": base["correo"] if rng.random() < 0.6 else "",
                "telefono": base["telefono"] if rng.random() < 0.5 else _phone(rng),
                "alta": _date(rng, rng.randint(2015, 2025)),
            }
            sample.rows.append(gemelo)
            sample.seeded.append(
                SeededPair(base["id"], gemelo["id"], "duplicado", "mismo cliente escrito distinto")
            )
            next_id += 1
        elif roll < 0.18 and len(sample.rows) < n and not es_empresa:
            # Padre e hijo: mismo nombre, distinta persona.
            hijo = {
                **base,
                "id": str(next_id),
                "identificador_fiscal": _tax_id(rng),
                "nombre": nombre + " JR",
                "correo": _email(nombre + " jr", rng),
                "telefono": _phone(rng),
            }
            sample.rows.append(hijo)
            sample.seeded.append(
                SeededPair(base["id"], hijo["id"], "trampa", "mismo nombre, otra persona")
            )
            next_id += 1

    sample.rows = sample.rows[:n]
    sample.seeded = _keep_present(sample)
    return sample


def _tax_id(rng: random.Random) -> str:
    letras = "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(4))
    return f"{letras}{rng.randint(700101, 991231)}{rng.choice('ABCDEFGHIJ')}{rng.randint(10, 99)}"


def _email(nombre: str, rng: random.Random) -> str:
    limpio = _strip_accents(nombre).lower().replace("ñ", "n").replace(" ", ".")
    return f"{limpio[:24]}@{rng.choice(['ejemplo.com', 'correo.mx', 'empresa.mx'])}"


def _phone(rng: random.Random) -> str:
    return rng.choice(["{} {} {}", "({}) {}-{}", "{}-{}-{}"]).format(
        rng.randint(222, 999), rng.randint(100, 999), rng.randint(1000, 9999)
    )


#: Confusiones que de verdad ocurren al capturar nombres en español.
_MISSPELLINGS = [("z", "s"), ("v", "b"), ("ll", "y"), ("j", "g"), ("h", "")]


def _misspell(nombre: str, rng: random.Random) -> str:
    texto = _strip_accents(nombre) if rng.random() < 0.6 else nombre
    if rng.random() < 0.7:
        origen, destino = rng.choice(_MISSPELLINGS)
        texto = texto.replace(origen, destino).replace(origen.upper(), destino.upper())
    return texto.upper() if rng.random() < 0.4 else texto


# ---------------------------------------------------------------------------
# Bibliografía
# ---------------------------------------------------------------------------

_TITLES = [
    "Introducción a los sistemas de información",
    "Estadística aplicada a la ingeniería",
    "Manual de control de calidad",
    "Fundamentos de logística industrial",
    "Análisis de datos con Python",
    "Historia económica de México",
    "Gestión de inventarios",
    "Métodos numéricos para ingenieros",
]
_AUTHORS = [
    "Ramírez, Ana", "Gutiérrez, Luis", "Fernández, María", "Ortega, Jorge",
    "Salinas, Carmen", "Del Río, Pedro",
]
_PUBLISHERS = ["Limusa", "Trillas", "McGraw-Hill", "Fondo de Cultura", "Pearson"]


def generate_bibliography(n: int, seed: int = DEFAULT_SEED) -> Sample:
    """Libros: el ISBN identifica, el año distingue ediciones."""
    rng = random.Random(seed)
    sample = Sample(
        domain="bibliography",
        columns=["id", "isbn", "titulo", "autor", "anio", "editorial", "alta"],
    )
    next_id = 1

    while len(sample.rows) < n:
        titulo = rng.choice(_TITLES)
        anio = rng.randint(1995, 2024)
        isbn = _isbn(rng)
        base = {
            "id": str(next_id),
            "isbn": isbn,
            "titulo": titulo,
            "autor": rng.choice(_AUTHORS),
            "anio": str(anio),
            "editorial": rng.choice(_PUBLISHERS),
            "alta": _date(rng, rng.randint(2015, 2025)),
        }
        sample.rows.append(base)
        next_id += 1

        roll = rng.random()
        if roll < 0.12 and len(sample.rows) < n:
            gemelo = {
                **base,
                "id": str(next_id),
                "isbn": _format_isbn(isbn, rng),
                "titulo": deform_text(titulo, rng),
                "alta": _date(rng, rng.randint(2015, 2025)),
            }
            sample.rows.append(gemelo)
            sample.seeded.append(
                SeededPair(base["id"], gemelo["id"], "duplicado", "mismo libro recatalogado")
            )
            next_id += 1
        elif roll < 0.20 and len(sample.rows) < n:
            # Otra edición: mismo título y autor, otro año y otro ISBN.
            edicion = {
                **base,
                "id": str(next_id),
                "isbn": _isbn(rng),
                "anio": str(min(anio + rng.randint(2, 8), 2025)),
            }
            sample.rows.append(edicion)
            sample.seeded.append(
                SeededPair(base["id"], edicion["id"], "trampa", "otra edición")
            )
            next_id += 1

    sample.rows = sample.rows[:n]
    sample.seeded = _keep_present(sample)
    return sample


def _isbn(rng: random.Random) -> str:
    return f"978-{rng.randint(0, 9)}-{rng.randint(100, 999)}-{rng.randint(10000, 99999)}-{rng.randint(0, 9)}"


def _format_isbn(isbn: str, rng: random.Random) -> str:
    """El mismo ISBN con o sin guiones, que es como aparece en la vida real."""
    return rng.choice([isbn, isbn.replace("-", ""), isbn.replace("-", " ")])


# ---------------------------------------------------------------------------


def _date(rng: random.Random, year: int) -> str:
    return f"{year}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"


def _keep_present(sample: Sample) -> list[SeededPair]:
    """Descarta las parejas cuyo segundo miembro quedó fuera al recortar a n filas."""
    presentes = {row["id"] for row in sample.rows}
    return [p for p in sample.seeded if p.left in presentes and p.right in presentes]


#: Los cuatro dominios, por nombre.
DOMAINS: dict[str, Callable[..., Sample]] = {
    "retail": generate_retail,
    "industrial": generate_industrial,
    "contacts": generate_contacts,
    "bibliography": generate_bibliography,
}


def generate(domain: str, n: int, seed: int = DEFAULT_SEED) -> Sample:
    """Genera un catálogo del dominio pedido."""
    try:
        generador = DOMAINS[domain]
    except KeyError:
        raise ValueError(
            f"No hay generador para '{domain}'. Disponibles: {', '.join(sorted(DOMAINS))}"
        ) from None
    return generador(n, seed)
