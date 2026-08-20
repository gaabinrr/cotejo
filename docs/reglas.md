# Catálogo de reglas

> Documento generado por `tools/build_docs.py` a partir del catálogo de reglas
> y de los casos golden de `tests/golden/`. No lo edites a mano: edita el
> docstring de la regla o su caso de prueba, y vuelve a generarlo.

Cada ejemplo de esta página está verificado por la suite de pruebas.

## Normalizadores

Transforman un valor antes de compararlo.

### `collapse_spaces`

Convierte cualquier secuencia de espacios en blanco en un solo espacio.

Incluye tabulaciones y saltos de línea, que en datos exportados de sistemas
corporativos aparecen dentro de las celdas con más frecuencia de la que uno
esperaría.

| entrada | resultado | por qué |
|---|---|---|
| `'A    B'` | `'A B'` | el tabulador y los espacios múltiples son ruido |
| `'A\tB\nC'` | `'A B C'` | las celdas exportadas traen saltos de línea dentro |

### `contextual_dot`

Convierte en espacio los puntos que no separan dígitos.

Un punto entre dos cifras es parte del número y se conserva; en cualquier
otra posición es puntuación y separa palabras:

    "NR.39"      -> "NR 39"
    "CILINDRO."  -> "CILINDRO"
    "2.5 MM"     -> "2.5 MM"
    "2.1.7"      -> "2.1.7"

| entrada | resultado | por qué |
|---|---|---|
| `'NR.39'` | `'NR 39'` | punto entre letra y dígito: separa, no decimaliza |
| `'CILINDRO.'` | `'CILINDRO '` | punto final: puntuación |
| `'2.5 MM'` | `'2.5 MM'` | punto entre dígitos: es un decimal, se conserva |
| `'2.1.7'` | `'2.1.7'` | versión con puntos entre dígitos: se conserva entera |

### `decimal_comma_to_dot`

Convierte la coma decimal en punto, solo cuando separa dos dígitos.

Deja intactas las comas que separan elementos de una enumeración:

    "40X8,7"   -> "40X8.7"
    "MM, 84"   -> "MM, 84"

| entrada | resultado | por qué |
|---|---|---|
| `'40X8,7'` | `'40X8.7'` | coma decimal entre dígitos: es un número |
| `'MM, 84'` | `'MM, 84'` | coma seguida de espacio: separa elementos, no decimales |
| `'LJZT,2.7'` | `'LJZT,2.7'` | letra antes de la coma: no es un decimal |

### `expand_abbreviations`

Expande abreviaturas propias del dominio.

Es una de las reglas más rentables y de las más específicas: nadie fuera de
tu organización sabe que ``P/`` significa ``PARA`` o que ``TORN`` es
``TORNILLO``. Por eso vive en el perfil y no en el código:

    { rule: expand_abbreviations,
      params: { mapping: { "P/": "PARA ", "TORN": "TORNILLO" } } }

| parámetro | por omisión | tipo |
|---|---|---|
| `mapping` | `None` | `dict[str, str] \| None` |
| `word_boundary` | `True` | `bool` |

| entrada | resultado | por qué |
|---|---|---|
| `'TORN. P/CILINDRO'` | `'TORNILLO. PARA CILINDRO'` | la barra ya delimita: P/ expande aunque siga una letra |
| `'TORNEADO'` | `'TORNEADO'` | TORN no debe expandir dentro de otra palabra |

### `lowercase`

Pasa todo a minúsculas.

### `merge_alphanumeric_segments`

Une los segmentos de un código partido por guiones, si todos son código.

Resuelve el caso de que el mismo identificador aparezca escrito de formas
distintas según quien lo capturó. Una palabra se fusiona solo si *todos*
sus segmentos parecen código, de manera que las palabras compuestas
sobreviven:

    "39-D-1301"   -> "39D1301"
    "66-38D"      -> "6638D"
    "30-MM"       -> "30-MM"      (MM son dos letras: no es código)
    "MOTOR-BOMBA" -> "MOTOR-BOMBA"

| parámetro | por omisión | tipo |
|---|---|---|
| `separator` | `'-'` | `str` |

