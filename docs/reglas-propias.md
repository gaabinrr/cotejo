# Reglas propias

El conocimiento específico de tu dominio no tiene por qué vivir en este paquete. Escribes un
archivo suelto, lo declaras en tu perfil, y tus reglas quedan en el mismo catálogo que las
incluidas —con su documentación, sus parámetros y su sitio en la interfaz gráfica.

No hay que bifurcar el repositorio ni tocar una línea de Cotejo.

> [!WARNING]
> **Un perfil que declara `plugins:` ejecuta ese archivo de Python al abrirse.**
>
> Es lo que hace cualquier sistema de complementos, y es la única forma de que
> tus reglas existan. Pero tiene una consecuencia que conviene tener presente: un
> `.yaml` deja de ser un archivo inerte de configuración y pasa a ser algo que
> corre código con tus permisos.
>
> En la práctica: **trata un perfil ajeno con el mismo cuidado que un `.py`
> ajeno.** Si alguien te pasa un perfil, ábrelo y mira si tiene `plugins:` antes
> de usarlo; `cotejo validate perfil.yaml` te dice qué archivos importaría. Con
> los perfiles que escribes tú, o los cuatro incluidos —que no usan complementos—,
> no hay nada que pensar.

---

## Los cinco tipos de regla

| Familia | Firma | Qué hace |
|---|---|---|
| **Normalizador** | `(value: str, **params) -> str` | Transforma un valor antes de compararlo |
| **Extractor** | `(value: str, **params) -> list[str]` | Saca rasgos estructurados del valor normalizado |
| **Comparador** | `(a, b, **params) -> float` | Mide el parecido, de 0.0 a 1.0 |
| **Veto** | `(left: Record, right: Record, **params) -> VetoResult` | Descarta el par |
| **Bloqueador** | `(record: Record, **params) -> list[str]` | Genera claves para no comparar todo con todo |

---

## Un archivo de reglas

```python
"""Reglas del catálogo de ropa."""

import re

from cotejo import VetoResult, extractor, normalizer, veto


@normalizer("normalizar_talla")
def normalizar_talla(value: str) -> str:
    """Unifica las formas de escribir una talla.

    CH, Ch, chica y S acaban todas en S.
    """
    equivalencias = {
        "EXTRA CHICA": "XS", "XCH": "XS", "XS": "XS",
        "CHICA": "S", "CH": "S", "S": "S",
        "MEDIANA": "M", "MED": "M", "M": "M",
        "GRANDE": "L", "G": "L", "L": "L",
    }
    return equivalencias.get(value.strip().upper(), value.strip().upper())


@extractor("codigo_lote")
def codigo_lote(value: str, prefijo: str = "LOTE") -> list[str]:
    """Extrae los códigos de lote con el formato de la casa: LOTE AB1234."""
    return re.findall(rf"{re.escape(prefijo)}\s*([A-Z]{{2}}\d{{4}})", value.upper())


@veto("talla_diferente")
def talla_diferente(left, right, column: str = "talla") -> VetoResult:
    """Descarta el par cuando ambos registros traen talla y no coinciden.

    Dos prendas idénticas en distinta talla son artículos distintos, por más que
    su descripción y su referencia sean las mismas.
    """
    a, b = left.norm(column), right.norm(column)
    if a and b and a != b:
        return VetoResult(True, f"talla {a} distinta de {b}", rule="talla_diferente")
    return VetoResult(False, rule="talla_diferente")
```

Y en el perfil, con la ruta relativa al propio archivo:

```yaml
plugins: [reglas_propias.py]

fields:
  - { column: talla, role: attribute, normalize: [trim, uppercase, normalizar_talla] }

vetoes:
  - { rule: talla_diferente, params: { column: talla } }
```

Los archivos de `plugins` se importan **antes** de validar el perfil, así que tus nombres ya
están en el catálogo cuando se comprueban.

El ejemplo completo y ejecutable está en [`examples/reglas_propias.py`](../examples/reglas_propias.py)
y [`examples/perfil_propio.yaml`](../examples/perfil_propio.yaml).

---

## Qué gana la regla por estar registrada

