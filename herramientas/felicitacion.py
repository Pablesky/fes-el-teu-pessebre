"""Añade una franja de felicitación debajo de una postal (no tapa nada de la escena).

Uso: .venv/bin/python herramientas/felicitacion.py <escena> "<título>" "<subtítulo>" <sufijo>
  p. ej.: herramientas/felicitacion.py elfos_2 "Bon Nadal 2026" "des del GPI" ca

Lee salida/postal_<escena>.png. Guarda cada versión en versiones/postales_final/<escena>/ y
la última en salida/postal_final_<escena>_<sufijo>.png (y .jpg). No llama a la API.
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

ORO, CREMA = (242, 193, 78), (246, 238, 222)


def fuente_ttc(ruta: str, tam: int, estilo: str) -> ImageFont.FreeTypeFont:
    for i in range(16):
        try:
            f = ImageFont.truetype(ruta, tam, index=i)
        except OSError:
            break
        if f.getname()[1] == estilo:
            return f
    return imagen.fuente(tam)


escena, titulo, subtitulo, sufijo = sys.argv[1:5]
postal = imagen.abrir(PROYECTO / "salida" / f"postal_{escena}.png")
W, H = postal.size
B = int(H * 0.18)  # alto de la franja

# Franja: verde abeto con degradado y nieve
y = np.linspace(0, 1, B)[:, None, None]
franja = (np.array([18, 70, 50]) * (1 - y) + np.array([8, 34, 26]) * y).repeat(W, axis=1).astype(np.uint8)
lienzo = Image.new("RGBA", (W, H + B))
lienzo.paste(postal, (0, 0))
lienzo.paste(Image.fromarray(franja), (0, H))
capa = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
d = ImageDraw.Draw(capa)
rng = np.random.default_rng(2026)
for _ in range(int(W * B / 9000)):
    x, yy, r = rng.uniform(0, W), rng.uniform(H + 20, H + B), rng.uniform(1.5, 5)
    d.ellipse((x - r, yy - r, x + r, yy + r), fill=(255, 255, 255, int(rng.uniform(25, 100))))
lienzo.alpha_composite(capa.filter(ImageFilter.GaussianBlur(0.8)))

# Filo dorado y guirnalda de luces en el borde superior de la franja
d = ImageDraw.Draw(lienzo)
d.rectangle((0, H, W, H + 10), fill=ORO + (255,))
brillo = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
db, dg = ImageDraw.Draw(brillo), ImageDraw.Draw(lienzo)
xs = np.linspace(-40, W + 40, 600)
ys = H + 34 + 34 * np.sin(xs / W * 2 * np.pi * 4) ** 2
dg.line(list(zip(xs, ys)), fill=(30, 22, 18, 255), width=6)
colores = [(255, 214, 90), (232, 70, 70), (90, 200, 120), (100, 160, 255)]
for k, x in enumerate(np.arange(40, W, 110)):
    yb = H + 34 + 34 * np.sin(x / W * 2 * np.pi * 4) ** 2 + 20
    c = colores[k % 4]
    db.ellipse((x - 34, yb - 34, x + 34, yb + 34), fill=c + (120,))
    dg.rectangle((x - 8, yb - 28, x + 8, yb - 14), fill=(60, 50, 40, 255))
    dg.ellipse((x - 13, yb - 18, x + 13, yb + 18), fill=c + (255,))
lienzo.alpha_composite(brillo.filter(ImageFilter.GaussianBlur(18)))
lienzo.alpha_composite(Image.new("RGBA", lienzo.size, (0, 0, 0, 0)))

# Textos
f_titulo = fuente_ttc("/System/Library/Fonts/Supplemental/SnellRoundhand.ttc", int(B * 0.42), "Bold")
f_sub = fuente_ttc("/System/Library/Fonts/Avenir Next.ttc", int(B * 0.15), "Demi Bold")
cx, y_titulo, y_sub = W // 2, H + int(B * 0.47), H + int(B * 0.80)
sombra = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
ImageDraw.Draw(sombra).text((cx + 8, y_titulo + 8), titulo, font=f_titulo, anchor="mm", fill=(0, 0, 0, 160))
lienzo.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(8)))
d = ImageDraw.Draw(lienzo)
d.text((cx, y_titulo), titulo, font=f_titulo, anchor="mm", fill=ORO)
d.text((cx, y_sub), subtitulo, font=f_sub, anchor="mm", fill=CREMA)

final = lienzo.convert("RGB")
version = PROYECTO / "versiones" / "postales_final" / escena / f"postal_final_{escena}_{sufijo}_{datetime.now():%Y%m%d-%H%M%S}.png"
version.parent.mkdir(parents=True, exist_ok=True)
final.save(version)
final.save(version.with_suffix(".jpg"), quality=93)
destino = PROYECTO / "salida" / f"postal_final_{escena}_{sufijo}.png"
shutil.copyfile(version, destino)
shutil.copyfile(version.with_suffix(".jpg"), destino.with_suffix(".jpg"))
print(destino.relative_to(PROYECTO), final.size, "· versión:", version.relative_to(PROYECTO))
