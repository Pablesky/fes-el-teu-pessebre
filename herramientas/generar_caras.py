"""Genera candidatos de cara para todos los elfos de una escena, en paralelo, por la API del editor.

Uso: python generar_caras.py <escena 1|2|3> <n_nb21> <n_pro>
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal.servidor import crear_app  # noqa: E402

AQUI = PROYECTO / "trabajo" / "lote"  # datos del lote: cabezas, reparto, elecciones, hojas
NB, PRO = "gemini-nano-banana-2.1", "gemini-3-pro-image"
REPARTO = {int(e): {int(i): p for i, p in r.items()} for e, r in json.loads((PROYECTO / "trabajo" / "lote" / "reparto.json").read_text()).items()}

escena = int(sys.argv[1])
n_nb, n_pro = int(sys.argv[2]), int(sys.argv[3])
cabezas = json.loads((AQUI / "cabezas.json").read_text())[str(escena)]

with TestClient(crear_app(PROYECTO, "real")) as c:
    estado = c.post("/api/escena/usar", json={"ruta": cabezas["ruta"]}).json()
    print("escena:", estado["escena"]["ruta"], flush=True)

    def una(item):
        idx, persona = item
        elfo = cabezas["elfos"][idx]
        rot = 180 if elfo.get("upside_down") else 0
        t = time.time()
        r = c.post("/api/cara/generar", json={"persona": persona, "caja_cabeza": elfo["caja"], "contexto": 2.0,
                                               "modelo": NB, "tamano": "1K", "n": n_nb, "rotacion": rot})
        if r.status_code != 200:
            return persona, {"error": r.text[:300]}
        d = r.json()
        if n_pro:
            r2 = c.post("/api/mas", json={"trabajo": d["trabajo"], "n": n_pro, "modelo": PRO})
            d = r2.json() if r2.status_code == 200 else {**d, "error_pro": r2.text[:300]}
        ok = sum(1 for x in d["candidatos"] if x.get("archivo"))
        errores = [x["error"][:150] for x in d["candidatos"] if x.get("error")]
        print(f"{persona:8s} elfo {idx:2d}{' (boca abajo)' if rot else ''}: {ok}/{n_nb + n_pro} en {time.time() - t:3.0f} s {errores or ''}", flush=True)
        return persona, {"elfo": idx, "rotacion": rot, "trabajo": d["trabajo"], "candidatos": d["candidatos"]}

    inicio = time.time()
    with ThreadPoolExecutor(max_workers=5) as ex:
        resultados = dict(ex.map(una, REPARTO[escena].items()))
    gastos = c.get("/api/estado").json()["gastos"]
print(f"escena {escena} en {time.time() - inicio:.0f} s · gasto real acumulado {gastos['real']:.3f} $")
(AQUI / f"caras_escena_{escena}.json").write_text(json.dumps(resultados, indent=1, ensure_ascii=False))
