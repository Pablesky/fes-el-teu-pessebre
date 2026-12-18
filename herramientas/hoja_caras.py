"""Hojas de comparación: por persona, el elfo original, su avatar y cada candidato ya pegado.

Uso: python hoja_caras.py <escena>
"""

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal import imagen  # noqa: E402

AQUI = PROYECTO / "trabajo" / "lote"  # datos del lote: cabezas, reparto, elecciones, hojas
escena = sys.argv[1]
datos = json.loads((AQUI / f"caras_escena_{escena}.json").read_text())
L, M = 230, 8
fuente = ImageFont.load_default(size=24)
peque = ImageFont.load_default(size=19)
NOMBRE = {"gemini-nano-banana-2.1": "NB2.1", "gemini-3-pro-image": "Pro"}

filas = []
for persona, d in datos.items():
    carpeta = PROYECTO / "trabajo" / "caras" / d["trabajo"]
    meta = json.loads((carpeta / "meta.json").read_text())
    recorte = imagen.abrir(carpeta / "recorte.png")
    piezas = [(recorte, "elfo"), (imagen.abrir(PROYECTO / "avatares" / f"{persona}.png"), "avatar")]
    for c in meta["candidatos"]:
        if not c.get("archivo"):
            continue
        cand = imagen.abrir(PROYECTO / c["archivo"])
        parche, _ = imagen.construir_parche(cand, recorte, tuple(meta["caja_cabeza_rec"]), imagen.LADO_MODELO)
        piezas.append((imagen.componer(recorte, [(parche, 0, 0)]), f"#{c['i'] + 1} {NOMBRE.get(c['modelo'], c['modelo'])}"))
    fila = Image.new("RGB", (120 + 5 * (L + M), L + 2 * M), (24, 26, 30))
    dib = ImageDraw.Draw(fila)
    dib.text((6, L // 2), persona, font=fuente, fill=(255, 210, 0), anchor="lm")
    x = 120
    for img, etiqueta in piezas:
        fila.paste(img.resize((L, L), Image.LANCZOS), (x, M))
        dib.text((x + 6, M + 4), etiqueta, font=peque, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
        x += L + M
    filas.append(fila)

mitad = (len(filas) + 1) // 2
for k, trozo in enumerate((filas[:mitad], filas[mitad:])):
    hoja = Image.new("RGB", (trozo[0].width, sum(f.height for f in trozo)), (24, 26, 30))
    y = 0
    for f in trozo:
        hoja.paste(f, (0, y))
        y += f.height
    hoja.save(AQUI / f"caras_escena_{escena}_hoja_{k}.jpg", quality=88)
    print(AQUI / f"caras_escena_{escena}_hoja_{k}.jpg", hoja.size)