| entrada | resultado | por qué |
|---|---|---|
| `'39-D-1301'` | `'39D1301'` | todos los tramos son código: es un identificador partido |
| `'66-38D'` | `'6638D'` | ambos tramos traen dígitos |
| `'30-MM'` | `'30-MM'` | MM son dos letras sin dígito: es una unidad, no código |
| `'MOTOR-BOMBA'` | `'MOTOR-BOMBA'` | palabra compuesta real: no se toca |
| `'AC-DC'` | `'AC-DC'` | siglas de dos letras: no son código partido |

### `regex_replace`

Sustitución por expresión regular, para lo que las demás reglas no cubran.

Es la válvula de escape del sistema: si tu dominio tiene una peculiaridad
que Cotejo no anticipó, la declaras aquí sin escribir código.

| parámetro | por omisión | tipo |
|---|---|---|
| `pattern` | `''` | `str` |
| `replacement` | `''` | `str` |
| `ignore_case` | `False` | `bool` |

### `remove_stopwords`

Elimina palabras vacías, que aparecen en todo y no discriminan nada.

Sin ``words``, usa la lista del idioma indicado. La comparación no
distingue mayúsculas.

| parámetro | por omisión | tipo |
|---|---|---|
| `words` | `None` | `list[str] \| None` |
| `language` | `'es'` | `str` |

| entrada | resultado | por qué |
|---|---|---|
| `'TORNILLO DE CABEZA PARA EL MOTOR'` | `'TORNILLO CABEZA MOTOR'` | las partículas aparecen en todo el catálogo y no discriminan |

### `replace_chars`

Sustituye caracteres o secuencias según un diccionario del perfil.

Las claves pueden tener más de un carácter, lo que la vuelve útil para
unificar separadores compuestos:

    { rule: replace_chars,
      params: { mapping: { "#": "-", " / ": ";" } } }

La almohadilla como separador alternativo al guion y la barra rodeada de
espacios como separador de códigos son dos convenciones frecuentes en
catálogos capturados a mano.

| parámetro | por omisión | tipo |
|---|---|---|
| `mapping` | `None` | `dict[str, str] \| None` |

| entrada | resultado | por qué |
|---|---|---|
| `'A05B-2255-C101#EGN'` | `'A05B-2255-C101-EGN'` | la almohadilla se usa como separador alternativo al guion |
| `'M-066-68 / 4210-2089-87'` | `'M-066-68;4210-2089-87'` | la barra con espacios separa dos códigos distintos |

### `separators_to_space`

Convierte en espacio los caracteres indicados.

El guion bajo funciona como separador en la gran mayoría de los catálogos,
de ahí que sea el valor por omisión.

| parámetro | por omisión | tipo |
|---|---|---|
| `chars` | `'_'` | `str` |

### `strip_accents`

Sustituye las letras acentuadas por su equivalente sin acento.

Con ``keep_enye`` activo, la eñe sobrevive. Conviene activarlo cuando el
campo contiene nombres propios en español, donde ``PENA`` y ``PEÑA`` son
apellidos distintos; conviene dejarlo apagado en códigos y descripciones
técnicas, donde la eñe suele ser ruido de captura.

| parámetro | por omisión | tipo |
|---|---|---|
| `keep_enye` | `False` | `bool` |

| entrada | resultado | por qué |
|---|---|---|
| `'VÁLVULA'` | `'VALVULA'` | el mismo material se captura con y sin acento |
| `'PEÑA'` | `'PENA'` | por omisión la eñe también se reduce |
| `'PEÑA'` | `'PEÑA'` | en nombres propios PEÑA y PENA son apellidos distintos |

### `strip_degree_sign`

Sustituye el símbolo de grado, que casi nunca aporta a la comparación.

| parámetro | por omisión | tipo |
|---|---|---|
| `replacement` | `' '` | `str` |

| entrada | resultado | por qué |
|---|---|---|
| `'T 90°C'` | `'T 90 C'` | el símbolo de grado no discrimina y estorba a la tokenización |

### `strip_invisible`

Elimina caracteres invisibles y, opcionalmente, convierte el NBSP en espacio.

Los espacios de ancho cero y las marcas BOM son la causa más común de que
dos valores idénticos a la vista no coincidan al compararlos.

| parámetro | por omisión | tipo |
|---|---|---|
| `nbsp_to_space` | `True` | `bool` |

| entrada | resultado | por qué |
|---|---|---|
| `'A\u200bB'` | `'AB'` | el espacio de ancho cero rompe la igualdad sin verse |
| `'A\xa0B'` | `'A B'` | el espacio duro que sueltan las exportaciones debe volverse espacio normal |
| `'\ufeffCODIGO'` | `'CODIGO'` | la marca BOM se cuela al exportar desde Excel |

