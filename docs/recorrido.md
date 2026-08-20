# Un caso de principio a fin

Este recorrido va de un archivo que nadie ha visto a un resultado medido, pasando por los dos
momentos que de verdad importan: cuando el sistema propone algo razonable solo, y cuando una
persona añade lo que ninguna herramienta puede adivinar.

Usamos una cartera de clientes, que es un dominio incómodo a propósito: los nombres se escriben
mal de formas predecibles, hay homónimos que no son la misma persona, y padres e hijos comparten
nombre completo.

Todas las salidas de esta página son reales.

---

## 1. Un catálogo con la respuesta conocida

Para poder medir hace falta saber qué hay. El generador siembra duplicados y trampas, y escribe
la verdad en un archivo aparte:

```bash
cotejo sample contacts -n 600 -o clientes.csv
```

```
contacts: 600 filas, 62 duplicados y 15 trampas sembradas
  catálogo  clientes.csv
  verdad    clientes_verdad.csv

  La verdad va aparte a propósito: si viviera dentro de los datos,
  medir el resultado dejaría de significar algo.
```

Los **duplicados** son el mismo cliente capturado otra vez, con las confusiones de siempre:
*González* escrito *Gonsales*, la eñe perdida, el acento que se cae, el correo que a veces está
y a veces no.

Las **trampas** son padres e hijos: mismo nombre completo, distinto identificador fiscal. Se
parecen más que muchos duplicados reales y no son la misma persona. Un generador que solo
sembrara duplicados premiaría al sistema que dice que sí a todo.

---

## 2. La propuesta automática

```bash
cotejo gui clientes.csv
```

Al cargar el archivo, Cotejo mira cada columna y propone su papel, con la razón escrita:

| Columna | Papel propuesto | Por qué |
|---|---|---|
| `id` | clave | todos los valores son distintos y el nombre parece de identificador |
| `identificador_fiscal` | código | valores variados y sin espacios: parece un identificador |
| `nombre` | descripción | frases con espacios: parece una descripción |
| `correo` | código | valores variados y sin espacios: parece un identificador |
| `telefono` | código | valores cortos, variados y con muchas cifras: parece un código |
| `ciudad` | atributo | solo 6 valores distintos: parece un atributo |
| `alta` | fecha | el 100 % de los valores se lee como fecha |

Los siete son correctos. Y la propuesta no es solo el mapeo: trae normalización, bloqueo,
señales, vetos y umbrales. Se puede ejecutar tal cual.

---

## 3. Medir antes de opinar

```bash
cotejo evaluate clientes.yaml clientes.csv
```

```
  duplicados sembrados      62
    encontrados             51  (82%)
    perdidos                11
  trampas sembradas         15
    cayó en                 0  (0%)
  precisión                 100%
  parejas agrupadas         82
    de ellas, no sembradas  31
```

Un 82 % sin escribir una línea de configuración está bien. Pero hay dos cosas que mirar.

**Once duplicados perdidos.** Son los casos donde el apellido cambió tanto al escribirse mal que
la comparación por letras ya no alcanza: *Velásquez* frente a *Belasques*.

**Treinta y una parejas que el generador no sembró.** No son necesariamente errores —en un
catálogo sintético dos filas pueden parecerse por casualidad— así que se reportan aparte, sin
llamarlas fallos. Pero conviene mirarlas:

```
192  Patricia Rodríguez Peña    OUSK896041G76
570  Patricia Sánchez Ramírez   YHKO949210E69
```

Dos personas distintas que comparten el nombre de pila. El sistema las juntó porque nadie le dijo
que el identificador fiscal es definitivo.

---

## 4. Lo que una persona sabe y la herramienta no

Dos cosas faltan, y ninguna se puede deducir de los datos:

**El identificador fiscal es definitivo.** Si dos registros lo traen y no coincide, no son la
misma persona, por más que todo lo demás encaje.

```yaml
vetoes:
  - { rule: attribute_differs, params: { column: identificador_fiscal } }
```

**Los nombres se escriben mal de formas predecibles.** *Z* por *S*, *B* por *V*, la *H* muda. Un
bloqueo fonético agrupa lo que suena igual aunque no se escriba igual, y Jaro-Winkler mide el
parecido premiando que las primeras letras coincidan, que es donde la gente acierta.

```yaml
blocking:
  - { blocker: phonetic, column: nombre }
scoring:
  signals:
    - { name: name_similarity, comparator: jaro_winkler, column: nombre, threshold: 0.90, points: 35 }
```

Y de paso, la eñe se conserva: en nombres propios *Peña* y *Pena* son apellidos distintos.

```yaml
  - column: nombre
    role: text
    normalize:
      - trim
      - uppercase
      - { rule: strip_accents, params: { keep_enye: true } }
      - collapse_spaces
```

Esas tres decisiones son el perfil [`crm_contacts`](../src/cotejo/profiles/crm_contacts.yaml)
que viene incluido.

---

## 5. Medir otra vez

