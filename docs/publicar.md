# Publicar una versión

Todo lo que hay que hacer para que una versión llegue a la gente: el
repositorio en GitHub, el paquete en PyPI y el ejecutable de Windows. La
primera vez hay dos configuraciones que se hacen una sola vez en la vida; de
ahí en adelante, publicar es escribir una etiqueta.

---

## Una sola vez: subir el repositorio

El repositorio local ya está creado, con la rama `main` y el primer commit
hecho. Falta el otro lado.

1. En [github.com/new](https://github.com/new), crear el repositorio
   **`cotejo`**. **Vacío**: sin README, sin `.gitignore` y sin licencia — el
   proyecto ya trae los tres, y añadirlos ahí obligaría a resolver un conflicto
   antes de haber empezado.
2. Desde la carpeta del proyecto, en una terminal de Windows:

```bash
git remote add origin https://github.com/gabinoruizramirez/cotejo.git
git push -u origin main
```

Con eso, las pruebas empiezan a correr solas en cada empujón: Linux, Python
3.10 a 3.12, la interfaz incluida (Qt dibuja en memoria, sin monitor) y una
comprobación de que `docs/reglas.md` sigue coincidiendo con el código.

---

## Una sola vez: autorizar a GitHub a publicar en PyPI

Se llama *publicación de confianza* y evita lo peor de la alternativa: no hay
ningún token que guardar, ni que rotar, ni que se pueda filtrar en un registro.
PyPI comprueba que quien publica es ese flujo, de ese repositorio, y nadie más.

1. Entrar en [pypi.org](https://pypi.org) y crear la cuenta si no existe.
2. Ir a **Your projects → Publishing** —o directamente a
   [pypi.org/manage/account/publishing](https://pypi.org/manage/account/publishing/)—
   y añadir un editor de confianza **para un proyecto que todavía no existe**
   (*pending publisher*), con estos datos exactos:

   | Campo | Valor |
   |---|---|
   | PyPI Project Name | `cotejo` |
   | Owner | `gabinoruizramirez` |
   | Repository name | `cotejo` |
   | Workflow name | `release.yml` |
   | Environment name | `pypi` |

3. En el repositorio de GitHub: **Settings → Environments → New environment**,
   con el nombre `pypi`. No hace falta ponerle secretos; el nombre es lo que
   PyPI comprueba. Si quieres que cada publicación te pida una confirmación,
   marca *Required reviewers* y ponte a ti mismo.

El nombre `cotejo` estaba libre en PyPI cuando se escribió esto. Si alguien se
adelanta, basta con cambiar `name` en `pyproject.toml` y el valor de arriba.

---

## Cada vez: publicar una versión

1. **Subir el número de versión en dos sitios**, que deben coincidir —el flujo
   se detiene si no lo hacen—:

   - `pyproject.toml` → `version = "0.8.0"`
   - `src/cotejo/__init__.py` → `__version__ = "0.8.0"`

2. **Escribir qué cambió** en [`CHANGELOG.md`](../CHANGELOG.md). Es la parte
   que se salta todo el mundo y la única que alguien lee de verdad al
   actualizar.

3. **Comprobar en casa lo mismo que comprueba el servidor**:

   ```bash
   pytest -q
   ruff check src tests
   python tools/build_docs.py && git diff --exit-code docs/reglas.md
   python -m build && twine check --strict dist/*
   ```

4. **Etiquetar y empujar**:

   ```bash
   git commit -am "Cotejo 0.8.0"
   git tag -a v0.8.0 -m "Cotejo 0.8.0"
   git push && git push origin v0.8.0
   ```

La etiqueta es la que dispara todo. A partir de ahí, sin tocar nada más:

| Trabajo | Dónde corre | Qué deja |
|---|---|---|
| Construir el paquete | Linux | `cotejo-0.8.0.tar.gz` y el `.whl`, revisados con `twine check --strict` |
| Construir el ejecutable | Windows | `Cotejo.exe`, y comprueba que se llevó los perfiles y las reglas |
| Publicar en PyPI | Linux | `pip install cotejo` instala la versión nueva |
| Publicación en GitHub | Linux | La página de la versión, con el `.exe` y el paquete adjuntos |

Tarda unos diez minutos, casi todos en construir el ejecutable.

---

## Si algo sale mal

**Una versión publicada en PyPI no se puede reemplazar.** Se puede *retirar*
(`yank`), que la esconde de las instalaciones nuevas sin romper a quien ya la
tenía anclada, pero el número no se reutiliza jamás. Si se te escapa algo,
publica `0.8.1`. Es lo normal y no pasa nada.

Para ensayar sin consecuencias existe [TestPyPI](https://test.pypi.org): mismos
pasos, con un editor de confianza aparte y añadiendo
`repository-url: https://test.pypi.org/legacy/` al paso de publicación.

**El ejecutable falla y el paquete no.** Casi siempre es que PyInstaller no se
llevó algo que solo se importa de manera indirecta. El síntoma se ve en el paso
*Comprobar que se llevó todo*, y se arregla añadiéndolo a `hiddenimports` o a
`datas` en `packaging/cotejo.spec`.

**Windows avisa de que el ejecutable no es de confianza.** Es lo esperable: el
archivo no está firmado, y firmar cuesta dinero. En
[`instalar.md`](instalar.md) está explicado para quien lo descargue.
