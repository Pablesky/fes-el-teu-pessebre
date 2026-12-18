"""Genera avatares nuevos para una persona y monta una hoja para compararlos con sus fotos.

Uso: python rehacer_avatar.py <persona> <n_nb21> <n_pro>
"""

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageOps

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal import imagen  # noqa: E402
from postal.servidor import crear_app  # noqa: E402

AQUI = PROYECTO / "trabajo" / "lote"  # datos del lote: cabezas, reparto, elecciones, hojas
NB, PRO = "gemini-nano-banana-2.1", "gemini-3-pro-image"
persona, n_nb, n_pro = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])

with TestClient(crear_app(PROYECTO, "real")) as c:
    d = c.post("/api/avatar/generar", json={"persona": persona, "modelo": NB, "tamano": "1K", "n": n_nb}).json()
    if n_pro:
        d = c.post("/api/mas", json={"trabajo": d["trabajo"], "n": n_pro, "modelo": PRO}).json()
    print("candidatos:", sum(1 for x in d["candidatos"] if x.get("archivo")), "· gasto real acumulado:", d["gastos"]["real"])
(AQUI / f"avatar_{persona}.json").write_text(json.dumps({"trabajo": d["trabajo"]}))

L = 300
piezas = [(ImageOps.fit(imagen.abrir(f), (L, L), centering=(0.5, 0.35)), "foto") for f in sorted((PROYECTO / "personas" / persona).glob("*.jpg"))]
piezas.append((imagen.abrir(PROYECTO / "avatares" / f"{persona}.png"), "avatar actual"))
for x in d["candidatos"]:
    if x.get("archivo"):
        piezas.append((imagen.abrir(PROYECTO / x["archivo"]), f"#{x['i'] + 1} {'Pro' if x['modelo'] == PRO else 'NB2.1'}"))
hoja = Image.new("RGB", (len(piezas) * (L + 8) + 8, L + 16), (24, 26, 30))
dib = ImageDraw.Draw(hoja)
for k, (img, t) in enumerate(piezas):
    hoja.paste(img.resize((L, L), Image.LANCZOS), (8 + k * (L + 8), 8))
    dib.text((14 + k * (L + 8), 12), t, font=imagen.fuente(20), fill=(255, 210, 0), stroke_width=3, stroke_fill=(0, 0, 0))
hoja.save(AQUI / f"avatar_{persona}.jpg", quality=90)
print("hoja:", AQUI / f"avatar_{persona}.jpg")