```bash
cotejo evaluate crm_contacts clientes.csv
```

```
  duplicados sembrados      62
    encontrados             62  (100%)
    perdidos                0
  trampas sembradas         15
    cayó en                 0  (0%)
  precisión                 100%
  parejas agrupadas         62
    de ellas, no sembradas  0
```

De 82 % a 100 %, y las parejas de más desaparecieron. Tres decisiones de dominio, ninguna
adivinable desde los datos.

> Estas cifras dicen que el sistema entiende las deformaciones que el generador produce. El
> generador y el motor comparten supuestos, así que un 100 % aquí no es un 100 % sobre una
> cartera real. Lo que sí garantiza es que un cambio en las reglas no rompa en silencio algo
> que antes funcionaba.

---

## 6. Revisar

Sobre datos reales no hay verdad sembrada, y la medición es otra: la pantalla de revisión.

Cada grupo aparece con su registro más antiguo arriba y sus posibles duplicados debajo. Al
seleccionar uno, el panel dice en qué coinciden, en qué se diferencian y por qué se propusieron:

```
2 y 3: casi con seguridad son el mismo  (100 de 100)

Coinciden en
    identificador_fiscal   OMTQ726719I57
    nombre                 Grupo Martínez SA de CV   y   GRUPO MARTINEZ SA DE CV   (escrito distinto)
    correo                 grupo.martinez.sa.de.cv@correo.mx
    ciudad                 Monterrey

Se diferencian en
    telefono   359-170-6807   frente a   (516) 428-5098

Por qué se propuso
    · «identificador_fiscal» es exactamente igual en los dos.
    · «correo» es exactamente igual en los dos.
    · «nombre» se escribe casi igual.
    · «ciudad» es exactamente igual en los dos.
    · Ninguna de las 2 comprobaciones de descarte encontró un motivo para separarlos.
```

Confirmar o rechazar alimenta el porcentaje de aciertos: de lo revisado, cuánto era duplicado de
verdad. Esa es la única cifra que vale sobre datos reales, y la construye quien revisa.

---

## 7. Guardar lo que sirve

De la sesión salen dos cosas, y conviene no confundirlas.

Los **resultados** son de esta ejecución: los pares con su explicación para auditar, los grupos
para revisar, las decisiones tomadas.

El **perfil** es lo que vale para la próxima. Es el conocimiento de dominio hecho archivo: que el
identificador fiscal manda, que la eñe se conserva, que los nombres se buscan por cómo suenan.
Se versiona, se comparte y se discute como cualquier otro código.

```bash
cotejo run clientes.yaml clientes.csv -o resultados
```

---

## 8. Volver mañana

El archivo `clientes.cotejo` apareció solo, junto a los datos, la primera vez que se cargó el
archivo. Dentro está el perfil con el que se trabajó, las ejecuciones que se hicieron y todas las
decisiones tomadas.

Al abrir de nuevo el mismo archivo de datos, la sesión continúa donde se quedó: el perfil vuelve,
las decisiones vuelven, y el porcentaje de aciertos sigue contando desde donde iba.

```bash
cotejo project clientes.cotejo
```

```
  archivo           clientes.cotejo
  decisiones        50  (28 confirmadas, 22 rechazadas)
  aciertos          56%

dónde poner el corte
  corte actual           45
    con él, aciertas     50% y encuentras 79%
  corte sugerido         100
    con él, acertarías   100% y encontrarías 79%

reglas que conviene revisar
  [veto] «measure_differs» descartó 5 de 5 pares que después confirmaste como
         duplicados. Revisa sus parámetros, o añade un rescate.
```

Ese último aviso es el que cierra el círculo. El veto estaba descartando duplicados reales en
silencio, y solo se supo porque alguien revisó lo descartado y dijo que estaba mal.

---

## Lo que este recorrido enseña

1. **La propuesta automática es un punto de partida serio**, no un esqueleto. Un 82 % sin
   configurar nada.
2. **Medir es lo que convierte una intuición en una decisión.** Sin las cifras, nadie habría
   sabido que faltaba el veto del identificador fiscal.
3. **El salto final lo da una persona.** Las tres reglas que llevaron del 82 % al 100 % no están
   en los datos: están en la cabeza de quien conoce el dominio. El trabajo de la herramienta es
   dejar que las escriba.
4. **Y lo que se revisa no se pierde.** Las decisiones se guardan, y con ellas el sistema puede
   decir dónde conviene cortar y qué regla se está equivocando. La herramienta no aprende sola:
   aprende de quien la usa.

---

## Referencias

- [`escribir-un-perfil.md`](escribir-un-perfil.md) — cada pieza de un perfil, con detalle
- [`reglas-propias.md`](reglas-propias.md) — cuando las reglas incluidas no alcanzan
- [`reglas.md`](reglas.md) — el catálogo completo
- [`buscar-en-otro-catalogo.md`](buscar-en-otro-catalogo.md) — el mismo perfil, usado para buscar en vez de limpiar
