"""Acepta la cara elegida de una persona en cada escena (tras rehacer_persona.py), vuelve a
exportar las postales y deja una comparación antes/después en salida/.

Uso: .venv/bin/python herramientas/aceptar_persona.py <persona> '<json {"1": n, "2": n, "3": n}>'

No llama a la API. Todo queda versionado: caras y postales en versiones/.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal import imagen  # noqa: E402
from postal.servidor import crear_app  # noqa: E402

LOTE = PROYECTO / "trabajo" / "lote"
persona, elegidos = sys.argv[1], json.loads(sys.argv[2])
trabajos = json.loads((LOTE / f"rehacer_{persona}.json").read_text())
cabezas = json.loads((LOTE / "cabezas.json").read_text())


def zona(ruta: Path, meta: dict) -> Image.Image:
    x, y, lado = meta["caja_recorte"]
    return imagen.abrir(ruta).crop((x, y, x + lado, y + lado)).resize((360, 360), Image.LANCZOS)


pares = []
with TestClient(crear_app(PROYECTO, "simulado")) as c:
    for escena, n in elegidos.items():
        meta = json.loads((PROYECTO / "trabajo" / "caras" / trabajos[escena] / "meta.json").read_text())
        c.post("/api/escena/usar", json={"ruta": cabezas[escena]["ruta"]})
        antes = zona(PROYECTO / "salida" / f"postal_{Path(cabezas[escena]['ruta']).stem}.png", meta)
        r = c.post("/api/capas/aceptar", json={"trabajo": trabajos[escena], "candidato": n - 1})
        assert r.status_code == 200, r.text
        exportada = c.post("/api/exportar").json()
        pares.append((escena, antes, zona(PROYECTO / exportada["ruta"], meta)))
        print(f"escena {escena}: {exportada['ruta']} · versión {exportada['version']}")

fuente = imagen.fuente(24)
hoja = Image.new("RGB", (len(pares) * 740 + 20, 410), (24, 26, 30))
d = ImageDraw.Draw(hoja)
for k, (escena, antes, despues) in enumerate(pares):
    x = 10 + k * 740
    hoja.paste(antes, (x, 40))
    hoja.paste(despues, (x + 370, 40))
    d.text((x, 8), f"escena {escena}: antes", font=fuente, fill=(255, 210, 0))
    d.text((x + 370, 8), "después", font=fuente, fill=(255, 210, 0))
destino = PROYECTO / "salida" / f"{persona.lower()}_antes_despues_{datetime.now():%Y%m%d-%H%M%S}.jpg"
hoja.save(destino, quality=90)
print("comparación:", destino.relative_to(PROYECTO))
