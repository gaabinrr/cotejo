# Escribir un perfil

Un perfil es un archivo de texto que dice qué columnas comparar, cómo limpiarlas, qué las
distingue y dónde están los cortes. Es lo único que hay que tocar para adaptar Cotejo a un
catálogo nuevo, y es lo que sobrevive a la sesión: se versiona, se comparte y se discute.

Esta guía va del camino corto al camino largo. Si tienes prisa, con la primera sección basta.

---

## 1. Empieza por la propuesta automática

No escribas un perfil desde cero. Carga el archivo y deja que Cotejo proponga uno:

```bash
cotejo gui datos.csv          # la propuesta aparece en el paso 2
```

o desde Python:

```python
from cotejo.io import read_table, suggest_profile

profile, columnas = suggest_profile(read_table("datos.csv"), name="mi_catalogo")
open("mi_perfil.yaml", "w", encoding="utf-8").write(profile.to_yaml())
```

Lo que sale no es un esqueleto: trae normalización, bloqueo, señales, vetos, rescates y
umbrales, y **funciona**. Sobre los catálogos de ejemplo encuentra los duplicados sin que
nadie toque nada. Tu trabajo empieza donde termina esa propuesta.

---

## 2. Revisa los roles antes que nada

El motor no conoce nombres de columnas; conoce **roles**. Todo lo demás se deriva de ahí, así
que un rol mal puesto se nota en todo.

| Rol | Cuándo | Cómo se compara |
|---|---|---|
| `key` | Identifica la fila. **Obligatorio, exactamente uno.** | No se compara |
| `code` | SKU, número de parte, ISBN, RFC | Canonicalización, distancia de edición, tokens |
| `text` | Descripción en lenguaje natural | Palabras y similitud ponderada por rareza |
| `attribute` | Color, talla, marca, número de pieza | Si coincide confirma; si difiere puede vetar |
| `measure` | 355 ML, 40x20 MM, M8x40 | Valor y unidad normalizados |
| `quantity` | Existencia, precio | Informativo; puede desempatar el canónico |
| `date` | Fecha de alta | Elige el registro original del grupo |
| `partition` | Tienda, centro, país | Puede restringir qué se compara con qué |
| `display` | Notas, enlaces | No participa |

**Las dudas más frecuentes.**

*¿Código o descripción?* Si tiene dígitos, no tiene espacios (o pocos) y casi nunca se repite,
es un código. Si son frases, es descripción. Un campo puede ser código aunque a veces venga con
espacios: el sistema está hecho para reconocer el mismo dato capturado de formas distintas.

*¿Atributo o descripción?* Si toma pocos valores distintos que se repiten mucho, es atributo. Los
atributos son valiosos porque suelen ser los que **descartan**: dos marcas distintas nunca son el
mismo artículo.

*¿Medida o texto?* Si la mayoría de los valores son una cifra con unidad, es medida. Marcarla así
habilita los vetos que distinguen presentaciones, que en un catálogo de retail son la mitad del
problema.

---

## 3. Normalización: el orden importa

Las reglas se aplican una tras otra, y el resultado de una es la entrada de la siguiente.

```yaml
  - column: descripcion
    role: text
    normalize:
      - trim
      - uppercase
      - strip_accents
      - { rule: expand_abbreviations, params: { mapping: { "TORN": "TORNILLO" } } }
      - contextual_dot
      - collapse_spaces
```

Aquí `expand_abbreviations` va **antes** que `contextual_dot` a propósito: si el punto se
convirtiera en espacio primero, `TORN.` ya no sería `TORN` seguido de punto y la expansión no
encontraría nada.

No lo adivines: el laboratorio de reglas y `cotejo explain` muestran el efecto de cada regla
sobre un valor real, marcando con un asterisco las que cambiaron algo.

```bash
cotejo explain mi_perfil.yaml -c descripcion -v "TORN. CAB. P/CILINDRO NR.39"
```

Si omites `normalize`, el campo hereda la normalización de su rol, que es razonable. Si escribes
una lista vacía, no se normaliza nada: eso es una decisión, no un olvido, y se respeta.

**Las abreviaturas son lo más rentable y lo más tuyo.** Nadie fuera de tu organización sabe que
`P/` significa `PARA` o que `ROD.` es `RODAMIENTO`. Cada una que declares hace coincidir
descripciones que antes se veían distintas.