### `strip_punctuation`

Elimina la puntuación ASCII, salvo los caracteres listados en ``keep``.

| parámetro | por omisión | tipo |
|---|---|---|
| `keep` | `''` | `str` |
| `replacement` | `' '` | `str` |

### `trim`

Quita espacios al principio y al final.

| entrada | resultado | por qué |
|---|---|---|
| `'  TORNILLO  '` | `'TORNILLO'` | espacios de captura al pegar desde otra hoja |

### `unify_dashes`

Convierte cualquier variante de guion Unicode en el guion ASCII.

| entrada | resultado | por qué |
|---|---|---|
| `'A–B'` | `'A-B'` | el guion largo se captura al copiar de Word |
| `'A−B'` | `'A-B'` | el signo menos matemático parece un guion |

### `unify_quotes`

Convierte comillas tipográficas y angulares en comillas ASCII.

### `uppercase`

Pasa todo a mayúsculas.

## Extractores

Obtienen rasgos estructurados de un valor ya normalizado.

### `canonical_codes`

El mismo código escrito de formas distintas, reducido a una sola forma.

Resuelve el problema de que cada persona captura el identificador a su
manera:

    "M-066-68"  ->  "M06668"
    "M 066 68"  ->  "M06668"
    "M06668"    ->  "M06668"
    "4210-2089-87" -> "4210208987"

Un tramo solo se canoniza si es un código limpio: prefijo de letras seguido
de dígitos, sin puntos ni barras de por medio. Esa restricción es
deliberada, y evita que ``M0025.02.00`` produzca el falso código ``M0025``.

Los umbrales son más estrictos cuando el separador era un espacio, porque
el espacio también separa palabras reales: ``MOTOR 4081 0417`` no debe
convertirse en un código.

| parámetro | por omisión | tipo |
|---|---|---|
| `min_length` | `5` | `int` |
| `min_numeric_digits` | `8` | `int` |
| `max_letter_prefix_on_space` | `4` | `int` |
| `ignore_prefixes` | `None` | `list[str] \| None` |
| `segment_separator` | `';'` | `str` |

| entrada | resultado | por qué |
|---|---|---|
| `'M-066-68'` | `['M06668']` | el mismo código capturado con guiones |
| `'M 066 68'` | `['M06668']` | el mismo código capturado con espacios |
| `'M06668'` | `['M06668']` | el mismo código capturado junto |
| `'4210-2089-87'` | `['4210208987']` | numérico puro largo: se unifica con seguridad |
| `'521-43'` | `[]` | numérico corto: unirlo produciría falsos positivos |
| `'M0025.02.00'` | `[]` | el punto descalifica el tramo y evita inventar el código M0025 |
| `'MOTOR 4081 0417'` | `[]` | prefijo largo unido por espacio: es una palabra, no un código |

### `dimensions`

Dimensiones y roscas, etiquetadas por tipo para que no se confundan entre sí.

Reconoce solo patrones inequívocos, porque una dimensión mal leída puede
descartar un duplicado real:

    "40 X 20"    -> "2D:40X20"
    "30X40X50"   -> "3D:30X40X50"
    "M8X40"      -> "TH:M8X40"
    "D=107"      -> "EQ:D=107"
    '3/4"'       -> "FR:3/4IN"
    '1 1/4"'     -> "FR:1+1/4IN"

| entrada | resultado | por qué |
|---|---|---|
| `'40 X 20'` | `['2D:40X20']` | dimensión con espacios alrededor de la equis |
| `'30X40X50'` | `['3D:30X40X50']` | tres cifras: no debe generar además una falsa 2D |
| `'M8X40'` | `['TH:M8X40']` | rosca métrica: se etiqueta aparte de una dimensión 2D |
| `'D=107'` | `['EQ:D=107']` | diámetro declarado con igual |
| `'3/4"'` | `['FR:3/4IN']` | fracción de pulgada |

### `head_word`

La primera palabra descriptiva del valor, si existe.

En un catálogo técnico suele ser el sustantivo que nombra la familia del
artículo (``TORNILLO``, ``RODAMIENTO``, ``VALVULA``). Cuando el valor es un
código puro no hay ninguna, y la lista sale vacía.

