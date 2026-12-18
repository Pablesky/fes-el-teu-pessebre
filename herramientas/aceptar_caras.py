"""Acepta el candidato elegido de cada persona como capa de una escena y exporta la postal.

Uso: .venv/bin/python herramientas/aceptar_caras.py <escena 1|2|3> '<json {persona: número de candidato (1..)}>'

No llama a la API. Las caras aceptadas y la postal quedan versionadas solas en versiones/;
en salida/postal_<escena>.png queda la última.
"""

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal import imagen  # noqa: E402
from postal.servidor import crear_app  # noqa: E402

LOTE = PROYECTO / "trabajo" / "lote"
escena = sys.argv[1]
elegidos = json.loads(sys.argv[2])
datos = json.loads((LOTE / f"caras_escena_{escena}.json").read_text())
cabezas = json.loads((LOTE / "cabezas.json").read_text())[escena]

with TestClient(crear_app(PROYECTO, "simulado")) as c:
    c.post("/api/escena/usar", json={"ruta": cabezas["ruta"]})
    for persona, n in elegidos.items():
        r = c.post("/api/capas/aceptar", json={"trabajo": datos[persona]["trabajo"], "candidato": n - 1})
        assert r.status_code == 200, (persona, r.text)
    print("capas en la escena:", len(c.get("/api/estado").json()["capas"]))
    exportada = c.post("/api/exportar").json()

print("postal:", exportada["ruta"], "· versión:", exportada["version"])
vista = imagen.abrir(PROYECTO / exportada["ruta"])
vista.thumbnail((2000, 2000))
vista.save(LOTE / f"postal_escena_{escena}_vista.jpg", quality=88)
