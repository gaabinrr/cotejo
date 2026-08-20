# Cotejo — Arquitectura

> **Cotejo** *(nombre de trabajo)* — motor genérico de detección de duplicados y
> búsqueda por similitud sobre datos tabulares, con heurísticas definidas por el
> usuario según su dominio. Aplicación de escritorio en Python.
>
> Documento de arquitectura · v1 · 2026-08-14

---

## 1. Qué es y qué no es

El proyecto nace de un sistema real construido en Excel/VBA para detectar materiales
duplicados en el catálogo de una planta automotriz. Ese sistema funcionaba, pero tenía
tres límites estructurales:

1. Las reglas del dominio estaban **cableadas en el código**: los nombres de columna y
   las abreviaturas del sector vivían dentro de las rutinas, no en una configuración.
2. Los nombres de las columnas estaban **fijos** — el archivo de entrada tenía que
   llamarse y estar formado exactamente como el que exportaba el sistema de gestión.
3. El motor y la interfaz eran **la misma cosa**: las hojas de Excel eran a la vez
   almacenamiento, UI y estructura de datos.

Cotejo conserva las heurísticas —que son la parte valiosa y difícil— y las convierte en
**configuración**. El caso automotriz pasa a ser *un perfil de ejemplo*, no el programa.

### Objetivos

- Que el usuario **declare qué columnas comparar y cómo**, sin tocar código.
- Que las heurísticas se **adapten al contexto**: no es lo mismo un catálogo de refacciones
  industriales que un inventario de abarrotes o una lista de contactos.
- Que cada resultado sea **explicable**: por qué este par es duplicado y este otro no.
- Que el sistema funcione **sin conexión y sin enviar datos a ningún lado**.

### No-objetivos

- No es un servicio web ni una API pública.
- No pretende competir con motores de *record linkage* probabilístico industrial
  (Splink, Zingg). Su nicho es distinto: **reglas explícitas, auditables y editables por
  quien conoce el dominio**, no un modelo estadístico opaco.
- No hace *master data management* ni escribe de vuelta en el sistema origen. Propone;
  la decisión final es humana.

---

## 2. Principios de diseño

| Principio | Consecuencia concreta |
|---|---|
| **El núcleo no sabe de tu dominio** | Ninguna cadena literal de negocio —un prefijo de pieza, el nombre de una columna— vive en `core/`. Todas están en perfiles YAML. |
| **El núcleo no sabe de la interfaz** | `core/` no importa Qt. La GUI es un cliente más; una CLI podría serlo también. |
| **Todo veredicto trae su explicación** | Cada par lleva la lista de señales que sumaron y de vetos que se evaluaron. No hay números mágicos sin origen. |
| **Configuración validada, no adivinada** | El perfil se valida con un schema antes de correr. Un perfil inválido falla al cargar, no a la mitad de un proceso de 20 minutos. |
| **Extensible sin bifurcar** | El usuario puede registrar sus propias reglas en un archivo Python suelto, sin modificar el paquete. |
| **Determinista y reproducible** | Mismo dato + mismo perfil = mismo resultado, siempre. Sin aleatoriedad, sin dependencia del orden de las filas. |

---

## 3. El cambio central: roles de campo

Aquí es donde Cotejo deja de ser "el VBA en Python".

En el sistema original, el código sabía de antemano que había una columna con el código de
la pieza y otra con su descripción, y las trataba por su nombre. En Cotejo el usuario
**asigna un rol semántico a cada columna de su archivo**, y el motor decide qué hacer con
ella según el rol.

### Los roles

| Rol | Significado | Ejemplos | Cómo se compara |
|---|---|---|---|
| `key` | Identificador único de la fila. Obligatorio. | id, RowID, folio | No se compara. Identifica el registro. |
| `code` | Identificador estructurado, legible por máquina. | SKU, part number, ISBN, NºFb, RFC | Normalización agresiva + canonicalización + distancia de edición + tokens compartidos. |
| `text` | Descripción en lenguaje natural. | nombre del producto, descripción, razón social | Tokenización + similitud de conjuntos (Jaccard) o TF-IDF. |
| `attribute` | Atributo discreto que distingue variantes. | color, talla, voltaje, presentación, pieza | **Doble filo**: si coincide confirma, si difiere puede vetar. Configurable. |
| `measure` | Magnitud con unidad. | 355 ML, 40x20 mm, 1/2", M8x40 | Se extrae valor + unidad, se normaliza la unidad y se compara con tolerancia. |
| `quantity` | Cantidad informativa, numérica. | stock, precio, existencias | Informativo o desempate al elegir el registro canónico. |
| `date` | Antigüedad del registro. | fecha de alta, creado | Elige cuál es el registro "original" dentro de un grupo. |
| `partition` | Divide el universo de comparación. | centro, tienda, país, almacén | Solo se comparan registros de la misma partición, o solo de particiones distintas. Configurable. |
| `display` | Solo se muestra en los resultados. | notas, proveedor, enlace | No participa en el cálculo. |

