# Buscar en otro catálogo

Hasta aquí, Cotejo ha respondido siempre a la misma pregunta: *¿qué filas de este archivo son la
misma cosa?*. Hay otras dos preguntas que aparecen con la misma frecuencia y que **no** son esa:

| Pregunta | Modo | Qué devuelve |
|---|---|---|
| ¿Qué filas de este archivo son la misma cosa? | `deduplicate` | Grupos: un original y sus duplicados |
| ¿A qué corresponde cada fila de este archivo dentro de aquel otro? | `link` | Por cada fila, sus candidatos del otro archivo |
| ¿Esto que voy a dar de alta ya existe en el catálogo? | `search` | Por cada consulta, lo que se encontró — **o nada** |

Los tres usan el mismo perfil, las mismas reglas y los mismos vetos. Lo único que cambia es qué se
indexa y contra qué se compara. Si ya tienes un perfil que funciona para limpiar tu catálogo,
ya tienes un perfil para buscar dentro de él.

---

## El caso: la lista de un proveedor

Llega una lista de cinco artículos y hay que saber cuáles ya están dados de alta. Darlos de alta
otra vez es exactamente cómo nacen los duplicados que después hay que ir a limpiar.

`examples/lista_proveedor.csv`:

```csv
id,referencia,descripcion,marca,presentacion,existencia,alta,tienda
P-01,REF1001,JUGO DEL VALLE NARANJA,DEL VALLE,355ml,60,2025-02-03,Proveedor
P-02,REF-1001,Jugo del Valle Naranja 600,Del Valle,600 ml,48,2025-02-03,Proveedor
P-03,REF 1003,Atun en agua Dolores 140 g,Dolores,140 g,120,2025-02-03,Proveedor
P-04,REF-2010,Cafe soluble Legal 200 g,Legal,200 g,35,2025-02-03,Proveedor
P-05,REF-2011,Leche entera Lala 1 L,Lala,1 L,90,2025-02-03,Proveedor
```

```bash
cotejo search retail_inventory examples/lista_proveedor.csv examples/abarrotes.csv --show 5
```

```
consulta P-01  "REF1001"  "JUGO DEL VALLE NARANJA"  "DEL VALLE"
  1. 100%  1  "REF-1001"  "Jugo del Valle Naranja"  "Del Valle"
        duplicado_seguro · same_canonical_code, description_similarity, same_brand
  2. 100%  2  "REF 1001"  "JUGO DEL VALLE NARANJA"  "DEL VALLE"
        duplicado_seguro · same_canonical_code, description_similarity, same_brand

consulta P-02  "REF-1001"  "Jugo del Valle Naranja 600"  "Del Valle"
  1. 100%  3  "REF-1001"  "Jugo del Valle Naranja 600"  "Del Valle"
        duplicado_seguro · same_canonical_code, reference_similarity, description_similarity, same_brand

consulta P-03  "REF 1003"  "Atun en agua Dolores 140 g"  "Dolores"
  1. 100%  6  "REF-1003"  "Atún en agua Dolores 140 gr"  "Dolores"
        duplicado_seguro · same_canonical_code, description_similarity, same_brand
  2. 100%  7  "REF1003"  "ATUN EN AGUA DOLORES 140G"  "DOLORES"
        duplicado_seguro · same_canonical_code, description_similarity, same_brand

consulta P-04  "REF-2010"  "Cafe soluble Legal 200 g"  "Legal"
     sin coincidencias en el catálogo

consulta P-05  "REF-2011"  "Leche entera Lala 1 L"  "Lala"
     sin coincidencias en el catálogo
```

Tres cosas que conviene mirar despacio:

1. **P-01 encontró dos filas** porque el catálogo ya tenía ese jugo duplicado. Buscar dentro de un
   catálogo sucio devuelve la suciedad; es información, no un fallo.
2. **P-02 encontró solo la fila 3**, la de 600 ml — y no las de 355 ml, aunque comparten
   referencia, marca y casi la descripción. El veto `measure_differs` sigue trabajando igual que
   al detectar duplicados: descartó siete pares en esta ejecución.
3. **P-04 y P-05 no están.** Y eso es justo lo que se fue a averiguar: son las dos altas legítimas
   de la lista. Salen en pantalla y salen en el informe, con su propio renglón.

---

## Lo que se escribe

```
consultas            5
catálogo             7
bloqueo              12 pares candidatos de 35 posibles (65.71% evitados)
pares evaluados      12
descartados por veto
    measure_differs                    7
pares reportados     5
    duplicado_seguro                   5
consultas con algo   3
consultas sin nada   2
```

