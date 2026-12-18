"""Genera 3 escenas base del taller de elfos con Nano Banana Pro a 4K, por la API del editor."""

import json
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal.servidor import crear_app  # noqa: E402

DESCRIPCION = """Santa's toy factory in full swing on Christmas Eve: a huge, cosy and gloriously chaotic workshop with conveyor belts, gift chutes, stacks of presents, wooden toys, rolls of wrapping paper and warm fairy lights. Thirteen of Santa's elves work in it. They wear green and red elf outfits with pointy ears and striped tights; hats are small and never hide their hair. Every elf is doing something different and funny, and every elf is looking happily towards the viewer:
- the bald elf with thick black glasses and a beard hangs upside down by his knees from a conveyor belt, inspecting a present (his head is upside down, face fully visible);
- the elf with short curly hair and a beard proudly wears a black graduation cap and holds up a thick book titled "From Structure to Dynamics";
- the elf with long curly hair and glasses is hopelessly tangled in a giant roll of red ribbon while wrapping a present;
- the elf with the backwards baseball cap rides a toy rocket that has just taken off;
- the elf with messy black hair and round glasses repairs a toy robot with a laptop;
- the elf with messy brown hair and a fringe juggles three Christmas baubles;
- the elf with long straight hair and dark glasses paints a wooden toy soldier with a tiny brush;
- the elf with a long braid drives a tiny forklift loaded with presents;
- the elf with long wavy hair slides down a gift chute with her arms up, laughing;
- the elf with very short hair and a beard balances a wobbly tower of presents in his arms;
- the elf with curtain bangs and light glasses checks the naughty-or-nice list, an endless scroll rolling across the floor;
- the elf with long wavy dark hair presses the big red button of a crazy gift-wrapping machine that shoots sparkles;
- the elf with short dark hair and a full beard rides a wooden rocking horse.
Wide shot, everyone in the middle ground at a similar distance from the camera, festive and funny."""

c = TestClient(crear_app(PROYECTO, "real"))
inicio = time.time()
r = c.post("/api/escena/generar", json={"descripcion": DESCRIPCION, "modelo": "gemini-3-pro-image", "tamano": "4K", "aspecto": "3:2", "n": 3})
print(f"HTTP {r.status_code} en {time.time() - inicio:.0f} s")
d = r.json()
if r.status_code != 200:
    print(d)
    sys.exit(1)
for x in d["candidatos"]:
    print({k: v for k, v in x.items() if k not in ("url", "texto")}, (x.get("texto") or "")[:150])
print("gasto real acumulado:", d["gastos"]["real"])
(PROYECTO / "trabajo" / "lote" / "escena_elfos.json").write_text(json.dumps(d, indent=1, ensure_ascii=False))