**Ninguno es obligatorio salvo `key`.** Un dataset que solo tenga descripciones funciona:
se apagan las rutas de código y queda la comparación léxica. Un dataset que solo tenga
códigos también. En el sistema original esto eran dos banderas fijas, una por campo; aquí
vale para cualquier combinación de campos, no para dos.

### La configuración de un campo

```yaml
campos:
  - columna: "Descripción del producto"
    rol: text
    normalizacion: [trim, minusculas_a_mayusculas, quitar_acentos, colapsar_espacios]
    comparador: jaccard
    peso: 25
    si_falta: neutral        # neutral | penaliza | descarta_par
```

Un mismo dataset puede tener **varios campos con el mismo rol**: dos códigos (SKU interno
y código de proveedor), tres descripciones (corta, larga, categoría). El motor las trata
todas y cada una aporta su señal.

---

## 4. Vista de capas

```mermaid
flowchart TB
    subgraph GUI["Interfaz — PySide6"]
        W1[Cargar datos]
        W2[Mapeo de campos]
        W3[Ajustes y heurísticas]
        W4[Ejecución]
        W5[Revisión de resultados]
        W6[Buscador]
    end

    subgraph APP["Capa de aplicación"]
        PRJ[Proyecto · estado · deshacer]
        WRK[Workers en hilo aparte]
    end

    subgraph CORE["Núcleo — Python puro, sin dependencias de UI"]
        NRM[Normalización]
        EXT[Extracción de rasgos]
        BLK[Bloqueo / indexado]
        CMP[Comparadores]
        VET[Vetos / discriminadores]
        SCR[Agregación de score]
        CLU[Agrupamiento]
        SRCH[Búsqueda]
        EXP[Explicabilidad]
    end

    subgraph IO["Entrada / salida"]
        RD[Lectores: csv · xlsx · parquet]
        WR[Escritores: xlsx · csv · json · html]
        DB[(Proyecto .cotejo · SQLite)]
    end

    subgraph CFG["Configuración"]
        PROF[Perfiles YAML]
        PLUG[Reglas del usuario]
    end

    GUI --> APP --> CORE
    CORE --> IO
    CFG --> CORE
    PLUG -.registra reglas.-> CORE
```

La regla de oro: **las flechas nunca apuntan hacia arriba**. `core/` no importa nada de
`gui/`. Eso permite probar todo el motor sin abrir una ventana, y sustituir la interfaz
más adelante sin tocar la lógica.

---

## 5. Flujo de datos

```mermaid
flowchart LR
    A[Archivo del usuario] --> B[Lector]
    B --> C{Mapeo de roles}
    C --> D[Normalización por campo]
    D --> E[Extracción de rasgos]
    E --> F[Bloqueo: generar candidatos]
    F --> G[Vetos duros]
    G -->|sobrevive| H[Comparadores → señales]
    G -->|vetado| X[Descartado con motivo]
    H --> I[Agregación de score]
    I --> J{score ≥ umbral}
    J -->|sí| K[Par candidato]
    J -->|no| X
    K --> L[Agrupamiento]
    L --> M[Revisión humana]
    M --> N[Exportación + decisiones guardadas]
```

Nótese que **los vetos van antes que el cálculo del score**, igual que en el sistema
original. Es una decisión deliberada: son baratos, eliminan la mayoría de candidatos y
evitan calcular distancias de edición sobre pares que ya sabemos que no son duplicados.

### Tres modos, un solo motor

| Modo | Qué compara | Equivale en el VBA a |
|---|---|---|
| `deduplicar` | Un dataset contra sí mismo | La detección de duplicados internos |
| `cruzar` | Dataset A contra dataset B | La importación de una base externa y su cotejo |
| `buscar` | Consultas puntuales contra un dataset indexado | La búsqueda puntual en el catálogo |