---

## 4. Bloqueo: sin él no hay resultados, con él mal puesto tampoco

El bloqueo decide qué pares se llegan a comparar. Lo que no propone, el resto del sistema no
puede encontrar — por eso conviene ser generoso y combinar varias estrategias.

```yaml
blocking:
  - { blocker: feature, column: referencia, feature: canonical_codes }
  - { blocker: prefix, column: referencia, params: { n: 7 } }
  - { blocker: token, column: descripcion }
max_block_size: 500
```

**La trampa del prefijo corto.** Si tus referencias son `REF-1234-56`, un prefijo de 4
caracteres produce la clave `REF-` para todo el catálogo: un bloque gigante que se descarta por
tamaño, y con él todos sus pares. Hay que llegar a la parte que distingue. El recuento de
"bloques descartados" en la pantalla de ejecución delata este problema.

El bloqueador más preciso suele ser `feature` sobre `canonical_codes`: agrupa las tres formas de
escribir el mismo código y forma bloques pequeños.

---

## 5. Señales: la evidencia a favor

```yaml
scoring:
  signals:
    - { name: mismo_codigo, comparator: shared_token, column: sku, feature: canonical_codes, points: 50 }
    - { name: codigo_parecido, comparator: levenshtein, column: sku, threshold: 0.90, points: 35 }
    - { name: texto_parecido, comparator: tfidf_cosine, column: descripcion, threshold: 0.60, points: 35 }
    - { name: misma_marca, comparator: exact, column: marca, points: 10 }
  bonuses:
    - { when_signals: 2, points: 5 }
  cap: 100
```

Una señal aporta sus puntos **completos** cuando su parecido alcanza el umbral, y nada cuando no
lo alcanza. Sin umbral, se asume 1.0, que es lo correcto para comparadores que solo devuelven sí
o no (`exact`, `shared_token`).

Ponle `name` a las señales que quieras usar en un rescate: los rescates las referencian por
nombre.

El **bono** premia que varias señales independientes apunten en la misma dirección. Dos indicios
distintos valen más que uno muy fuerte, porque es menos probable que ambos fallen a la vez.

---

## 6. Vetos: aquí vive lo que tú sabes

Un veto descarta el par sin importar cuánto puntaje haya acumulado. Es la parte que ninguna
herramienta puede adivinar por ti.

```yaml
vetoes:
  - { rule: measure_differs, params: { column: presentacion } }
  - { rule: attribute_differs, params: { column: marca } }
  - { rule: protected_tokens, params: { column: descripcion, tokens: ["6", "8", "12", "24"] } }
```

Todos los vetos incluidos comparten un criterio de prudencia: **solo actúan si ambos registros
traen el dato**. Si a uno le falta, no hay divergencia que declarar, y descartar por falta de
información escondería duplicados reales.

El catálogo completo está en [`reglas.md`](reglas.md), con ejemplos verificados de cuándo
dispara cada uno y cuándo no.

Cuando un veto se equivoca, un **rescate** lo neutraliza:

```yaml
rescues:
  - when_signals: [mismo_codigo]
    neutralizes: [exclusive_numeric_token]
    reason: >
      Si el código canónico coincide, la divergencia numérica del texto viene de
      cómo se partió la descripción, no de que sean productos distintos.
```

---

## 7. Umbrales: mira la distribución antes de decidir

```yaml
thresholds:
  safe_duplicate: 90    # por encima, el sistema está seguro
  review: 70            # entre los dos, conviene revisar
  minimum_report: 55    # por debajo, ni se reporta
```

La pestaña de umbrales dibuja el histograma de puntajes con los cortes marcados. Moverlos sin
verlo es adivinar.

Un perfil recién nacido conviene que sea **generoso**: subir el corte después es fácil, pero
adivinar qué se perdió no lo es.

---

## 7b. Buscar: cuántos candidatos y desde qué parecido

Si el perfil se va a usar también para cruzar dos archivos o para buscar dentro del catálogo,
hay una sección más. Es corta a propósito: son los dos controles que de verdad se tocan al buscar.

```yaml
search:
  top_n: 5                  # cuántos candidatos guardar por consulta
  minimum_score: 50         # desde qué parecido merece la pena enseñarlos
  include_not_found: true   # las consultas sin nada también salen en el informe
```