Y tres archivos:

| Archivo | Para qué |
|---|---|
| `…_coincidencias.csv` | Una fila por consulta y candidato. Es la hoja de trabajo. |
| `…_pares.csv` | El desglose de cada par: señales, bonos, vetos evaluados. Auditoría. |
| `…_resumen.txt` | Cómo fue la ejecución, para archivar junto a los resultados. |

La hoja de coincidencias trae, para cada consulta, sus datos y los del candidato lado a lado:

| consulta | orden | puntaje | franja | candidato | detalle |
|---|---|---|---|---|---|
| P-01 | 1 | 100 | duplicado_seguro | 1 | `same_canonical_code+description_similarity+same_brand+bono+5` |
| P-01 | 2 | 100 | duplicado_seguro | 2 | `same_canonical_code+description_similarity+same_brand+bono+5` |
| P-02 | 1 | 100 | duplicado_seguro | 3 | `same_canonical_code+reference_similarity+description_similarity+same_brand+bono+5` |
| P-04 | 0 | | | **sin coincidencias** | |

Esa última fila es deliberada. Un informe que solo lista lo encontrado obliga a quien lo lee a
descubrir por su cuenta qué falta, comparando dos archivos a mano — que es exactamente el trabajo
que se quería evitar. Ordenar la hoja por la columna `candidato` junta todas las altas nuevas.

---

## Cruzar dos archivos: `link`

`link` es la misma mecánica con otra intención. `search` pregunta por unas pocas filas contra un
catálogo grande; `link` cruza dos archivos completos, y lo que se busca no es *si existe* sino
*a qué corresponde cada cosa*: el catálogo de la planta A contra el de la planta B, el archivo de
un sistema que se está migrando contra el del sistema nuevo.

```bash
cotejo link industrial_catalog planta_a.csv planta_b.csv -o cruce
```

En los dos modos vale la misma regla: **nunca se comparan dos filas del mismo lado**. No se está
limpiando ninguno de los dos archivos, se están emparejando. Si además quieres limpiar uno,
ejecútalo aparte en modo `deduplicate`; son dos preguntas y merecen dos respuestas.

---

## Cuántos candidatos y desde qué parecido

Los dos controles que de verdad se tocan al buscar viven en la sección `search` del perfil:

```yaml
search:
  top_n: 5              # cuántos candidatos guardar por consulta
  minimum_score: 60     # desde qué parecido merece la pena enseñarlos
  include_not_found: true   # las consultas sin nada también salen
```

Y se pueden ajustar sobre la marcha sin tocar el perfil:

```bash
cotejo search retail_inventory lista.csv catalogo.csv --top-n 3 --min-score 75
cotejo search retail_inventory lista.csv catalogo.csv --show 20 --only-missing
```

`--only-missing` muestra únicamente las consultas que no encontraron nada: la lista de altas que
sí hay que dar.

> **`minimum_score` no es `minimum_report`.** El umbral del perfil gobierna qué pares se reportan
> al detectar duplicados; este gobierna qué candidatos merece la pena enseñar por consulta. Al
> buscar conviene bajarlo: ver tres candidatos regulares y descartarlos de un vistazo cuesta
> menos que dar de alta algo que ya existía.

---

## En la aplicación

El modo se elige en el primer paso, junto al archivo. Al elegir uno que cruza dos archivos aparece
el botón del segundo, y todo lo demás —mapeo, ajustes, laboratorio— funciona igual.

![Revisión de una búsqueda](imagenes/busqueda.png)

La pantalla de revisión cambia de forma: en lugar de grupos, una rama por consulta con sus
candidatos ordenados, y las consultas sin coincidencias marcadas como tales. Los veredictos se
guardan igual que en el otro modo, en el mismo archivo `.cotejo`, y alimentan la pantalla de
mejora igual que antes.

---

## De dónde viene esto

En el sistema original en VBA, esto eran tres módulos separados —búsqueda interna, importación de
una base externa y búsqueda contra ella— cada uno con su propia copia de las reglas de
normalización. Que aquí sea el mismo motor con otro modo no es una economía de código: es lo que
garantiza que la búsqueda y la detección de duplicados **opinen lo mismo**. Un par que el veto
descarta al limpiar el catálogo también se descarta al buscar en él, sin que nadie tenga que
acordarse de sincronizar dos implementaciones.