Los tres usan exactamente el mismo pipeline. Lo único que cambia es qué se indexa y de
dónde salen los candidatos. En el sistema original eran tres rutinas separadas, cada una
con su propia copia de las reglas de normalización.

> **Implementado.** `Engine.deduplicate`, `Engine.link` y `Engine.search`; en la consola,
> `cotejo run`, `cotejo link` y `cotejo search`; en la aplicación, un selector en el primer
> paso. El recorrido está en [`buscar-en-otro-catalogo.md`](buscar-en-otro-catalogo.md).

---

## 6. El núcleo

### 6.1 Contratos

Cinco tipos de pieza extensible, cada una con una firma estable:

```python
# Normalizador: transforma un valor de texto
def normalizador(valor: str, **params) -> str

# Extractor: obtiene rasgos estructurados de un valor ya normalizado
def extractor(valor: str, **params) -> list[str] | dict

# Comparador: mide parecido entre dos valores → 0.0 a 1.0
def comparador(a: str, b: str, **params) -> float

# Veto: decide si un par debe descartarse de plano
def veto(a: Registro, b: Registro, **params) -> VetoResult   # (aplica, motivo)

# Bloqueador: genera claves de agrupación para reducir comparaciones
def bloqueador(registro: Registro, **params) -> list[str]
```

### 6.2 Registry

Todas se registran con un decorador. Esto es lo que permite que el usuario añada las
suyas sin tocar el paquete:

```python
from cotejo import registrar_veto, VetoResult

@registrar_veto("talla_distinta")
def talla_distinta(a, b, campo="talla"):
    va, vb = a.attr(campo), b.attr(campo)
    if va and vb and va != vb:
        return VetoResult(True, f"talla {va} ≠ {vb}")
    return VetoResult(False)
```

Y en el perfil:

```yaml
vetos:
  - regla: talla_distinta
    params: { campo: "Talla" }
```

Cotejo carga automáticamente los `.py` que encuentre en la carpeta `reglas/` del proyecto
del usuario. **No hay que hacer fork del repositorio para adaptar el sistema.**

### 6.3 Normalización

Cada regla es atómica y se declara por campo, en orden. Las incluidas cubren lo que ya
estaba en el VBA, más algunas nuevas:

| Regla | Qué hace |
|---|---|
| `trim` | Espacios al inicio y final |
| `colapsar_espacios` | Múltiples espacios → uno |
| `quitar_invisibles` | ZWSP, ZWNJ, ZWJ, BOM, NBSP |
| `unificar_guiones` | Todos los guiones Unicode → `-` ASCII |
| `unificar_comillas` | Comillas tipográficas → ASCII |
| `quitar_acentos` | Transliteración a ASCII |
| `mayusculas` | UPPERCASE |
| `coma_decimal_a_punto` | `8,7` → `8.7` solo entre dígitos |
| `separador_a_espacio` | `_`, `#`, `/` → espacio (configurable cuáles) |
| `punto_contextual` | Punto que no está entre dígitos → espacio |
| `fusionar_segmentos_alfanumericos` | `39-D-1301` → `39D1301`, pero `AC-DC` se conserva |
| `quitar_simbolo_grado` | `135°` → `135` |
| `expandir_abreviaturas` | Diccionario del usuario: `P/` → `PARA`, `TORN` → `TORNILLO` |
| `quitar_stopwords` | Lista por idioma o propia |

**Cada regla es opcional y ordenable.** El perfil industrial activa
`separador_a_espacio` con `#`; el perfil de un catálogo de libros no, porque ahí el `#`
puede ser significativo.

#### `explain()` — normalización trazable

La firma real de la normalización devuelve, si se le pide, la traza completa:

```python
resultado = normalizar("Jugo Del Valle 6 pzas 355ml", perfil, traza=True)
```

```
entrada                        "Jugo Del Valle 6 pzas 355ml"
  01 trim                    →  "Jugo Del Valle 6 pzas 355ml"
  02 mayusculas              →  "JUGO DEL VALLE 6 PZAS 355ML"
  03 quitar_acentos          →  (sin cambio)
  04 colapsar_espacios       →  (sin cambio)
salida                         "JUGO DEL VALLE 6 PZAS 355ML"

rasgos extraídos
  tokens        ["JUGO", "VALLE", "PZAS"]        (2 stopwords descartadas)
  medidas       ["355 ML"]
  cantidades    ["6"]
  ⚠ 'medidas' y 'cantidades' tienen vetos activos en este perfil
```

