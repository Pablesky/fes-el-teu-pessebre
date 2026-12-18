"""Regenera la cara de una persona en las 3 escenas y monta una hoja para elegir.

Uso: python rehacer_persona.py <persona> <n_nb21> <n_pro>
"""

import json
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont, ImageOps

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal import imagen  # noqa: E402
from postal.servidor import crear_app  # noqa: E402

REPARTO = {int(e): {int(i): p for i, p in r.items()} for e, r in json.loads((PROYECTO / "trabajo" / "lote" / "reparto.json").read_text()).items()}

AQUI = PROYECTO / "trabajo" / "lote"  # datos del lote: cabezas, reparto, elecciones, hojas
NB, PRO = "gemini-nano-banana-2.1", "gemini-3-pro-image"
persona, n_nb, n_pro = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
cabezas = json.loads((AQUI / "cabezas.json").read_text())

trabajos = {}
with TestClient(crear_app(PROYECTO, "real")) as c:
    for escena in ("1", "2", "3"):
        idx = next(i for i, p in REPARTO[int(escena)].items() if p == persona)
        elfo = cabezas[escena]["elfos"][idx]
        c.post("/api/escena/usar", json={"ruta": cabezas[escena]["ruta"]})
        t = time.time()
        d = c.post("/api/cara/generar", json={"persona": persona, "caja_cabeza": elfo["caja"], "contexto": 2.0, "modelo": NB,
                                               "tamano": "1K", "n": n_nb, "rotacion": 180 if elfo.get("upside_down") else 0}).json()
        if n_pro:
            d = c.post("/api/mas", json={"trabajo": d["trabajo"], "n": n_pro, "modelo": PRO}).json()
        ok = sum(1 for x in d["candidatos"] if x.get("archivo"))
        print(f"escena {escena}: {ok}/{n_nb + n_pro} en {time.time() - t:.0f} s", flush=True)
        trabajos[escena] = d["trabajo"]
    print("gasto real acumulado:", c.get("/api/estado").json()["gastos"]["real"])
(AQUI / f"rehacer_{persona}.json").write_text(json.dumps(trabajos, indent=1))

# Hoja: por escena, fotos + avatar + elfo original + cada candidato ya pegado
L, M = 220, 8
fuente = ImageFont.load_default(size=19)
NOMBRE = {NB: "NB2.1", PRO: "Pro"}
filas = []
for escena, tid in trabajos.items():
    carpeta = PROYECTO / "trabajo" / "caras" / tid
    meta = json.loads((carpeta / "meta.json").read_text())
    recorte = imagen.abrir(carpeta / "recorte.png")
    piezas = [(ImageOps.fit(imagen.abrir(PROYECTO / r), (L, L), centering=(0.5, 0.3)), "foto") for r in meta["refs"][1:2]]
    piezas.append((imagen.abrir(PROYECTO / "avatares" / f"{persona}.png"), "avatar"))
    piezas.append((recorte, f"elfo esc. {escena}"))
    for cand in meta["candidatos"]:
        if cand.get("archivo"):
            parche, _ = imagen.construir_parche(imagen.abrir(PROYECTO / cand["archivo"]), recorte, tuple(meta["caja_cabeza_rec"]), imagen.LADO_MODELO)
            piezas.append((imagen.componer(recorte, [(parche, 0, 0)]), f"#{cand['i'] + 1} {NOMBRE[cand['modelo']]}"))
    fila = Image.new("RGB", (len(piezas) * (L + M) + M, L + 2 * M), (24, 26, 30))
    dib = ImageDraw.Draw(fila)
    for k, (img, etiqueta) in enumerate(piezas):
        fila.paste(img.resize((L, L), Image.LANCZOS), (M + k * (L + M), M))
        dib.text((M + k * (L + M) + 6, M + 4), etiqueta, font=fuente, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
    filas.append(fila)
hoja = Image.new("RGB", (max(f.width for f in filas), sum(f.height for f in filas)), (24, 26, 30))
y = 0
for f in filas:
    hoja.paste(f, (0, y))
    y += f.height
hoja.save(AQUI / f"rehacer_{persona}.jpg", quality=88)
print("hoja:", AQUI / f"rehacer_{persona}.jpg")