Devuelve una lista de cero o un elemento, para que todos los extractores
tengan el mismo tipo de salida.

| parámetro | por omisión | tipo |
|---|---|---|
| `min_length` | `4` | `int` |
| `exclude` | `None` | `list[str] \| None` |
| `only_letters` | `True` | `bool` |

| entrada | resultado | por qué |
|---|---|---|
| `'TORNILLO HEXAGONAL'` | `['TORNILLO']` | la primera palabra descriptiva nombra la familia |
| `'A05B-2255-C101'` | `[]` | un código puro no tiene palabra descriptiva |
| `'MM 40 TORNILLO'` | `['TORNILLO']` | las unidades no cuentan como palabra descriptiva |

### `measures`

Magnitudes con unidad, normalizadas a una forma canónica.

``355ML``, ``355 ml`` y ``0355 ML`` producen todos ``355 ML``. Las formas
equivalentes colapsan (``GR`` a ``G``, ``LT`` a ``L``), de modo que el veto
``measure_differs`` puede comparar sin sorpresas.

Este es el rasgo que resuelve el caso del mismo producto en distinta
presentación: mismo nombre, misma marca, mismo código de referencia, pero
``355 ML`` contra ``600 ML`` son artículos diferentes.

| parámetro | por omisión | tipo |
|---|---|---|
| `units` | `None` | `list[str] \| None` |
| `equivalences` | `None` | `dict[str, str] \| None` |
| `require_space` | `False` | `bool` |

| entrada | resultado | por qué |
|---|---|---|
| `'JUGO 355ML'` | `['355 ML']` | medida pegada a la cifra |
| `'JUGO 355 ml'` | `['355 ML']` | misma medida separada y en minúscula |
| `'ATUN 140 gr'` | `['140 G']` | GR y G son la misma unidad y deben colapsar |
| `'PAQUETE 6 pzas'` | `['6 PZ']` | el multipack es una medida y discrimina presentaciones |

### `numeric_tokens`

Tokens que contienen al menos un dígito, con los ceros de relleno quitados.

Son los discriminadores más fiables de una descripción técnica: ``M5`` y
``M6`` son tornillos distintos, ``6203`` y ``6204`` son rodamientos
distintos. El veto ``exclusive_numeric_token`` se apoya en este rasgo.

| parámetro | por omisión | tipo |
|---|---|---|
| `min_length` | `1` | `int` |
| `separators` | `' -/,;_():=[]<>!?*\|'` | `str` |
| `strip_leading_zeros` | `True` | `bool` |

| entrada | resultado | por qué |
|---|---|---|
| `'66 38D 397374 13'` | `['66', '38D', '397374', '13']` | los tokens con dígitos son los discriminadores reales de una descripción técnica |
| `'040X160'` | `['40X160']` | los ceros de relleno se normalizan por tramo: 040X160 y 40X160 son el mismo |
| `'63X025'` | `['63X25']` | el cero de relleno también se quita en el tramo interno |

### `regex_feature`

Rasgos definidos por una expresión regular del perfil.

La válvula de escape de la extracción: si tu dominio tiene una estructura
que Cotejo no anticipó, la declaras aquí y el resto del motor la trata como
cualquier otro rasgo:

    { extractor: regex_feature,
      params: { pattern: "LOTE\\s*([A-Z]{2}\\d{4})", group: 1 } }

| parámetro | por omisión | tipo |
|---|---|---|
| `pattern` | `''` | `str` |
| `group` | `0` | `int` |
| `ignore_case` | `True` | `bool` |

### `segments`

Tramos del valor al partirlo por separadores estructurales.

Conserva el orden y las repeticiones: la posición importa. El veto
``segment_numeric_divergence`` compara estos tramos uno a uno para
distinguir ``N230-026-01-02-04`` de ``N230-026-01-02-13``.

| parámetro | por omisión | tipo |
|---|---|---|
| `separators` | `'-/_,;:=()[]<>#'` | `str` |

| entrada | resultado | por qué |
|---|---|---|
| `'N230-026-01-01-02-04'` | `['N230', '026', '01', '01', '02', '04']` | la posición importa: el veto de divergencia compara tramo a tramo |

### `strong_ids`

Tokens largos con dígitos: los identificadores de verdad.

Un token de cinco caracteres o más que además contiene cifras rara vez es
casual. Compartir uno entre dos registros es evidencia fuerte de que hablan
del mismo elemento, y por eso este rasgo suele usarse también para bloquear.

