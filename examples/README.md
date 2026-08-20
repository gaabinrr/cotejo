# Ejemplos

Dos clases de archivo, con propósitos distintos.

## Casos de laboratorio

Escritos a mano, de siete filas, pensados para leerse enteros de un vistazo. Cada uno contiene
duplicados evidentes y trampas que se les parecen mucho.

| Archivo | Perfil | Qué contiene |
|---|---|---|
| `abarrotes.csv` | `retail_inventory` | El mismo jugo capturado dos veces, y el mismo jugo en otra presentación |
| `refacciones.csv` | `industrial_catalog` | `M-066-68`, `M 066 68` y `M06668`; más dos códigos de la misma familia |
| `lista_proveedor.csv` | `retail_inventory` | Cinco artículos para buscar contra `abarrotes.csv`: tres ya existen, dos son altas nuevas |

Son los que usan las pruebas de aceptación: si algo se rompe, el fallo se entiende sin abrir un
depurador.

```bash
cotejo run industrial_catalog examples/refacciones.csv --show-groups 1
cotejo search retail_inventory examples/lista_proveedor.csv examples/abarrotes.csv --show 5
```

## Catálogos con la respuesta conocida

Generados, de 120 filas, uno por dominio. Cada uno viene con su `_verdad.csv` al lado, que dice
qué parejas se sembraron como duplicados y cuáles como trampas.

| Archivo | Perfil |
|---|---|
| `retail.csv` | `retail_inventory` |
| `industrial.csv` | `industrial_catalog` |
| `contacts.csv` | `crm_contacts` |
| `bibliography.csv` | `bibliography` |

```bash
cotejo evaluate crm_contacts examples/contacts.csv
```

Para regenerarlos: `python tools/make_sample.py`. Para uno más grande con el que probar
rendimiento: `cotejo sample retail -n 20000 -o catalogo.csv`.

## Reglas propias

`reglas_propias.py` y `perfil_propio.yaml` muestran cómo añadir un normalizador, un extractor y
un veto sin tocar el paquete. La guía completa está en
[`docs/reglas-propias.md`](../docs/reglas-propias.md).

```bash
cotejo validate examples/perfil_propio.yaml
cotejo explain  examples/perfil_propio.yaml -c talla -v "chica"
```