Esto responde a la pregunta de cómo documentar una normalización agresiva: **no se
documenta en prosa, se demuestra sobre el dato de quien la va a usar**. Va en el README,
en los tests y como pantalla de la interfaz.

### 6.4 Extracción de rasgos

Generalización de lo que la rutina de preparación hacía a mano, pero declarativa:

| Extractor | Produce | Ejemplo |
|---|---|---|
| `tokens` | Conjunto de palabras significativas | `["TORNILLO", "CABEZA", "HEXAGONAL"]` |
| `tokens_numericos` | Tokens que contienen dígitos, con ceros iniciales normalizados | `["M8", "40", "6203"]` |
| `codigos_canonicos` | Código sin separadores + marca de si venía separado | `M-066-68` → `M06668` (separado) |
| `medidas` | Valor + unidad normalizada | `["355 ML", "40x20 MM"]` |
| `identificadores_fuertes` | Tokens largos con dígitos, excluyendo medidas | `["4210208987"]` |
| `bloque_principal` | Primera palabra descriptiva significativa | `"TORNILLO"` |
| `segmentos` | División por separadores estructurales | `["N230","026","01","01","02","04"]` |
| `patron_usuario` | Regex con grupos nombrados definida en el perfil | lo que haga falta |

El último es la válvula de escape: si el dominio del usuario tiene una estructura que
Cotejo no anticipó, la declara con una expresión regular en el perfil y el resto del
motor la trata como cualquier otro rasgo.

### 6.5 Bloqueo

Sin bloqueo, comparar cien mil registros son cinco mil millones de pares. El bloqueo genera
claves; solo se comparan registros que comparten al menos una clave.

| Bloqueador | Clave |
|---|---|
| `prefijo` / `sufijo` / `medio` | N caracteres del campo |
| `token` | Índice invertido por token |
| `rasgo` | Índice invertido por rasgo extraído (identificadores, códigos canónicos) |
| `fonetico` | Metaphone / Soundex — útil para nombres de personas |
| `ngramas` | Trigramas — robusto ante errores de captura |
| `exacto` | Valor completo — para campos de partición |

Se pueden combinar varios; un par es candidato si comparte clave en **cualquiera** de
ellos. Los bloques que superan un tamaño máximo se descartan y se reportan (igual que la
hoja `GRUPOS_DESCARTADOS` del sistema original) — un bloque de 5 000 registros no aporta
información, solo cuesta tiempo.

### 6.6 Comparadores

| Comparador | Para qué rol | Devuelve |
|---|---|---|
| `exacto` | cualquiera | 1.0 o 0.0 |
| `levenshtein` | code | Similitud normalizada 0–1 |
| `jaro_winkler` | text corto, nombres | 0–1, favorece prefijos iguales |
| `jaccard` | text | Intersección / unión de tokens |
| `coseno_tfidf` | text largo | Pondera tokens raros — "HEXAGONAL" pesa más que "TORNILLO" |
| `token_compartido` | code compuesto | ¿Comparten algún token ≥ N chars? |
| `codigo_canonico` | code | ¿Son el mismo código escrito distinto? |
| `numerico_tolerancia` | quantity, measure | Diferencia relativa dentro de un margen |
| `subconjunto` | text | ¿Uno está contenido en el otro? |

`coseno_tfidf` es una adición sobre el sistema original que vale la pena: en el VBA,
Jaccard trataba igual a todos los tokens, lo que hacía que descripciones genéricas
inflaran el parecido. Por eso hizo falta el mecanismo `MULTI_FAB` (marcar como genérico
todo texto que apareciera ≥30 veces). Con TF-IDF ese ajuste sale gratis y de forma
continua, no por umbral.

### 6.7 Vetos — el diferenciador del proyecto

Un veto anula el par sin importar cuánto puntaje haya acumulado. Es la traducción
generalizada de los discriminadores que el sistema original aplicaba uno por uno, y es
lo que separa a Cotejo de una librería de *fuzzy matching* cualquiera: **el
conocimiento de dominio suele estar en saber qué NO es duplicado**.