Se descartan los patrones que son claramente medidas (``40X20``, ``M8X40``),
porque esos discriminan en lugar de identificar.

A diferencia de otros extractores, aquí el guion **no** separa: ``66-38D``
es un identificador completo, no dos tramos sueltos.

| parámetro | por omisión | tipo |
|---|---|---|
| `min_length` | `5` | `int` |
| `separators` | `' ;\|,'` | `str` |
| `exclude_prefixes` | `None` | `list[str] \| None` |

| entrada | resultado | por qué |
|---|---|---|
| `'66-38D 397374 M8X40 4210208987'` | `['66-38D', '397374', '4210208987']` | M8X40 es una medida: discrimina en lugar de identificar, y se excluye |

### `tokens`

Palabras significativas, sin repetir y en orden de aparición.

Es la base de la similitud entre descripciones. La longitud mínima descarta
partículas y siglas de dos letras que aparecen en todo el catálogo.

| parámetro | por omisión | tipo |
|---|---|---|
| `min_length` | `3` | `int` |
| `stopwords` | `None` | `list[str] \| None` |
| `language` | `'es'` | `str` |
| `separators` | `' -/,;_():=[]<>!?*\|.'` | `str` |

| entrada | resultado | por qué |
|---|---|---|
| `'TORNILLO DE CABEZA HEXAGONAL M8X40'` | `['TORNILLO', 'CABEZA', 'HEXAGONAL', 'M8X40']` | las partículas cortas se descartan por longitud mínima |

## Comparadores

Miden el parecido entre dos valores, de 0 a 1.

### `containment`

Cuánto del conjunto más pequeño está contenido en el más grande.

Reconoce que una descripción corta sea el resumen de una larga, caso que
Jaccard castiga por la diferencia de tamaño.

| parámetro | por omisión | tipo |
|---|---|---|
| `ignore_case` | `True` | `bool` |

### `exact`

Igualdad estricta. Sobre listas de rasgos compara los conjuntos completos.

Es el comparador de los atributos: la marca, el color, el ISBN. Devuelve
1.0 o 0.0, nunca un valor intermedio.

| parámetro | por omisión | tipo |
|---|---|---|
| `ignore_case` | `True` | `bool` |

### `jaccard`

Intersección sobre unión de los tokens.

Todos los tokens pesan igual, lo que la vuelve simple y predecible. Cuando
el vocabulario tiene palabras que aparecen en todo el catálogo, conviene
``tfidf_cosine`` en su lugar.

| parámetro | por omisión | tipo |
|---|---|---|
| `ignore_case` | `True` | `bool` |

### `jaro_winkler`

Similitud de Jaro-Winkler, pensada para nombres propios.

Premia que las primeras letras coincidan, porque los errores de captura en
nombres suelen estar al final.

| parámetro | por omisión | tipo |
|---|---|---|
| `prefix_weight` | `0.1` | `float` |

### `levenshtein`

Similitud por distancia de edición.

El comparador de referencia para códigos: mide cuántos caracteres hay que
cambiar para pasar de uno a otro. ``cutoff`` acelera el cálculo abandonando
los pares que ya no pueden alcanzar ese parecido.

| parámetro | por omisión | tipo |
|---|---|---|
| `cutoff` | `0.0` | `float` |

### `numeric_tolerance`

Compara los números que contengan ambos valores, con margen relativo.

Con ``tolerance`` en 0.0 exige igualdad exacta. Con 0.05, dos valores que
difieran menos de un 5 % se consideran el mismo.

| parámetro | por omisión | tipo |
|---|---|---|
| `tolerance` | `0.0` | `float` |

### `prefix`

¿Coinciden los primeros ``n`` caracteres?

Útil como señal barata en códigos con estructura de familia.

| parámetro | por omisión | tipo |
|---|---|---|
| `n` | `4` | `int` |

### `shared_token`

¿Comparten al menos un token de longitud suficiente?

Devuelve 1.0 o 0.0. Es la señal de los identificadores fuertes: compartir
un código de ocho caracteres no es casualidad, y no importa cuántos otros
tokens haya alrededor.

| parámetro | por omisión | tipo |
|---|---|---|
| `min_length` | `1` | `int` |
| `ignore_case` | `True` | `bool` |

### `tfidf_cosine`