El catálogo guarda la firma y el docstring de cada regla, y de ahí sale todo lo demás:

- **`cotejo rules`** la lista con su descripción y sus parámetros.
- **La interfaz gráfica** construye su formulario preguntándole al catálogo qué parámetros admite
  y de qué tipo son. Una casilla para un `bool`, un control numérico para un `int`, un campo de
  texto para una lista. Tu regla aparece en la ventana sin que nadie escriba código de interfaz.
- **La validación de perfiles** reconoce el nombre y deja de protestar.
- **`tools/build_docs.py`** la incluye en la documentación generada.

Por eso el docstring importa: la primera línea es lo que la gente lee al elegir la regla.

---

## Cómo escribirlas bien

**Un docstring que diga qué hace, no cómo.** La primera línea aparece en la lista de reglas y en
la interfaz. «Descarta el par cuando ambos traen talla y no coinciden» es útil; «compara tallas»
no dice nada.

**Parámetros con valor por omisión.** Todo lo que pueda variar entre catálogos va como parámetro,
y con un valor razonable por defecto. La interfaz lo convierte en un control automáticamente.

**Prudencia con los datos faltantes.** La convención de los vetos incluidos es actuar **solo si
ambos registros traen el dato**. Descartar porque a uno le falta información esconde duplicados
reales, y quien revisa nunca se entera de lo que no vio.

**Simetría.** Comparar A con B debe dar lo mismo que comparar B con A. La suite lo comprueba para
los vetos incluidos; comprueba también los tuyos.

**Explica el veto.** `VetoResult(True, motivo)` — ese motivo se muestra en la revisión y en el
resumen. Un veto que se activa sin decir por qué es un número mágico con otro nombre.

**Devuelve listas de cadenas en los extractores.** La uniformidad del tipo de salida es lo que
hace que todo lo posterior —bloqueo, comparadores, vetos— funcione sin casos especiales.

---

## Cómo probarlas

Tus reglas son funciones normales: pruébalas como tales.

```python
from cotejo import load_plugins
from cotejo.core.registry import NORMALIZERS, VETOES
from cotejo.core.model import Record

load_plugins(["reglas_propias.py"])


def test_las_tallas_se_unifican():
    assert NORMALIZERS.call("normalizar_talla", "chica") == "S"
    assert NORMALIZERS.call("normalizar_talla", "CH") == "S"


def test_dos_tallas_distintas_descartan_el_par():
    a = Record(key="1", normalized={"talla": "S"})
    b = Record(key="2", normalized={"talla": "L"})
    assert VETOES.call("talla_diferente", a, b, column="talla").applies


def test_si_falta_la_talla_no_se_descarta():
    a = Record(key="1", normalized={"talla": "S"})
    b = Record(key="2", normalized={"talla": ""})
    assert not VETOES.call("talla_diferente", a, b, column="talla").applies
```

Para probar el efecto sobre el resultado completo, genera un catálogo con la respuesta conocida y
mide antes y después de añadir tu regla:

```bash
cotejo evaluate mi_perfil.yaml prueba.csv
```

Si la recuperación sube y las trampas siguen en cero, la regla aporta. Si las trampas suben,
estás juntando cosas que no debías.

---

## Sustituir una regla incluida

Se puede, y a veces es lo correcto: tu dominio puede necesitar otra forma de canonicalizar
códigos. Hay que decirlo explícitamente, para que nunca ocurra por accidente:

```python
@normalizer("strip_accents", replace=True)
def strip_accents(value: str) -> str:
    """Nuestra versión: conserva la eñe y la diéresis."""
    ...
```

Sin `replace=True`, registrar un nombre que ya existe es un error. Es deliberado: dos reglas
distintas con el mismo nombre producirían resultados que dependen del orden de importación, y eso
es un problema muy difícil de encontrar.

---

## Referencias

- [`reglas.md`](reglas.md) — el catálogo completo con ejemplos verificados
- [`escribir-un-perfil.md`](escribir-un-perfil.md) — dónde encaja cada regla en un perfil
- [`arquitectura.md`](arquitectura.md) — el diseño del catálogo, en la sección 6
