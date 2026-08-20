"""Dibuja el icono de la aplicación.

Dos fichas casi iguales, una encima de otra: es exactamente de lo que trata el
programa. La de delante lleva su dato marcado en el color de acento porque es
la que se está mirando.

Se genera con código y no a mano para que sea reproducible y para que cambiar
el color de la interfaz no deje el icono desparejado::

    python tools/make_icon.py

Necesita Pillow, que no es dependencia del proyecto: el icono se dibuja una vez
y se versiona ya hecho.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

DESTINO = Path(__file__).resolve().parents[1] / "packaging"

#: Los mismos colores de la interfaz (``cotejo.gui.theme``).
INK = (11, 11, 11, 255)
ACCENT = (42, 120, 214, 255)
PAPER = (252, 252, 251, 255)
MUTED = (137, 135, 129, 255)
MUTED_BAR = (176, 174, 168, 255)

#: Tamaños que Windows pide de un .ico. El de 16 px es el que se ve en la barra
#: de tareas, así que el dibujo tiene que aguantar ahí: por eso son dos formas
#: grandes y nada más.
SIZES = [16, 24, 32, 48, 64, 128, 256]


def draw(size: int) -> Image.Image:
    """El icono a un tamaño. Se dibuja 8× y se reduce, para bordes limpios."""
    s = size * 8
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.22), fill=INK)

    card = (int(s * 0.46), int(s * 0.30))
    _card(pen, s, (int(s * 0.34), int(s * 0.16)), card, MUTED, MUTED_BAR, ancho=0.22)
    _card(pen, s, (int(s * 0.14), int(s * 0.48)), card, PAPER, ACCENT, ancho=0.26)
    return image.resize((size, size), Image.LANCZOS)


def _card(pen, s, origin, size, fill, bar, ancho: float) -> None:
    x, y = origin
    w, h = size
    pen.rounded_rectangle([x, y, x + w, y + h], radius=int(s * 0.055), fill=fill)
    pen.rounded_rectangle(
        [
            x + int(s * 0.06),
            y + int(h * 0.36),
            x + int(s * 0.06) + int(s * ancho),
            y + int(h * 0.36) + int(s * 0.065),
        ],
        radius=int(s * 0.02),
        fill=bar,
    )


def main() -> None:
    DESTINO.mkdir(exist_ok=True)
    images = [draw(size) for size in SIZES]
    images[-1].save(DESTINO / "cotejo.ico", format="ICO", sizes=[(s, s) for s in SIZES])
    images[-1].save(DESTINO / "cotejo.png")
    print(f"escrito: {DESTINO / 'cotejo.ico'} ({len(SIZES)} tamaños)")


if __name__ == "__main__":
    main()