| Veto | Regla | Caso que resuelve |
|---|---|---|
| `token_numerico_exclusivo` | Ambos lados tienen tokens numéricos propios que el otro no tiene | `66-30D 397374` vs `66-30D 397373` |
| `divergencia_segmento_numerico` | Misma estructura, difieren en exactamente un segmento puramente numérico | `ABC-100` vs `ABC-200` · `XXX XXX 6` vs `XXX XXX 8` |
| `sufijo_secuencial` | Difieren en un dígito final, por sustitución o inserción | `T102` vs `T103` · `T1` vs `T10` |
| `atributo_distinto` | Ambos tienen el atributo X y no coincide | talla, color, voltaje, `PZA#`, `POS#` |
| `medida_distinta` | Ambos tienen medida extraída y difiere fuera de tolerancia | `355 ML` vs `600 ML` |
| `unidad_distinta` | Misma cifra, distinta unidad | `500 G` vs `500 KG` |
| `palabras_bloqueadas` | Alguno contiene una palabra de la lista negra | `SEGUN DIBUJO`, `PENDIENTE`, `NO USAR` |
| `tokens_protegidos` | Tokens que nunca deben fusionarse si difieren | multipack: `6`, `8`, `12`, `24` |
| `particion_distinta` | Registros de particiones que no deben cruzarse | dos tiendas distintas |
| `regex_usuario` | Patrón propio | lo que el dominio pida |

Y su contraparte, los **rescates**: condiciones que neutralizan un veto cuando hay
evidencia suficientemente fuerte en otro lado. En el sistema original era un caso especial
escrito a mano; aquí se declara:

```yaml
rescates:
  - si_señales: [identificador_fuerte, medida_identica]
    neutraliza: [token_numerico_exclusivo, divergencia_texto]
    motivo: "código y medida coinciden — la divergencia textual es de redacción"
```

### 6.8 Agregación del score

Dos modos, elegibles en el perfil:

**Aditivo** (el del sistema actual, transparente y fácil de razonar):
```yaml
puntaje:
  modo: aditivo
  señales:
    - { comparador: levenshtein, campo: sku,     umbral: 0.85, puntos: 60 }
    - { comparador: token_compartido, campo: sku,              puntos: 50 }
    - { comparador: jaccard, campo: descripcion, umbral: 0.60, puntos: 25 }
  bonos:
    - { si_señales_activas: 2, puntos: 8 }
    - { si_señales_activas: 3, puntos: 5 }
  tope: 100
```

**Evidencia ponderada** (normaliza a 0–100 y no depende de que los pesos sumen bien):
```yaml
puntaje:
  modo: evidencia
  pesos: { sku: 0.5, descripcion: 0.3, medidas: 0.2 }
```

En ambos casos, el resultado de un par no es un número suelto sino un objeto explicable:

```
Par #4471   score 92   REVISAR
  ✓ levenshtein(sku)        0.94  → +60
  ✓ token_compartido(sku)         → +50
  ✗ jaccard(descripcion)    0.18  →   0    (por debajo del umbral 0.60)
  ✓ bono 2 señales                → +8
  tope aplicado: 100 → 92 tras ajuste por texto divergente (−10)
  vetos evaluados: 9 · ninguno aplicó
```

### 6.9 Agrupamiento

Componentes conexos del grafo de pares (Union-Find), más las salvaguardas que ya
demostraron ser necesarias:

- **Re-agrupamiento**: un grupo con más de N miembros se recalcula usando solo los pares
  de alta confianza, lo que rompe las cadenas de transitividad débil.
- **Descarte de familias**: si tras re-agrupar el sub-grupo sigue siendo grande, es una
  familia de producto (variantes que se parecen entre sí), no un conjunto de duplicados.
  Se descarta con motivo registrado.
- **Elección del canónico**: por fecha más antigua, o por mayor existencia, o por campo
  designado. Configurable — en el VBA era siempre la fecha.

---

## 7. El perfil

Un perfil es un archivo YAML. Es **el producto principal del usuario**: el motor es
genérico, el perfil es su conocimiento del dominio hecho explícito y versionable.

