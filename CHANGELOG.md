# Historial de cambios

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y las versiones,
[versionado semántico](https://semver.org/lang/es/).

## [0.7.0] — 2026-08-20

### Añadido

- **Caché de registros normalizados** dentro del archivo `.cotejo`. Al volver a abrir un
  catálogo, si ni los datos ni la normalización cambiaron, el trabajo no se rehace: sobre 20 000
  filas, 2.6 s pasan a 0.6 s. La huella se calcula sobre el contenido del archivo y sobre la
  parte del perfil que interviene en preparar registros, así que **mover un umbral no invalida
  nada** — que es justo lo que uno hace todo el rato al calibrar.
- `cotejo project ARCHIVO --forget-cache` para borrarla, y el resumen del proyecto la muestra.
- `Engine.run(..., prepared=...)`: el motor acepta registros ya normalizados sin saber de dónde
  salieron. Es el punto por donde entra la caché sin que el núcleo sepa que existe SQLite.
- **Ejecutable de Windows** (`Cotejo.exe`, un solo archivo, sin instalación) construido con
  PyInstaller: receta en `packaging/`, `python tools/build_exe.py` para hacerlo en casa, e icono
  generado con `tools/make_icon.py`.
- Flujo de publicación (`.github/workflows/release.yml`): al etiquetar una versión construye el
  paquete, lo publica en PyPI con publicación de confianza, construye el ejecutable de Windows y
  lo adjunta a la publicación de GitHub.
- [`docs/instalar.md`](docs/instalar.md) con las tres formas de instalarlo, y
  [`docs/publicar.md`](docs/publicar.md) con el procedimiento de publicación.

### Seguridad

Una revisión del repositorio ya publicado, buscando lo que suele escaparse —credenciales, datos
de terceros, información interna—, salió limpia: ni una credencial en el historial, los catálogos
de `examples/` verificados como sintéticos regenerándolos, ninguna ruta de la máquina del autor y
ninguna llamada de red. De ahí salieron, aun así, cuatro mejoras:

- **Aviso destacado de que un perfil con `plugins:` ejecuta ese archivo de Python**, en
  [`reglas-propias.md`](docs/reglas-propias.md), en [`escribir-un-perfil.md`](docs/escribir-un-perfil.md)
  y en el docstring de `load_plugins`. Y `cotejo validate` ahora **enumera los archivos que un
  perfil importaría**, antes de que ocurra: un perfil ajeno merece el mismo cuidado que un `.py`
  ajeno.
- `tests.yml` declara `permissions: contents: read` —ejecuta el código de cada propuesta de
  cambio— y ningún flujo deja el token guardado en la configuración de git
  (`persist-credentials: false`).
- La acción que publica en PyPI queda fijada a un commit concreto en vez de a una rama móvil: es
  el único paso del repositorio con permiso para publicar. Se añade `dependabot.yml` para que
  fijarla no signifique dejarla sin parchear.
- La documentación de arquitectura describe el sistema del que nace este proyecto **por lo que
  hacía**, no por sus nombres internos.

### Corregido

- Las URL del proyecto apuntaban a un usuario de GitHub equivocado; ahora apuntan a
  `gaabinrr/cotejo`, que es donde vive el repositorio.

Una revisión adversarial de esta versión encontró tres formas de que la caché mintiera, y todas
están cerradas con su prueba:

- El resumen de los datos **se toma al leerlos**, no al guardarlos. Editar el archivo con la
  ventana abierta ya no puede dejar registros viejos guardados bajo la huella del archivo nuevo.
- Los archivos de reglas propias entran en la huella **por su contenido**, no por su ruta:
  editar una regla propia invalida la caché, como debe ser.
- `Engine.run(..., prepared=...)` comprueba que el número de registros cuadre con el de filas y
  etiqueta el origen de cada lado. Antes, unos registros de otro archivo daban un resultado
  aparentemente normal y completamente falso.
- La caché recién guardada ya no puede ser la que se pode al superar el máximo (la marca de
  tiempo tiene resolución de segundos y no servía para desempatar).
- El aviso «registros reaprovechados» ya no arrastra el acierto de una ejecución anterior en otro
  modo, y lo que vino de la caché no se vuelve a escribir encima.
- El ejecutable de Windows se construye con todos los extras (`excel`, `speed`, `cli`): quien lo
  descarga es justo quien no puede instalar uno después. La comprobación posterior a construirlo
  lo verifica.
- El flujo de publicación comprueba la etiqueta contra **los dos** literales de versión, y una
  prueba de la suite exige que coincidan.

### Cambiado

- Esquema del proyecto en la versión 2. Un `.cotejo` de la versión anterior **se abre igual** y
  se pone al día solo, sin perder decisiones.
- Metadatos del paquete completos para PyPI, y marcador `py.typed`.

## [0.6.0] — 2026-08-20

### Añadido

- **Los tres modos sobre el mismo motor**: `deduplicate` (limpiar un catálogo), `link` (cruzar
  dos archivos) y `search` (buscar dentro de uno). En el sistema original en VBA esto eran tres
  módulos con su propia copia de las reglas; que aquí sea el mismo motor es lo que garantiza que
  buscar y detectar duplicados opinen lo mismo.
- `cotejo link` y `cotejo search`, con `--top-n`, `--min-score`, `--show` y `--only-missing`.
- Informe de coincidencias con **una fila por consulta, incluidas las que no encontraron nada**.
- Selector de modo en la aplicación y revisión con una rama por consulta.
- [`docs/buscar-en-otro-catalogo.md`](docs/buscar-en-otro-catalogo.md) y
  `examples/lista_proveedor.csv`.

### Cambiado

- Cada registro lleva su origen: al cruzar dos archivos, `consulta:1` y `catalogo:1` no son el
  mismo registro aunque compartan la clave. En los informes se escribe la clave original.
- La explicación en lenguaje común nombra cada lado: «consulta 1 y catálogo 1».

## [0.5.0] — 2026-08-19

### Añadido

- El proyecto guardado en un archivo `.cotejo` (SQLite): fuentes, historial de perfiles,
  ejecuciones y **las decisiones de quien revisa**.
- Revisión de lo que descartó cada veto, con una muestra por regla: sin eso, un veto mal
  calibrado trabaja en silencio.
- Ajuste asistido de umbrales y diagnóstico de reglas a partir de lo revisado.
- `cotejo project` y `cotejo doctor`.

## [0.4.0] — 2026-08-19

### Añadido

- Catálogos sintéticos de cuatro dominios con la respuesta sembrada aparte, y `cotejo evaluate`
  para medir recuperación y precisión.
- Documentación: recorrido completo, guía de perfiles y guía de reglas propias.

## [0.3.0] — 2026-08-18

### Añadido

- Aplicación de escritorio en PySide6: datos, mapeo, ajustes, ejecución, revisión y exportación,
  más el laboratorio de reglas.
- Explicación de cada par en lenguaje común, con el detalle técnico a un clic.

## [0.2.0] — 2026-08-18

### Añadido

- Motor completo: bloqueo, comparadores, vetos, puntaje con rescates, agrupamiento y CLI.

## [0.1.0] — 2026-08-17

### Añadido

- Núcleo: modelo de roles de campo, catálogo de reglas extensible, perfiles validados y
  normalización con traza paso a paso.

[0.7.0]: https://github.com/gaabinrr/cotejo/releases/tag/v0.7.0
[0.6.0]: https://github.com/gaabinrr/cotejo/releases/tag/v0.6.0
[0.5.0]: https://github.com/gaabinrr/cotejo/releases/tag/v0.5.0
[0.4.0]: https://github.com/gaabinrr/cotejo/releases/tag/v0.4.0
[0.3.0]: https://github.com/gaabinrr/cotejo/releases/tag/v0.3.0
[0.2.0]: https://github.com/gaabinrr/cotejo/releases/tag/v0.2.0
[0.1.0]: https://github.com/gaabinrr/cotejo/releases/tag/v0.1.0