Coseno sobre tokens ponderados por su rareza en el conjunto de datos.

Un token que aparece en la mitad de los registros casi no aporta; uno que
aparece en tres, mucho. Esta ponderación resuelve por sí sola el problema
de las descripciones genéricas, que de otro modo hay que atacar marcando a
mano las que se repiten demasiado.

``context`` lo inyecta el motor con las frecuencias de la columna. Sin él,
todos los tokens pesan igual y el resultado equivale a un coseno simple.

| parámetro | por omisión | tipo |
|---|---|---|
| `context` | `None` | `Any` |
| `ignore_case` | `True` | `bool` |

## Vetos

Descartan un par sin importar cuánto puntaje haya acumulado.

### `attribute_differs`

El atributo existe en ambos y no coincide.

El veto más simple y el más usado: dos marcas distintas, dos colores
distintos, dos números de pieza distintos. Nunca es el mismo artículo.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |

| izquierdo | derecho | ¿descarta? | por qué |
|---|---|---|---|
| `marca='GAMESA'` | `marca='BIMBO'` | **sí** | dos marcas distintas nunca son el mismo artículo |
| `marca='GAMESA'` | `marca=''` | no | si a un lado le falta la marca no hay divergencia, solo falta de dato |

### `blocked_words`

Alguno de los dos contiene una palabra que invalida la comparación.

Hay registros que no describen un artículo sino un trámite: *SEGÚN DIBUJO*,
*PENDIENTE*, *NO USAR*. Se parecen entre sí porque comparten esas palabras,
no porque hablen de lo mismo. Basta con que uno de los dos la traiga para
que el par deje de tener sentido.

| parámetro | por omisión | tipo |
|---|---|---|
| `words` | `None` | `list[str] \| None` |
| `columns` | `None` | `list[str] \| None` |

| izquierdo | derecho | ¿descarta? | por qué |
|---|---|---|---|
| `d='SOPORTE SEGUN DIBUJO'` | `d='SOPORTE LATERAL'` | **sí** | basta con que uno describa un trámite y no un artículo |
| `d='SOPORTE LATERAL'` | `d='SOPORTE FRONTAL'` | no | ninguno contiene palabra bloqueada |

### `exclusive_numeric_token`

Cada lado tiene un número que el otro no tiene.

En una descripción técnica los números son los discriminadores más fiables:
``M5`` y ``M6`` son tornillos distintos, ``6203`` y ``6204`` rodamientos
distintos. Cuando ambos textos traen números y cada uno tiene alguno propio,
hablan de cosas diferentes por mucho que el resto coincida.

La condición es simétrica a propósito. Si los números de un lado son un
subconjunto de los del otro no hay divergencia: es una descripción más
detallada que la otra, y bien puede ser el mismo artículo.

Con ``ignore_tokenization`` —activo por omisión— tampoco se declara
divergencia cuando los dos lados contienen exactamente las mismas cifras y
solo cambia dónde se partieron:

    "55-57D 216518"   ->  55 · 57D · 216518
    "5557D 216518"    ->  5557D · 216518

Son el mismo código escrito sin el guion. Sin esta comprobación el veto lo
descartaría, que es justo lo contrario de lo que debe hacer: la herramienta
existe para reconocer el mismo dato capturado de formas distintas.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `feature` | `'numeric_tokens'` | `str` |
| `min_length` | `1` | `int` |
| `ignore_tokenization` | `True` | `bool` |

| izquierdo | derecho | ¿descarta? | por qué |
|---|---|---|---|
| `numeric_tokens=['66', '38D', '397374']` | `numeric_tokens=['66', '38D', '397373']` | **sí** | cada lado tiene su propio número de parte: son piezas distintas |
| `numeric_tokens=['M5', '20']` | `numeric_tokens=['M5']` | no | uno es subconjunto del otro: es una descripción más detallada, no otra pieza |
| `numeric_tokens=[]` | `numeric_tokens=['6203']` | no | si un lado no trae números no hay divergencia que declarar |
| `numeric_tokens=['55', '57D', '216518']` | `numeric_tokens=['5557D', '216518']` | no | es el mismo código sin el guion; la diferencia está en dónde se partió, no en lo que dice |

### `measure_differs`

Ambos declaran una medida y no es la misma.

Es el veto que resuelve el caso del mismo producto en distinta
presentación: idéntica descripción, idéntica marca, incluso idéntico código
de referencia, pero 355 ML contra 600 ML son artículos diferentes.

