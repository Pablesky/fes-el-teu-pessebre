"""Quién hace cada papel del pessebre, dónde va cada figura y los textos de los recortables.

Todo está en trabajo/pessebre/ y va por papeles, no por personas:
  reparto.json   "papeles": cada papel con la persona que lo hace (el nombre de su carpeta en personas/),
                 la descripción para el prompt y el alto de la figura; "textos": los de los recortables
  montaje.json   "figuras": dónde va cada papel en la postal; "hojas": cómo se reparten en los recortables

Para hacer el pessebre con otras caras basta con cambiar "persona" en reparto.json.
Los de ejemplo están en ejemplo_pessebre/ y `pessebre.py preparar` los copia.
"""

import json
import sys
import unicodedata
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
DATOS = PROYECTO / "trabajo" / "pessebre"
EJEMPLO = PROYECTO / "ejemplo_pessebre"

TEXTOS = {
    "titulo_recortables": "Pessebre retallable · Nadal 2026",
    "instrucciones": ["Imprimeix a mida real (100 %, sense ajustar a la pàgina), millor en cartolina.",
                      "Retalla per la línia contínua i doblega cap enrere per la línia de punts perquè la figura s'aguanti dreta."],
    "pie_fondo": "Fons del pessebre · Nadal 2026 · retalla per la vora de la foto",
}


def leer(nombre: str) -> dict:
    ruta = DATOS / nombre
    if not ruta.exists():
        sys.exit(f"Falta {ruta.relative_to(PROYECTO)}. Para empezar con el de ejemplo: .venv/bin/python herramientas/pessebre.py preparar")
    return json.loads(ruta.read_text(encoding="utf-8"))


def reparto() -> dict[str, dict]:
    """{persona: el papel que hace}, en el orden de reparto.json. Los papeles sin persona no salen."""
    gente: dict[str, dict] = {}
    for rol, papel in leer("reparto.json")["papeles"].items():
        persona = unicodedata.normalize("NFC", (papel.get("persona") or "").strip())
        if not persona:
            continue
        if persona in gente:
            sys.exit(f"{persona} hace dos papeles en reparto.json ({gente[persona]['rol']} y {rol}): cada persona solo puede hacer uno")
        gente[persona] = papel | {"persona": persona, "rol": rol, "alto_postal_mm": papel.get("alto_postal_mm", papel["alto_mm"])}
    return gente


def textos() -> dict:
    return TEXTOS | leer("reparto.json").get("textos", {})


def _persona(gente: dict):
    """montaje.json va por papeles; los montajes guardados antes de este cambio iban por personas."""
    de_papel = {d["rol"]: p for p, d in gente.items()}
    return lambda clave: de_papel.get(clave) or (clave if clave in gente else None)


def figuras(gente: dict) -> dict[str, dict]:
    """{persona: su sitio en la postal}, según montaje.json."""
    persona = _persona(gente)
    sitios = {persona(c): sitio for c, sitio in leer("montaje.json")["figuras"].items() if persona(c)}
    for p, d in gente.items():
        if p not in sitios:
            print(f"aviso: el papel {d['rol']} ({p}) no tiene sitio en montaje.json y no sale en la postal")
    return sitios


def hojas(gente: dict) -> list[list[list[str]]]:
    """Las hojas de recortables, cada una con sus filas de personas, según montaje.json."""
    persona = _persona(gente)
    paginas = []
    for hoja in leer("montaje.json").get("hojas", []):
        filas = [[persona(c) for c in fila if persona(c)] for fila in hoja]
        if any(filas):
            paginas.append([f for f in filas if f])
    puestas = {p for hoja in paginas for fila in hoja for p in fila}
    for p, d in gente.items():
        if p not in puestas:
            print(f"aviso: el papel {d['rol']} ({p}) no está en las hojas de montaje.json y no sale en los recortables")
    return paginas
