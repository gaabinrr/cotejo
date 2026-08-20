# Instalar Cotejo

Tres caminos, según quién lo vaya a usar. No hace falta elegir bien a la
primera: los tres llevan al mismo programa.

| Quién | Cómo | Qué necesita |
|---|---|---|
| Alguien que solo quiere usar la aplicación | Descargar `Cotejo.exe` | Nada |
| Quien trabaja con Python | `pip install "cotejo[gui]"` | Python 3.10 o superior |
| Quien va a tocar el código | Clonar el repositorio | Python y git |

---

## 1. Sin instalar nada: el ejecutable de Windows

En la página de [publicaciones del repositorio][releases] hay un `Cotejo.exe` en
cada versión. Se descarga, se hace doble clic y se abre la ventana. No instala
nada en el sistema, no toca el registro y no necesita permisos de
administrador: es un solo archivo y se puede borrar cuando sobre.

**Windows va a avisar la primera vez.** Dirá algo como *«Windows protegió su
PC»*, porque el archivo no está firmado con un certificado de editor —esos
certificados cuestan dinero y este es un proyecto personal—. En *Más
información → Ejecutar de todas formas* arranca. Si prefieres no fiarte de un
ejecutable descargado, y es una postura razonable, usa el camino 2: el paquete
en PyPI se instala desde la fuente y se puede leer entero.

Construirlo tú mismo también es una opción:

```bash
pip install "cotejo[gui]" pyinstaller
python tools/build_exe.py        # deja dist/Cotejo.exe
```

Cada sistema hay que construirlo en su sistema: PyInstaller empaqueta el
intérprete de la máquina donde corre, no puede fabricar un `.exe` desde Linux.

---

## 2. Con Python: `pip install`

```bash
pip install cotejo               # el motor y la línea de comandos
pip install "cotejo[gui]"        # además, la aplicación de escritorio
```

Y ya se puede:

```bash
cotejo doctor                    # comprueba que el entorno esté completo
cotejo gui                       # abre la ventana
cotejo run retail_inventory datos.csv
```

Los extras son deliberadamente pequeños y ninguno cambia los resultados:

| Extra | Qué añade | Sin él |
|---|---|---|
| `gui` | La aplicación de escritorio (PySide6) | Todo funciona por consola |
| `cli` | Consola con colores y tablas (rich) | Texto plano |
| `speed` | Distancias de edición rápidas (rapidfuzz) | Implementación propia, más lenta |
| `excel` | Leer `.xlsx` (openpyxl) | CSV, TSV y texto |

Lo esencial —`sqlite3`, `csv`, `unicodedata`— **viene dentro de Python**: no se
instala. Lo único obligatorio que pone pip es `pydantic` y `pyyaml`.

---

## 3. Desde el repositorio

```bash
git clone https://github.com/gabinoruizramirez/cotejo.git
cd cotejo
pip install -e ".[dev]"
pytest -q
```

`-e` instala en modo editable: lo que cambies en `src/` es lo que se ejecuta,
sin volver a instalar nada.

---

## Qué hacer si algo falla

```bash
cotejo doctor
```

Revisa el entorno pieza por pieza y distingue lo que viene dentro de Python de
lo que hay que instalar, con el mandato exacto para cada cosa que falte.

```
  ok    Python                             3.12.1 en Windows
  ok    sqlite3 (guardar el proyecto)      incluido en Python · motor 3.45.1
  ok    pydantic (validar perfiles)        2.13.3
  falta PySide6 (interfaz gráfica)         pip install "cotejo[gui]"
```

Dos problemas que aparecen de verdad:

- **`cotejo` no se reconoce como un comando.** pip instaló el programa en una
  carpeta que no está en el `PATH`. Solución inmediata: `python -m cotejo.cli`
  en lugar de `cotejo`.
- **La ventana no abre en un servidor sin pantalla.** Es lo esperable. Para
  probar la interfaz sin monitor, `QT_QPA_PLATFORM=offscreen`, que es lo que
  hace la propia suite de pruebas.

[releases]: https://github.com/gabinoruizramirez/cotejo/releases