`minimum_score` **no** es `minimum_report`. Aquel gobierna qué pares se reportan al detectar
duplicados; este, cuántos candidatos ve quien está buscando. Conviene que sea más bajo: descartar
tres candidatos regulares de un vistazo cuesta mucho menos que dar de alta algo que ya existía.

Deja `include_not_found` en `true` salvo que sepas muy bien por qué no. Un informe que solo lista
lo encontrado obliga a averiguar a mano qué falta — que suele ser justo el trabajo que se quería
evitar.

El modo no vive en esta sección sino arriba del todo, en `mode`, y la línea de comandos lo puede
imponer: `cotejo search` y `cotejo link` mandan sobre lo que diga el perfil.

---

## 8. Cómo saber si va bien

La opinión no sirve; hay que medir. Genera un catálogo sintético del dominio más parecido al
tuyo, con la respuesta conocida, y contrasta:

```bash
cotejo sample retail -n 2000 -o prueba.csv
cotejo evaluate mi_perfil.yaml prueba.csv -d 5
```

```
  duplicados sembrados      172
    encontrados             172  (100%)
    perdidos                0
  trampas sembradas         170
    cayó en                 0  (0%)
  precisión                 100%
```

Las dos preguntas son distintas y hay que mirarlas juntas. **Recuperación** dice cuántos
duplicados encontró; **trampas** dice en cuántas parejas se equivocó. Un sistema que dice que sí
a todo tiene recuperación perfecta y cae en todas las trampas.

Con `-d 5` se listan los casos concretos que falló, que es por donde se sigue trabajando.

> Estas cifras miden que el sistema entiende las deformaciones que el generador produce. El
> generador y el motor comparten supuestos, así que un 100 % aquí no es un 100 % sobre tus
> datos. Lo que sí garantiza es que un cambio no rompa en silencio algo que funcionaba.

Sobre datos reales, la medición es la pantalla de revisión: cada par que confirmas o rechazas
alimenta el porcentaje de aciertos.

---

## 9. Errores que cuestan caro

Los cuatro que aparecieron construyendo los perfiles de ejemplo, cada uno detectado midiendo:

**Restringir por partición sin querer.** Marcar una columna como `partition` con
`scope: within` limita la búsqueda a duplicados dentro del mismo grupo, y con `across` a los de
grupos distintos. Cualquiera de las dos hace desaparecer pares en silencio. Por eso el valor por
omisión es `ignore`. En el catálogo sintético de retail, poner `across` cuesta un tercio de los
duplicados reales.

**Aplicar `sequential_suffix` a un consecutivo de alta.** Ese veto descarta códigos correlativos
—`T101` frente a `T102`—, que es correcto para códigos de producto y desastroso para un número
de registro: descartaría el catálogo entero. La propuesta automática ya lo evita en columnas de
números únicos.

**Bloquear por un prefijo que comparte todo el catálogo.** Ver la sección 4.

**Filtrar demasiado pronto.** Un umbral alto en un perfil nuevo esconde justo los casos que
necesitas ver para calibrarlo.

---

## 10. Reglas propias: `plugins`

Cuando las reglas incluidas no alcanzan, el perfil puede cargar las tuyas:

```yaml
plugins:
  - reglas_del_dominio.py
```

La ruta es relativa al propio perfil. Cómo se escriben esas reglas está en
[`reglas-propias.md`](reglas-propias.md).

> [!WARNING]
> **Declarar `plugins:` hace que abrir el perfil ejecute ese archivo de Python**,
> con tus permisos. Es lo propio de cualquier sistema de complementos, pero
> cambia lo que es un perfil: deja de ser configuración inerte. Trata un perfil
> ajeno como tratarías un `.py` ajeno — `cotejo validate perfil.yaml` te dice
> qué importaría antes de que ocurra. Los cuatro perfiles incluidos no usan
> complementos.

---

## Referencias

- [`reglas.md`](reglas.md) — el catálogo completo, generado del código y de los tests
- [`reglas-propias.md`](reglas-propias.md) — cómo añadir las tuyas sin bifurcar el paquete
- [`recorrido.md`](recorrido.md) — un caso completo de principio a fin
- [`buscar-en-otro-catalogo.md`](buscar-en-otro-catalogo.md) — cruzar dos archivos y buscar dentro de uno
- [`arquitectura.md`](arquitectura.md) — por qué el sistema está hecho así
