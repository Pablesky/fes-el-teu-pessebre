"""Mosaico navideño con los avatares de todo el despacho, todos sobre el mismo fondo.

Uso: .venv/bin/python herramientas/mosaico.py [es] [ca] [en]   (sin idiomas: los tres; no llama a la API)

Cada avatar se recorta con el modelo BiRefNet (rembg, en local) y se pone sobre el mismo fondo marfil,
así no se ven luces y árboles distintos detrás de cada uno. Los recortes se guardan en trabajo/mosaico/sin_fondo/
y solo se rehacen si cambia el avatar. Salida: salida/mosaico_avatares.png (castellano), _ca y _en, cada uno
también como versión en versiones/mosaicos/.
"""

import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal import imagen  # noqa: E402
from postal.ajustes import Rutas  # noqa: E402
from postal.proyecto import listar_personas  # noqa: E402

ORO, CREMA = (242, 193, 78), (246, 238, 222)
ANCHO, ALTO = 3000, 2240
D, HUECO = 430, 70  # diámetro de cada avatar y separación
FILAS = (5, 4, 4)
TEXTOS = {
    "es": ("Feliz Navidad 2026", "Los elfos del despacho"),
    "ca": ("Bon Nadal 2026", "Els elfs del despatx"),
    "en": ("Merry Christmas 2026", "The office elves"),
}
SIN_FONDO = PROYECTO / "trabajo" / "mosaico" / "sin_fondo"


def fuente_ttc(ruta: str, tam: int, estilo: str | None = None) -> ImageFont.FreeTypeFont:
    """Abre una fuente de una colección .ttc buscando el estilo pedido (p. ej. 'Demi Bold')."""
    for i in range(16):
        try:
            f = ImageFont.truetype(ruta, tam, index=i)
        except OSError:
            break
        if estilo is None or f.getname()[1] == estilo:
            return f
    return ImageFont.truetype(ruta, tam)


def fondo_comun(lado: int) -> np.ndarray:
    """El mismo fondo para todos: marfil cálido, un poco más claro detrás de la cabeza."""
    yy, xx = np.mgrid[0:lado, 0:lado] / (lado - 1) - 0.5
    r = np.clip(np.sqrt(xx ** 2 + (yy + 0.08) ** 2) / 0.62, 0, 1)[..., None]
    centro, borde = np.array([246, 237, 220]), np.array([224, 205, 178])
    return (centro * (1 - r) + borde * r) / 255


_sesion = None


def avatar_sin_fondo(p) -> Image.Image:
    """Avatar recortado (RGBA, con el color del borde limpio del fondo original). Se guarda y se reutiliza."""
    global _sesion
    destino = SIN_FONDO / f"{p.id}.png"
    if destino.exists() and destino.stat().st_mtime >= p.avatar.stat().st_mtime:
        return Image.open(destino)
    from pymatting import estimate_foreground_ml
    from rembg import new_session, remove
    if _sesion is None:
        _sesion = new_session("birefnet-general")
    img = imagen.abrir(p.avatar).convert("RGB")
    alfa = np.asarray(remove(img, session=_sesion, only_mask=True), dtype=np.float64) / 255
    color = estimate_foreground_ml(np.asarray(img, dtype=np.float64) / 255, alfa)
    rgba = np.dstack([np.clip(color, 0, 1), alfa])
    destino.parent.mkdir(parents=True, exist_ok=True)
    recorte = Image.fromarray((rgba * 255).round().astype(np.uint8), "RGBA")
    recorte.save(destino)
    print("recortado:", p.id, flush=True)
    return recorte


def avatar_fondo_comun(p) -> Image.Image:
    rec = np.asarray(avatar_sin_fondo(p), dtype=np.float64) / 255
    a = rec[..., 3:]
    salida = rec[..., :3] * a + fondo_comun(rec.shape[0]) * (1 - a)
    return Image.fromarray((np.clip(salida, 0, 1) * 255).round().astype(np.uint8))


def lienzo_base() -> Image.Image:
    """Fondo verde abeto con degradado, nieve y la guirnalda de luces arriba (igual en todos los idiomas)."""
    y = np.linspace(0, 1, ALTO)[:, None, None]
    arriba, abajo = np.array([16, 66, 48]), np.array([8, 34, 26])
    fondo = (arriba * (1 - y) + abajo * y).repeat(ANCHO, axis=1).astype(np.uint8)
    lienzo = Image.fromarray(fondo).convert("RGBA")
    rng = np.random.default_rng(2026)
    nieve = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
    dn = ImageDraw.Draw(nieve)
    for _ in range(700):
        x, yy, r = rng.uniform(0, ANCHO), rng.uniform(0, ALTO), rng.uniform(1.5, 5.5)
        dn.ellipse((x - r, yy - r, x + r, yy + r), fill=(255, 255, 255, int(rng.uniform(25, 110))))
    lienzo.alpha_composite(nieve.filter(ImageFilter.GaussianBlur(0.8)))
    guirnalda = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
    dg = ImageDraw.Draw(guirnalda)
    xs = np.linspace(-40, ANCHO + 40, 400)
    ys = 70 + 38 * np.sin(xs / ANCHO * 2 * np.pi * 3) ** 2
    dg.line(list(zip(xs, ys)), fill=(30, 22, 18, 255), width=5)
    brillo = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
    db = ImageDraw.Draw(brillo)
    colores = [(255, 214, 90), (232, 70, 70), (90, 200, 120), (100, 160, 255)]
    for k, x in enumerate(np.arange(30, ANCHO, 75)):
        yb = 70 + 38 * np.sin(x / ANCHO * 2 * np.pi * 3) ** 2 + 16
        c = colores[k % 4]
        db.ellipse((x - 26, yb - 26, x + 26, yb + 26), fill=c + (120,))
        dg.ellipse((x - 10, yb - 14, x + 10, yb + 14), fill=c + (255,))
        dg.rectangle((x - 6, yb - 22, x + 6, yb - 12), fill=(60, 50, 40, 255))
    lienzo.alpha_composite(brillo.filter(ImageFilter.GaussianBlur(14)))
    lienzo.alpha_composite(guirnalda)
    return lienzo