```yaml
# ==========================================================
# perfil: inventario_abarrotes
# ==========================================================
meta:
  nombre: inventario_abarrotes
  descripcion: >
    Catálogo de tienda. El código de referencia se repite entre presentaciones
    del mismo producto, así que el tamaño y el multipack son los discriminadores
    reales, no el código.
  autor: Gabino Ruiz
  version: 1.0

modo: deduplicar

campos:
  - { columna: "id",            rol: key }
  - { columna: "Referencia",    rol: code,      normalizacion: [trim, mayusculas, unificar_guiones] }
  - { columna: "Descripción",   rol: text,      normalizacion: [trim, mayusculas, quitar_acentos, colapsar_espacios] }
  - { columna: "Marca",         rol: attribute, politica: confirma }
  - { columna: "Presentación",  rol: measure }
  - { columna: "Existencia",    rol: quantity }
  - { columna: "Alta",          rol: date }
  - { columna: "Tienda",        rol: partition, alcance: entre_particiones }

extraccion:
  medidas:
    unidades: [ML, L, G, GR, KG, PZ, PZAS, OZ, LB]
    equivalencias: { LT: L, GRS: G, PIEZAS: PZ }
  tokens_numericos: { min_longitud: 1 }

bloqueo:
  - { tipo: token,  campo: "Descripción" }
  - { tipo: prefijo, campo: "Referencia", n: 4 }
  max_tamano_bloque: 500

vetos:
  - { regla: medida_distinta,   params: { tolerancia: 0.0 } }
  - { regla: unidad_distinta }
  - { regla: divergencia_segmento_numerico }
  - { regla: tokens_protegidos, params: { tokens: ["6", "8", "12", "24"] } }
  - { regla: atributo_distinto, params: { campo: "Marca" } }

puntaje:
  modo: aditivo
  señales:
    - { comparador: levenshtein,  campo: "Referencia",  umbral: 0.90, puntos: 55 }
    - { comparador: coseno_tfidf, campo: "Descripción", umbral: 0.55, puntos: 35 }
    - { comparador: exacto,       campo: "Marca",                     puntos: 10 }
  tope: 100

umbrales:
  duplicado_seguro: 90
  revisar: 70
  minimo_reporte: 55

agrupamiento:
  max_miembros: 4
  umbral_reagrupamiento: 88
  canonico_por: date_mas_antigua
```

### Perfiles incluidos como ejemplo

| Perfil | Dominio | Qué demuestra |
|---|---|---|
| `catalogo_industrial` | Refacciones y materiales de planta | Reproduce el comportamiento del sistema VBA original: códigos compuestos, `PZA#`/`POS#`, identificadores fuertes, dimensiones. Es la prueba de que el motor genérico cubre el caso complejo del que nació. |
| `inventario_abarrotes` | Retail | Medidas y multipacks como discriminadores; el código se repite entre presentaciones. |
| `contactos_crm` | Clientes / proveedores | Bloqueo fonético, Jaro-Winkler para nombres, normalización de RFC y teléfono. |
| `bibliografia` | Libros / publicaciones | ISBN canónico, título con TF-IDF, autor y año como atributos. |

Cuatro perfiles sobre el mismo motor es la mejor demostración posible de que la
arquitectura es genérica de verdad, y no genérica de nombre.

---

## 8. La interfaz

PySide6 (Qt). Aplicación de escritorio, sin servidor, sin conexión.

```mermaid
flowchart LR
    P1[1 · Datos] --> P2[2 · Mapeo de campos]
    P2 --> P3[3 · Ajustes]
    P3 --> P4[4 · Ejecución]
    P4 --> P5[5 · Revisión]
    P5 --> P6[6 · Exportar]
    P3 -.-> LAB[Laboratorio de reglas]
    P4 -.-> BUS[Buscador]
```

### 1 · Datos
Cargar CSV / XLSX / Parquet. Vista previa. Perfilado automático de cada columna: tipo
inferido, valores nulos, cardinalidad, longitud media, muestra de valores. Ese perfilado
alimenta la sugerencia de roles del paso siguiente.

### 2 · Mapeo de campos
Una fila por columna del archivo, con un desplegable de rol y otro de estrategia de
comparación. **Cotejo propone un mapeo inicial** analizando los datos: alta cardinalidad
y patrón alfanumérico → `code`; texto largo con espacios → `text`; pocos valores
distintos → `attribute`; parseable como fecha → `date`. El usuario corrige lo que haga
falta. Esta pantalla es la respuesta directa a *"que el usuario pueda colocar los campos
que va a comparar, si tiene descripción del producto"*.