Con ``tolerance`` se admite un margen relativo, útil cuando la medida es
aproximada o viene redondeada de distinta forma en cada sistema.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `feature` | `'measures'` | `str` |
| `tolerance` | `0.0` | `float` |

| izquierdo | derecho | ¿descarta? | por qué |
|---|---|---|---|
| `measures=['355 ML']` | `measures=['600 ML']` | **sí** | el mismo jugo en dos presentaciones son dos artículos |
| `measures=['355 ML']` | `measures=['355 ML']` | no | misma medida, mismo artículo hasta donde esta regla puede decir |
| `measures=['355 ML']` | `measures=[]` | no | uno no declara medida: no hay nada que contrastar |
| `measures=['100 G']` | `measures=['102 G']` | no | dentro del 5 % de tolerancia: es redondeo, no diferencia real |

### `partition_mismatch`

Los registros pertenecen a particiones que no deben compararse.

Con ``scope: within`` solo se comparan registros de la misma partición
(duplicados dentro de una tienda). Con ``scope: across``, solo de
particiones distintas (el mismo artículo dado de alta en dos plantas).

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `scope` | `'within'` | `str` |

| izquierdo | derecho | ¿descarta? | por qué |
|---|---|---|---|
| `tienda='CENTRO'` | `tienda='NORTE'` | **sí** | con alcance 'within' solo interesan los duplicados dentro de la misma tienda |
| `tienda='CENTRO'` | `tienda='CENTRO'` | no | misma tienda: el par es válido |
| `tienda='CENTRO'` | `tienda='CENTRO'` | **sí** | con alcance 'across' solo interesa el mismo artículo dado de alta en tiendas distintas |

### `protected_tokens`

Tokens que nunca deben fusionarse si no aparecen en ambos lados.

Pensado para los multipaquetes y las variantes numeradas: si en el
vocabulario del dominio un ``6`` significa "paquete de seis", entonces
``6`` y ``8`` distinguen dos artículos aunque todo lo demás coincida, y un
``6`` frente a nada tampoco es lo mismo.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `tokens` | `None` | `list[str] \| None` |
| `feature` | `'numeric_tokens'` | `str` |

| izquierdo | derecho | ¿descarta? | por qué |
|---|---|---|---|
| `numeric_tokens=['6']` | `numeric_tokens=['8']` | **sí** | paquete de 6 contra paquete de 8: el multipack es parte del artículo |
| `numeric_tokens=['6']` | `numeric_tokens=[]` | **sí** | uno declara multipack y el otro no: tampoco son el mismo |
| `numeric_tokens=['355']` | `numeric_tokens=['600']` | no | ninguno de los dos números está protegido: esta regla no opina |

### `regex_veto`

Veto definido por una expresión regular del perfil.

La válvula de escape: cuando el dominio tiene una marca que ninguna regla
incluida reconoce, se declara aquí sin escribir código.

Con ``mode: differs`` descarta si ambos lados traen coincidencias y no son
las mismas — el patrón señala dónde está el discriminador. Con
``mode: matches`` descarta si cualquiera de los dos coincide, para excluir
registros marcados de alguna manera.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `pattern` | `''` | `str` |
| `mode` | `'differs'` | `str` |
| `ignore_case` | `True` | `bool` |

| izquierdo | derecho | ¿descarta? | por qué |
|---|---|---|---|
| `nombre='JUAN PEREZ JR'` | `nombre='JUAN PEREZ SR'` | **sí** | padre e hijo comparten nombre y no son la misma persona |
| `nombre='JUAN PEREZ'` | `nombre='JUAN PEREZ JR'` | no | solo un lado trae el sufijo: no hay contraste, puede ser el mismo registro incompleto |

### `segment_numeric_divergence`

Misma estructura de código, con un único tramo numérico distinto.

Dos códigos con la misma cantidad de tramos que difieren en exactamente uno,
y ese tramo es puramente numérico en ambos lados, son miembros de la misma
familia de producto, no el mismo producto:

    N230-026-01-01-02-04   contra   N230-026-01-01-02-13
    PIPE-50-A              contra   PIPE-100-A

Si difieren en dos tramos o más, la regla no opina: son códigos demasiado
distintos y de eso se encargan las otras señales.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `feature` | `'segments'` | `str` |