def medallon(img: Image.Image) -> Image.Image:
    """Avatar recortado en círculo con aro dorado (dibujado a 4x para que el borde quede suave)."""
    s = 4
    grande = D * s
    marco = Image.new("RGBA", (grande + 40 * s, grande + 40 * s), (0, 0, 0, 0))
    centro = marco.width // 2
    dm = ImageDraw.Draw(marco)
    dm.ellipse((centro - grande // 2 - 16 * s, centro - grande // 2 - 16 * s, centro + grande // 2 + 16 * s, centro + grande // 2 + 16 * s), fill=(150, 108, 30, 255))
    dm.ellipse((centro - grande // 2 - 11 * s, centro - grande // 2 - 11 * s, centro + grande // 2 + 11 * s, centro + grande // 2 + 11 * s), fill=ORO + (255,))
    mascara = Image.new("L", (grande, grande), 0)
    ImageDraw.Draw(mascara).ellipse((0, 0, grande - 1, grande - 1), fill=255)
    marco.paste(img.resize((grande, grande), Image.LANCZOS), (centro - grande // 2, centro - grande // 2), mascara)
    return marco.resize((marco.width // s, marco.height // s), Image.LANCZOS)


def mosaico(idioma: str, base: Image.Image, avatares: list) -> Path:
    titulo_txt, subtitulo_txt = TEXTOS[idioma]
    titulo = fuente_ttc("/System/Library/Fonts/Supplemental/SnellRoundhand.ttc", 170, "Bold")
    subtitulo = fuente_ttc("/System/Library/Fonts/Avenir Next.ttc", 54, "Medium")
    nombre = fuente_ttc("/System/Library/Fonts/Avenir Next.ttc", 52, "Demi Bold")
    lienzo = base.copy()
    d = ImageDraw.Draw(lienzo)
    sombra = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
    ImageDraw.Draw(sombra).text((ANCHO // 2 + 6, 262), titulo_txt, font=titulo, anchor="mm", fill=(0, 0, 0, 150))
    lienzo.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(6)))
    d.text((ANCHO // 2, 256), titulo_txt, font=titulo, anchor="mm", fill=ORO)
    d.text((ANCHO // 2, 380), subtitulo_txt, font=subtitulo, anchor="mm", fill=CREMA)
    k, top = 0, 470
    for n in FILAS:
        x0 = (ANCHO - (n * D + (n - 1) * HUECO)) // 2
        for j in range(n):
            p, m = avatares[k]
            k += 1
            cx, cy = x0 + j * (D + HUECO) + D // 2, top + D // 2
            sombra = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
            ImageDraw.Draw(sombra).ellipse((cx - D // 2 - 10, cy - D // 2 + 6, cx + D // 2 + 22, cy + D // 2 + 30), fill=(0, 0, 0, 140))
            lienzo.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(14)))
            lienzo.alpha_composite(m, (cx - m.width // 2, cy - m.height // 2))
            d.text((cx, top + D + 58), p.nombre, font=nombre, anchor="mm", fill=CREMA)
        top += D + 130
    final = lienzo.convert("RGB")
    # Cada mosaico queda como versión; en salida/ va el último de cada idioma
    sufijo = "" if idioma == "es" else f"_{idioma}"
    version = PROYECTO / "versiones" / "mosaicos" / f"mosaico_avatares_{idioma}_{datetime.now():%Y%m%d-%H%M%S}.png"
    version.parent.mkdir(parents=True, exist_ok=True)
    final.save(version)
    final.save(version.with_suffix(".jpg"), quality=93)
    destino = PROYECTO / "salida" / f"mosaico_avatares{sufijo}.png"
    shutil.copyfile(version, destino)
    shutil.copyfile(version.with_suffix(".jpg"), destino.with_suffix(".jpg"))
    print(destino.relative_to(PROYECTO), final.size, "· versión:", version.relative_to(PROYECTO))
    return destino


def main(idiomas: list[str]) -> None:
    personas = listar_personas(Rutas(PROYECTO))
    assert len(personas) == sum(FILAS), len(personas)
    avatares = [(p, medallon(avatar_fondo_comun(p))) for p in personas]
    base = lienzo_base()
    for idioma in idiomas or list(TEXTOS):
        mosaico(idioma, base, avatares)


if __name__ == "__main__":
    pedidos = sys.argv[1:]
    if any(i not in TEXTOS for i in pedidos):
        sys.exit(__doc__)
    main(pedidos)