### 3 · Ajustes
Tres pestañas:
- **Normalización** — casillas por regla, reordenables, con vista previa en vivo sobre una
  muestra real del archivo cargado.
- **Heurísticas** — los vetos disponibles, cada uno con su descripción en lenguaje llano,
  sus parámetros y un contador de cuántos pares descartaría sobre una muestra.
- **Umbrales** — los rangos de coincidencia (seguro / revisar / mínimo) con un histograma
  de los scores de la muestra debajo, para que el usuario vea dónde está cortando en
  lugar de adivinar.

### Laboratorio de reglas
La pantalla que hace único al proyecto. Dos campos de texto: pegas dos valores y el
sistema muestra, paso a paso, la normalización de cada uno, los rasgos extraídos, cada
señal con su puntaje y cada veto con su veredicto. Sirve para tres cosas: entender el
sistema, depurar un perfil, y demostrar en una entrevista cómo funciona por dentro.

### 4 · Ejecución
Barra de progreso por fase, cancelable, con el conteo de pares evaluados y descartados
por cada veto en tiempo real. Corre en un `QThread`; el núcleo emite eventos de progreso
mediante un callback simple, **sin conocer Qt**.

### 5 · Revisión
Los grupos, con el registro canónico destacado y los candidatos ordenados por score.
Cada fila muestra su porcentaje y, al desplegarla, su explicación completa. Botones
**Confirmar / Rechazar / Posponer** por par.

### 6 · Buscador
Modo consulta: pegar una lista de artículos y buscar sus equivalentes en la base
indexada, con los mismos controles de Top-N y score mínimo. Cubre lo que antes eran dos
rutinas distintas, la de búsqueda interna y la de cotejo contra una base externa.

---

## 9. Persistencia

Un proyecto es un archivo `.cotejo` — una base SQLite con:

| Tabla | Contenido |
|---|---|
| `meta` | Versión del formato, fechas, perfil usado |
| `fuentes` | Rutas y huella de los archivos cargados |
| `mapeo` | Asignación de roles y estrategias |
| `registros` | Datos normalizados y rasgos extraídos (caché) |
| `pares` | Pares evaluados con score y explicación serializada |
| `grupos` | Agrupamiento resultante |
| `decisiones` | Veredictos humanos: par, verdicto, usuario, fecha, nota |

Guardar los rasgos en caché evita re-normalizar el catálogo entero cada vez que se ajusta un
umbral. Guardar las decisiones habilita lo que sigue.

---

## 10. El bucle de retroalimentación

Cada vez que alguien confirma o rechaza un par, se genera un dato etiquetado. Con eso:

1. **Métricas reales** — precisión y recuperación del perfil sobre lo revisado. Deja de
   ser "creo que funciona bien" y pasa a ser un número.
2. **Ajuste asistido de umbrales** — dónde poner el corte para maximizar la precisión sin
   perder duplicados reales, calculado sobre las decisiones acumuladas.
3. **Detección de reglas faltantes** — si un veto se activa en pares que el humano
   confirmó como duplicados, ese veto está mal calibrado y el sistema lo señala.
4. **Opcional, fase tardía** — un clasificador ligero (regresión logística sobre las
   señales) como *segundo* modo de puntaje, siempre junto al modo de reglas y nunca en
   lugar de él. La explicabilidad no se sacrifica.

Esto es lo que convierte el proyecto de "port de un sistema VBA" a "herramienta que
aprende del uso", y es lo más defendible en una conversación técnica.

---

## 11. Rendimiento

| Decisión | Razón |
|---|---|
| `rapidfuzz` para distancias de edición | Implementación en C++. El paso más lento del sistema original (10–40 min) baja a minutos. |
| `polars` opcional para la carga | Lectura y agrupación varias veces más rápidas que pandas en archivos grandes; `pandas` como respaldo. |
| Normalización vectorizada | Se normaliza la columna completa, no fila por fila. |
| Rasgos calculados una vez | El sistema original acabó precalculando claves para sobrevivir; aquí es parte del diseño y no un parche. |
| Bloqueo con tope de tamaño | Bloques enormes se descartan y se reportan. |
| Multiproceso por bloque | Los bloques son independientes; se reparten entre núcleos. |
| Caché en SQLite | Cambiar un umbral no obliga a recalcular la normalización. |

Meta: 100 000 registros en menos de un minuto en una laptop común.

---

## 12. Pruebas

