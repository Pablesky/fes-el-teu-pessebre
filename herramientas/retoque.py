"""Retoques puntuales de una escena (p. ej. el título de un libro) con Nano Banana Pro.

Generar candidatos (de pago):
  .venv/bin/python herramientas/retoque.py generar <escena 1|2|3> <nombre> "<x0,y0,x1,y1>" <n> "<prompt>"
Aceptar uno (gratis): lo pega como capa encima de todo, lo versiona y vuelve a exportar la postal:
  .venv/bin/python herramientas/retoque.py aceptar <trabajo> <número de candidato (1..)>

La caja es la zona que debe cambiar, en píxeles de la escena. El modelo ve un recorte
cuadrado alrededor y solo se pega lo que cambió dentro y junto a esa zona.
"""

import json
import secrets
import shutil
import sys
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal import imagen  # noqa: E402
from postal.ajustes import Rutas, cargar_ajustes, clave_api  # noqa: E402
from postal.motores import MotorGemini, Peticion  # noqa: E402
from postal.proyecto import Proyecto  # noqa: E402
from postal.servidor import crear_app  # noqa: E402

PRO = "gemini-3-pro-image"
rutas = Rutas(PROYECTO)
LOTE = PROYECTO / "trabajo" / "lote"


def generar(escena: str, nombre: str, caja_txt: str, n: int, prompt: str) -> None:
    proyecto = Proyecto(rutas)
    proyecto.poner_escena(PROYECTO / "escenas" / f"elfos_{escena}.png")
    compuesta = proyecto.componer()  # la escena con todas las caras actuales
    caja = tuple(float(v) for v in caja_txt.split(","))
    recorte_caja = imagen.caja_recorte(caja, 1.7, *compuesta.size)
    recorte = imagen.recortar(compuesta, recorte_caja)
    caja_rec = imagen.caja_en_recorte(caja, recorte_caja)
    tid = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
    carpeta = rutas.trabajo / "retoques" / tid
    carpeta.mkdir(parents=True)
    recorte.save(carpeta / "recorte.png")
    motor = MotorGemini(rutas, cargar_ajustes(rutas), clave_api(rutas))
    resultados = motor.generar_varias([
        Peticion(tarea="retoque", prompt=prompt, imagenes=[recorte], modelo=PRO, tamano="1K", aspecto="1:1", variante=k)
        for k in range(n)
    ])
    candidatos = []
    for k, r in enumerate(resultados):
        if isinstance(r, Exception):
            print(f"candidato {k + 1}: error {r}")
            continue
        r.imagen.save(carpeta / f"cand_{k}.png")
        candidatos.append({"i": k, "archivo": f"trabajo/retoques/{tid}/cand_{k}.png", "coste": round(r.coste, 4)})
    meta = {"id": tid, "nombre": nombre, "escena": f"escenas/elfos_{escena}.png", "caja": list(caja),
            "caja_recorte": list(recorte_caja), "caja_rec": list(caja_rec), "prompt": prompt, "modelo": PRO,
            "candidatos": candidatos, "fecha": datetime.now().isoformat(timespec="seconds")}
    (carpeta / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    # Hoja: original y cada candidato ya pegado
    L = 420
    piezas = [(recorte, "original")]
    for c in candidatos:
        parche, _ = imagen.construir_parche(imagen.abrir(PROYECTO / c["archivo"]), recorte, caja_rec, imagen.LADO_MODELO, 1.2, 0.15)
        piezas.append((imagen.componer(recorte, [(parche, 0, 0)]), f"#{c['i'] + 1}"))
    hoja = Image.new("RGB", (len(piezas) * (L + 8) + 8, L + 16), (24, 26, 30))
    d = ImageDraw.Draw(hoja)
    for k, (img, t) in enumerate(piezas):
        hoja.paste(img.resize((L, L), Image.LANCZOS), (8 + k * (L + 8), 8))
        d.text((14 + k * (L + 8), 12), t, font=imagen.fuente(24), fill=(255, 210, 0), stroke_width=3, stroke_fill=(0, 0, 0))
    LOTE.mkdir(parents=True, exist_ok=True)
    hoja.save(LOTE / f"retoque_{nombre}_{tid}.jpg", quality=90)
    print("trabajo:", tid, "· hoja:", (LOTE / f"retoque_{nombre}_{tid}.jpg").relative_to(PROYECTO),
          "· gasto real acumulado:", motor.libro.totales()["real"])


def aceptar(tid: str, n: int) -> None:
    carpeta = rutas.trabajo / "retoques" / tid
    meta = json.loads((carpeta / "meta.json").read_text())
    c = next(c for c in meta["candidatos"] if c["i"] == n - 1)
    x, y, lado = meta["caja_recorte"]
    parche, info = imagen.construir_parche(imagen.abrir(PROYECTO / c["archivo"]), imagen.abrir(carpeta / "recorte.png"),
                                           tuple(meta["caja_rec"]), lado, 1.2, 0.15)
    destino = rutas.trabajo / "capas" / f"retoque_{meta['nombre']}_{tid}_{n - 1}.png"
    parche.save(destino)
    proyecto = Proyecto(rutas)
    proyecto.poner_escena(PROYECTO / meta["escena"])
    capa = {"persona": f"Retoque: {meta['nombre']}", "trabajo": tid, "candidato": n - 1, "x": x, "y": y, "lado": lado,
            "parche": str(destino.relative_to(PROYECTO)), "caja_cabeza": meta["caja"], "contexto": 1.7, "rotacion": 0,
            "escala_mascara": 1.2, "difuminado": 0.15, "alinear": True, "color": True, "auto": True, "visible": True, "info": info}
    proyecto.quitar_capa(capa["persona"])  # si había un retoque anterior con ese nombre, este va el último (encima)
    proyecto.poner_capa(capa)
    escena = Path(meta["escena"]).stem
    version = rutas.versiones / "retoques" / escena / meta["nombre"]
    version.mkdir(parents=True, exist_ok=True)
    nombre_v = f"{datetime.now():%Y%m%d-%H%M%S}_{tid}_c{n}"
    shutil.copyfile(destino, version / f"{nombre_v}.png")
    (version / f"{nombre_v}.json").write_text(json.dumps(capa, indent=1, ensure_ascii=False))
    with TestClient(crear_app(PROYECTO, "simulado")) as cliente:  # exportar no llama a la API
        exportada = cliente.post("/api/exportar").json()
    print("retoque aceptado · postal:", exportada["ruta"], "· versión:", exportada["version"])


if __name__ == "__main__":
    if sys.argv[1] == "generar":
        generar(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), sys.argv[6])
    elif sys.argv[1] == "aceptar":
        aceptar(sys.argv[2], int(sys.argv[3]))
    else:
        sys.exit(__doc__)
