import json

import pytest
from fastapi.testclient import TestClient

from postal.demo import crear_demo
from postal.servidor import crear_app

ITERAR = "gemini-nano-banana-2.1"


@pytest.fixture()
def cliente(tmp_path):
    cajas = crear_demo(tmp_path)
    ajustes = json.loads((tmp_path / "ajustes.json").read_text(encoding="utf-8"))
    ajustes["latencia_simulada"] = 0
    (tmp_path / "ajustes.json").write_text(json.dumps(ajustes), encoding="utf-8")
    return TestClient(crear_app(tmp_path, "simulado")), cajas


def test_flujo_completo_de_una_cara(cliente):
    c, cajas = cliente
    estado = c.get("/api/estado").json()
    assert estado["modo"] == "simulado" and estado["escena"] and len(estado["personas"]) == 12
    persona = estado["personas"][0]["id"]

    r = c.post("/api/cara/generar", json={"persona": persona, "caja_cabeza": cajas[0], "contexto": 2.5, "modelo": ITERAR, "tamano": "1K", "n": 2})
    assert r.status_code == 200, r.text
    trabajo = r.json()
    assert len([x for x in trabajo["candidatos"] if x.get("url")]) == 2
    assert c.get(trabajo["candidatos"][0]["url"]).status_code == 200

    params = {"trabajo": trabajo["trabajo"], "candidato": 0, "escala_mascara": 1.3, "difuminado": 0.25, "alinear": True, "color": True}
    previa = c.post("/api/cara/procesar", json=params).json()
    assert previa["previa"].startswith("data:image/webp;base64,")
    assert previa["info"]["alineado"]["ok"], previa["info"]

    estado = c.post("/api/capas/aceptar", json=params).json()
    assert [x["persona"] for x in estado["capas"]] == [persona]
    assert estado["personas"][0]["tiene_capa"]
    assert estado["gastos"]["real"] == 0 and estado["gastos"]["llamadas_simuladas"] == 2

    mas = c.post("/api/mas", json={"trabajo": trabajo["trabajo"], "n": 1}).json()
    assert len(mas["candidatos"]) == 3

    exportada = c.post("/api/exportar").json()
    assert c.get(exportada["png"]).status_code == 200


def test_avatar_y_escena(cliente):
    c, _ = cliente
    persona = c.get("/api/estado").json()["personas"][1]["id"]
    r = c.post("/api/avatar/generar", json={"persona": persona, "modelo": ITERAR, "tamano": "1K", "n": 1}).json()
    estado = c.post("/api/avatar/aceptar", json={"trabajo": r["trabajo"], "candidato": 0}).json()
    assert next(p for p in estado["personas"] if p["id"] == persona)["avatar"]

    r = c.post("/api/escena/generar", json={"descripcion": "Una escena", "modelo": "gemini-3-pro-image", "tamano": "1K", "aspecto": "16:9", "n": 1}).json()
    estado = c.post("/api/escena/aceptar", json={"trabajo": r["trabajo"], "candidato": 0}).json()
    assert estado["escena"]["ancho"] > estado["escena"]["alto"]
    assert estado["capas"] == []


def test_todo_queda_versionado(cliente, tmp_path):
    from pathlib import Path

    c, cajas = cliente
    persona = c.get("/api/estado").json()["personas"][0]["id"]
    for _ in range(2):  # la misma persona dos veces: la segunda sustituye a la primera...
        r = c.post("/api/cara/generar", json={"persona": persona, "caja_cabeza": cajas[0], "modelo": ITERAR, "n": 1}).json()
        c.post("/api/capas/aceptar", json={"trabajo": r["trabajo"], "candidato": 0})
    escena = Path(c.get("/api/estado").json()["escena"]["ruta"]).stem
    caras = sorted((tmp_path / "versiones" / "caras" / escena / persona).glob("*.png"))
    assert len(caras) == 2 and all(p.with_suffix(".json").exists() for p in caras)  # ...pero las dos quedan

    r = c.post("/api/avatar/generar", json={"persona": persona, "modelo": ITERAR, "n": 1}).json()
    c.post("/api/avatar/aceptar", json={"trabajo": r["trabajo"], "candidato": 0})
    assert len(list((tmp_path / "versiones" / "avatares" / persona).glob("*.png"))) == 1

    e1, e2 = c.post("/api/exportar").json(), c.post("/api/exportar").json()
    assert e1["ruta"] == e2["ruta"] == f"salida/postal_{escena}.png"
    assert e1["version"] != e2["version"]
    assert (tmp_path / e1["version"]).exists() and (tmp_path / e2["version"]).exists()


def test_cada_escena_guarda_sus_caras_y_el_giro_se_deshace(cliente, tmp_path):
    import numpy as np
    from PIL import Image

    c, cajas = cliente
    estado = c.get("/api/estado").json()
    escena_a = estado["escena"]["ruta"]
    persona = estado["personas"][0]["id"]
    r = c.post("/api/cara/generar", json={"persona": persona, "caja_cabeza": cajas[0], "modelo": ITERAR, "n": 1, "rotacion": 180}).json()
    params = {"trabajo": r["trabajo"], "candidato": 0}
    estado = c.post("/api/capas/aceptar", json=params).json()
    capa = estado["capas"][0]
    assert capa["rotacion"] == 180
    # El parche, ya girado de vuelta, tiene su zona opaca centrada en la cabeza de la escena
    alfa = np.asarray(Image.open(tmp_path / capa["parche"]).getchannel("A")).astype(float)
    ys, xs = np.nonzero(alfa > 128)
    x0, y0, x1, y1 = capa["caja_cabeza"]
    assert abs(xs.mean() - ((x0 + x1) / 2 - capa["x"])) < 0.05 * capa["lado"]
    assert abs(ys.mean() - ((y0 + y1) / 2 - capa["y"])) < 0.05 * capa["lado"]

    # Otra escena empieza sin caras...
    r = c.post("/api/escena/generar", json={"descripcion": "Otra", "modelo": ITERAR, "tamano": "1K", "aspecto": "3:2", "n": 1}).json()
    assert c.post("/api/escena/aceptar", json={"trabajo": r["trabajo"], "candidato": 0}).json()["capas"] == []
    # ...y al volver a la primera, sus caras siguen ahí
    estado = c.post("/api/escena/usar", json={"ruta": escena_a}).json()
    assert [x["persona"] for x in estado["capas"]] == [persona]


def test_solo_sirve_las_carpetas_de_datos(cliente):
    c, _ = cliente
    assert c.get("/media/personas/Ana/foto1.png").status_code == 200
    assert c.get("/media/ajustes.json").status_code == 403
    assert c.get("/media/%2E%2E/%2E%2E/etc/passwd").status_code in (403, 404)


def test_errores_de_peticion_son_claros(cliente):
    c, cajas = cliente
    r = c.post("/api/cara/generar", json={"persona": "Nadie", "caja_cabeza": cajas[0], "modelo": ITERAR})
    assert r.status_code == 404 and "personas/Nadie" in r.json()["detail"]
    r = c.post("/api/cara/generar", json={"persona": "Ana", "caja_cabeza": [10, 10, 12, 12], "modelo": ITERAR})
    assert r.status_code == 400