| Nivel | Qué cubre |
|---|---|
| Unitarias | Cada normalizador, extractor, comparador y veto por separado |
| **Golden** | Entrada → salida esperada, con las formas de escritura que aparecen en un catálogo industrial. Cada regla queda documentada como un caso de prueba con su justificación. |
| Propiedades | Con `hypothesis`: la normalización es idempotente, la similitud es simétrica, el agrupamiento es determinista |
| Integración | Un dataset sintético por perfil, con duplicados sembrados y su respuesta conocida |
| Regresión de perfil | El perfil `catalogo_industrial` debe seguir dando el mismo veredicto en el conjunto de casos de referencia |

Los tests golden son, además, la mejor documentación de las heurísticas: cada uno lleva
un comentario explicando por qué ese par es o no es duplicado. En un portafolio, eso pesa
más que el código.

---

## 13. Estructura del repositorio

```
cotejo/
├── README.md                    ← con el explicador de normalización y capturas
├── LICENSE                      ← MIT
├── pyproject.toml
├── docs/
│   ├── arquitectura.md          ← este documento
│   ├── normalizacion.md         ← cada regla con ejemplos de entrada y salida
│   ├── heuristicas.md           ← cada veto, cuándo usarlo y cuándo no
│   ├── escribir-un-perfil.md    ← guía paso a paso
│   └── reglas-propias.md        ← cómo extender sin bifurcar
├── src/cotejo/
│   ├── core/
│   │   ├── modelo.py            ← Registro, Par, Señal, Veto, Grupo, Explicacion
│   │   ├── registro_reglas.py   ← decoradores y catálogo
│   │   ├── perfil.py            ← schema pydantic + carga y validación
│   │   ├── normalizar/
│   │   ├── extraer/
│   │   ├── bloquear/
│   │   ├── comparar/
│   │   ├── vetar/
│   │   ├── puntuar.py
│   │   ├── agrupar.py
│   │   ├── buscar.py
│   │   ├── explicar.py
│   │   └── motor.py             ← orquestador, emite eventos de progreso
│   ├── io/
│   │   ├── lectores.py
│   │   ├── escritores.py
│   │   ├── perfilado.py         ← análisis de columnas para sugerir roles
│   │   └── proyecto.py          ← SQLite .cotejo
│   ├── perfiles/                ← los cuatro perfiles de ejemplo
│   ├── gui/
│   │   ├── app.py
│   │   ├── vistas/
│   │   ├── widgets/
│   │   └── trabajadores.py      ← QThread, única frontera con Qt
│   └── cli.py                   ← mismo motor, sin ventana
├── ejemplos/
│   └── datos_sinteticos/        ← generador + datasets de demostración
└── tests/
    ├── golden/
    ├── unidad/
    └── integracion/
```

---

## 14. Roadmap

| Fase | Entregable | Por qué en este orden |
|---|---|---|
| **1 · Núcleo** ✅ | Modelo de datos, registry, perfil validado, normalización con `explain()`, extractores, tests golden | Todo lo demás depende de esto. Al terminar, ya hay algo demostrable en consola. |
| **2 · Motor** ✅ | Bloqueo, comparadores, vetos, puntaje, agrupamiento. CLI funcional de punta a punta | Primer resultado real sobre datos reales. |
| **3 · Interfaz** ✅ | Las seis pantallas + laboratorio de reglas | El proyecto se vuelve usable por alguien que no programa. |
| **4 · Perfiles y documentación** ✅ | Los cuatro perfiles de ejemplo, datos sintéticos, README con capturas | El proyecto se vuelve *entendible* por alguien que solo lo va a mirar. |
| **5 · Retroalimentación** ✅ | Revisión persistida, métricas, ajuste asistido de umbrales | La capa que lo distingue de cualquier script de fuzzy matching. |

Cada fase deja algo funcionando y presentable. Si el proyecto se detiene en la fase 3,
sigue siendo un buen proyecto.

---

## 15. Decisiones pendientes

- [ ] Nombre definitivo (`Cotejo` es el nombre de trabajo)
- [ ] `polars` como dependencia principal o solo opcional
- [ ] Idioma del código y la documentación: español, inglés, o código en inglés y docs en
      ambos (recomendable si el portafolio apunta a puestos internacionales)
- [ ] Alcance de la fase 5 — si el clasificador entra o queda como trabajo futuro
