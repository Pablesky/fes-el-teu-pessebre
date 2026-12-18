"""Localiza las cabezas de los elfos en las 3 escenas con un modelo de texto de Gemini."""

import json
import sys
from pathlib import Path

from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFont

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal import imagen  # noqa: E402
from postal.ajustes import Rutas, clave_api  # noqa: E402

AQUI = PROYECTO / "trabajo" / "lote"  # datos del lote: cabezas, reparto, elecciones, hojas
ESCENAS = {
    1: PROYECTO / "escenas/elfos_1.png",
    2: PROYECTO / "escenas/elfos_2.png",
    3: PROYECTO / "escenas/elfos_3.png",
}
PROMPT = """Detect every elf character in this picture. For each elf return a JSON object with:
- "box_2d": the bounding box of the elf's head, meaning the face plus the hair but NOT any hat, as [ymin, xmin, ymax, xmax] normalised to 0-1000;
- "upside_down": true if the elf's head is upside down, otherwise false;
- "descripcion": a short English description: hair, glasses, beard, cap or hat, and what the elf is doing.
Return only a JSON list with one object per elf, ordered from left to right."""

cliente = genai.Client(api_key=clave_api(Rutas(PROYECTO)))
resultado = {}
for n, ruta in ESCENAS.items():
    img = imagen.abrir(ruta)
    ancho, alto = img.size
    peq = imagen.reducir(img, 2048)
    for modelo in ("gemini-3.1-pro-preview", "gemini-3.8-flash", "gemini-3.5-flash"):
        try:
            resp = cliente.models.generate_content(
                model=modelo,
                contents=[types.Part.from_bytes(data=imagen.a_bytes(peq, "JPEG", 92), mime_type="image/jpeg"), PROMPT],
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.2),
            )
            print("modelo:", modelo)
            break
        except Exception as e:  # modelo no disponible: probar el siguiente
            print(f"{modelo}: {str(e)[:120]}")
    elfos = json.loads(resp.text)
    u = resp.usage_metadata
    print(f"escena {n}: {len(elfos)} elfos · tokens entrada {u.prompt_token_count}, salida {u.candidates_token_count}, pensamiento {u.thoughts_token_count}")
    for e in elfos:
        ymin, xmin, ymax, xmax = e["box_2d"]
        e["caja"] = [round(xmin / 1000 * ancho), round(ymin / 1000 * alto), round(xmax / 1000 * ancho), round(ymax / 1000 * alto)]
    resultado[n] = {"ruta": str(ruta.relative_to(PROYECTO)), "elfos": elfos}
    vista = img.copy()
    vista.thumbnail((1800, 1800))
    s = vista.width / ancho
    d = ImageDraw.Draw(vista)
    f = ImageFont.load_default(size=30)
    for i, e in enumerate(elfos):
        x0, y0, x1, y1 = (v * s for v in e["caja"])
        d.rectangle((x0, y0, x1, y1), outline=(255, 230, 0), width=3)
        d.text((x0, y0 - 4), str(i), font=f, anchor="ls", fill=(255, 230, 0), stroke_width=4, stroke_fill=(0, 0, 0))
    vista.save(AQUI / f"cabezas_escena_{n}.jpg", quality=88)
    for i, e in enumerate(elfos):
        print(f"  {i:2d} {e['caja']} {'BOCA ABAJO ' if e.get('upside_down') else ''}{e['descripcion']}")
(AQUI / "cabezas.json").write_text(json.dumps(resultado, indent=1, ensure_ascii=False))