| izquierdo | derecho | ¿descarta? | por qué |
|---|---|---|---|
| `segments=['N230', '026', '01', '04']` | `segments=['N230', '026', '01', '13']` | **sí** | misma estructura y un solo tramo numérico distinto: misma familia, otro producto |
| `segments=['AB', '1', 'X']` | `segments=['AB', '2', 'Y']` | no | difieren en dos tramos: son códigos demasiado distintos y de eso opinan otras señales |
| `segments=['AB', 'A']` | `segments=['AB', 'B']` | no | el tramo que difiere no es numérico: la regla no aplica |

### `sequential_suffix`

Códigos correlativos: la única diferencia es un dígito al final.

Cubre las dos formas en que aparece el caso:

    T101  contra  T102      (un dígito sustituido)
    T1    contra  T10       (un dígito añadido)

Son numeraciones de serie, y una distancia de edición de uno las declararía
casi idénticas. Este veto existe justamente para corregir ese exceso de
confianza de la similitud por caracteres.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |

| izquierdo | derecho | ¿descarta? | por qué |
|---|---|---|---|
| `sku='T101'` | `sku='T102'` | **sí** | numeración correlativa; la distancia de edición los declararía casi idénticos |
| `sku='T1'` | `sku='T10'` | **sí** | dígito añadido al final, el mismo caso visto de otra forma |
| `sku='T101'` | `sku='T101'` | no | idénticos: no hay sufijo que distinga |
| `sku='ABC 5'` | `sku='ABC 50'` | **sí** | el dígito extra va pegado a otro dígito, no a un separador |

### `unit_differs`

La misma cifra con distinta unidad: 500 G contra 500 KG.

Un descuido de captura frecuente, y uno que la comparación por texto no
detecta porque las cadenas se parecen muchísimo.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `feature` | `'measures'` | `str` |

| izquierdo | derecho | ¿descarta? | por qué |
|---|---|---|---|
| `measures=['500 G']` | `measures=['500 KG']` | **sí** | misma cifra con otra unidad; la comparación por texto no lo detecta |
| `measures=['500 G']` | `measures=['750 G']` | no | comparten unidad: la diferencia de cantidad la juzga measure_differs, no esta regla |

## Bloqueadores

Generan claves para no comparar todo contra todo.

### `exact`

El valor completo como una sola clave.

Para columnas donde la coincidencia exacta ya es la señal: un ISBN, un
correo electrónico, un identificador fiscal.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |

### `feature`

Una clave por cada rasgo extraído.

El más preciso de todos cuando se apunta a los identificadores fuertes o a
los códigos canónicos: compartir uno casi nunca es casualidad, y el bloque
que forman es pequeño.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `feature` | `'strong_ids'` | `str` |

### `middle`

``n`` caracteres tomados del centro del valor.

Recoge los pares cuyos dos extremos difieren, que prefijo y sufijo dejan
escapar.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `n` | `4` | `int` |

### `ngram`

Todos los trozos de ``n`` caracteres del valor.

Resistente a errores de captura en cualquier posición, a cambio de generar
muchas más claves. ``limit`` acota cuántas se producen por registro para
que un valor muy largo no domine el índice.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `n` | `3` | `int` |
| `limit` | `40` | `int` |

### `phonetic`

Una clave por cómo suena cada palabra, no por cómo se escribe.

Pensado para nombres de personas y empresas en español, donde las
confusiones son sistemáticas: *b* y *v*, *s* y *z* y *c*, la *h* muda,
*ll* e *y*. ``GONZALEZ`` y ``GONSALES`` producen la misma clave.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `max_length` | `6` | `int` |

### `prefix`

Los primeros ``n`` caracteres del valor.

Barato y sorprendentemente eficaz en códigos, donde el prefijo suele
identificar la familia. No sirve cuando el error de captura está al
principio: para eso está el sufijo.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `n` | `4` | `int` |

### `suffix`

Los últimos ``n`` caracteres del valor.

Complementa al prefijo: juntos capturan los pares que difieren en un
extremo pero coinciden en el otro.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `n` | `4` | `int` |

### `token`

Una clave por cada palabra significativa.

El bloqueador natural de las descripciones: dos registros que comparten al
menos una palabra merecen compararse.

| parámetro | por omisión | tipo |
|---|---|---|
| `column` | `''` | `str` |
| `feature` | `'tokens'` | `str` |
| `min_length` | `3` | `int` |
