"""Pessebre catalán: figuritas de barro con nuestras caras y el fondo (decorado sin figuras).

  .venv/bin/python herramientas/pessebre.py preparar                                   gratis, para empezar uno nuevo
  .venv/bin/python herramientas/pessebre.py prompts                                    gratis: textos para el chat de Gemini
  .venv/bin/python herramientas/pessebre.py figuritas <n_nb21> <n_pro> [persona ...]   de pago
  .venv/bin/python herramientas/pessebre.py fondo <n_pro>                              de pago
  .venv/bin/python herramientas/pessebre.py elegir_figuritas '<json {persona: n}>'     gratis
  .venv/bin/python herramientas/pessebre.py elegir_fondo <trabajo> <n>                 gratis

El reparto (quién hace cada papel y su descripción) está en trabajo/pessebre/reparto.json.
`preparar` lo copia de ejemplo_pessebre/, con el montaje y el fondo, sin sobrescribir nada.
Lo elegido va a pessebre/ y cada versión a versiones/pessebre/.
"""

import json
import secrets
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal import imagen  # noqa: E402
from postal.ajustes import Rutas, cargar_ajustes, clave_api  # noqa: E402
from postal.motores import MotorGemini, Peticion  # noqa: E402
from postal.proyecto import listar_personas  # noqa: E402
import datos_pessebre  # noqa: E402

NB, PRO = "gemini-nano-banana-2.1", "gemini-3-pro-image"
rutas = Rutas(PROYECTO)
DATOS = datos_pessebre.DATOS
PESSEBRE = PROYECTO / "pessebre"
REPARTO: dict = {}  # {persona: el papel que hace}; se lee de trabajo/pessebre/reparto.json al arrancar

PROMPT_FIGURITA = (
    "Create a photo of one single hand-painted clay figurine for a traditional Catalan nativity scene (pessebre), in the "
    "classic style of the figures sold at the Fira de Santa Llúcia in Barcelona: about 10 cm tall, terracotta with matte "
    "hand-painted colours and visible brush strokes, standing on a small irregular base covered in green moss. "
    "The figurine depicts the person in the reference images as {descripcion}. "
    "Its face must be clearly recognisable as this person: same face shape, eyes, nose, smile, hairstyle and hair colour, "
    "and glasses or beard if they have them.{ficha} "
    "Reference images: {refs}.{nota_avatar} "
    "Product photograph on a seamless pure white background, soft even studio light, sharp focus, the whole figurine "
    "visible with a generous white margin around it and no other objects."
)
NOTA_AVATAR = " Use the cartoon portrait only for likeness, never for the art style."  # solo si la persona tiene avatar
PROMPT_FONDO = (
    "A photograph of a handmade traditional Catalan pessebre (nativity scene) set built on a large table, WITHOUT any human "
    "figurines yet: in the centre a rustic stable made of cork bark with an empty wooden manger full of straw, a clay ox and "
    "a clay mule lying inside; rolling hills covered in green moss, rocks made of cork, winding paths of sawdust coming down "
    "a hill on the left, a river made of crumpled aluminium foil on the right crossed by a small cork bridge, a little well, "
    "a couple of palm trees, tiny clay houses and a small castle on the hills in the background, a painted night-sky "
    "backdrop full of stars with a bright comet star above the stable, and warm fairy lights. Leave clear empty spaces on "
    "the paths, by the river, on the bridge, on the stable roof and in front of the stable, where figurines will be placed "
    "later. Warm cosy light, wide tabletop photo, sharp focus everywhere."
)


def personas() -> dict:
    return {p.id: p for p in listar_personas(rutas)}


def motor() -> MotorGemini:
    return MotorGemini(rutas, cargar_ajustes(rutas), clave_api(rutas))


def nuevo_trabajo(tipo: str) -> tuple[Path, str]:
    tid = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
    carpeta = rutas.trabajo / tipo / tid
    carpeta.mkdir(parents=True)
    return carpeta, tid


def cuadro(img: Image.Image, lado: int) -> Image.Image:
    """La imagen entera dentro de un cuadrado (sin recortar), sobre fondo oscuro."""
    lienzo = Image.new("RGB", (lado, lado), (24, 26, 30))
    copia = ImageOps.contain(img, (lado, lado), Image.LANCZOS)
    lienzo.paste(copia, ((lado - copia.width) // 2, (lado - copia.height) // 2))
    return lienzo


def hojas(filas: list[list[tuple[Image.Image, str]]], nombre: str, lado: int = 260, por_hoja: int = 5) -> list[Path]:
    rutas_hojas = []
    for k in range(0, len(filas), por_hoja):
        trozo = filas[k:k + por_hoja]
        ancho = max(len(f) for f in trozo) * (lado + 8) + 8
        hoja = Image.new("RGB", (ancho, len(trozo) * (lado + 8) + 8), (24, 26, 30))
        d = ImageDraw.Draw(hoja)
        for j, fila in enumerate(trozo):
            for i, (img, texto) in enumerate(fila):
                x, y = 8 + i * (lado + 8), 8 + j * (lado + 8)
                hoja.paste(cuadro(img, lado), (x, y))
                d.text((x + 6, y + 4), texto, font=imagen.fuente(18), fill=(255, 210, 0), stroke_width=3, stroke_fill=(0, 0, 0))
        destino = DATOS / f"{nombre}_{k // por_hoja}.jpg"
        hoja.save(destino, quality=88)
        rutas_hojas.append(destino)
    return rutas_hojas


def comprobar_gente(gente: dict, quienes: list[str]) -> None:
    """Antes de gastar: que cada persona tenga papel, carpeta en personas/ y alguna foto."""
    if not quienes:
        sys.exit("No hay nadie en el reparto: pon el nombre de cada persona en «persona» de su papel, en trabajo/pessebre/reparto.json")
    errores = []
    for pid in quienes:
        if pid not in REPARTO:
            errores.append(f"{pid} no tiene papel en trabajo/pessebre/reparto.json")
        elif pid not in gente:
            errores.append(f"{pid} no tiene carpeta en personas/ (el nombre de la carpeta y el de «persona» deben coincidir)")
        elif not gente[pid].fotos:
            errores.append(f"personas/{pid}/ no tiene fotos")
    if errores:
        sys.exit("\n".join(errores + [f"Carpetas en personas/: {', '.join(gente) or 'ninguna'}"]))


def figuritas(n_nb: int, n_pro: int, solo: list[str]) -> None:
    gente = personas()
    comprobar_gente(gente, solo or list(REPARTO))
    m = motor()
    lote_ruta = DATOS / "figuritas_lote.json"
    lote = json.loads(lote_ruta.read_text()) if lote_ruta.exists() else {}

    def una(pid: str) -> tuple[str, str]:
        p, papel = gente[pid], REPARTO[pid]
        fotos = p.fotos[:2]
        refs = [imagen.reducir(imagen.abrir(f), 1536) for f in fotos]
        texto_refs = (f"image 1 is a real photo of them" if len(fotos) == 1 else f"images 1 to {len(fotos)} are real photos of them")
        nota_avatar = ""
        if p.avatar:  # el avatar del editor ayuda al parecido, pero no hace falta
            refs.append(imagen.abrir(p.avatar))
            texto_refs += f"; image {len(fotos) + 1} is a cartoon portrait of the same person"
            nota_avatar = NOTA_AVATAR
        ficha = f" Notes about this person: {p.ficha}." if p.ficha else ""  # ficha.txt es opcional
        prompt = PROMPT_FIGURITA.format(descripcion=papel["descripcion"], ficha=ficha, refs=texto_refs, nota_avatar=nota_avatar)
        carpeta, tid = nuevo_trabajo("figuritas")
        modelos = [NB] * n_nb + [PRO] * n_pro
        t = time.time()
        resultados = m.generar_varias([
            Peticion(tarea="figurita", prompt=prompt, imagenes=refs, modelo=mod, tamano="2K", aspecto=papel["aspecto"], variante=k)
            for k, mod in enumerate(modelos)
        ])
        candidatos = []
        for k, (mod, r) in enumerate(zip(modelos, resultados)):
            if isinstance(r, Exception):
                candidatos.append({"i": k, "modelo": mod, "error": str(r)[:300]})
                continue
            r.imagen.save(carpeta / f"cand_{k}.png")
            candidatos.append({"i": k, "modelo": mod, "archivo": f"trabajo/figuritas/{tid}/cand_{k}.png", "coste": round(r.coste, 4)})
        meta = {"id": tid, "persona": pid, "papel": papel["papel"], "prompt": prompt, "aspecto": papel["aspecto"],
                "refs": [str(f.relative_to(PROYECTO)) for f in fotos] + ([str(p.avatar.relative_to(PROYECTO))] if p.avatar else []),
                "candidatos": candidatos, "fecha": datetime.now().isoformat(timespec="seconds")}
        (carpeta / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
        ok = sum(1 for c in candidatos if c.get("archivo"))
        errores = [c["error"][:120] for c in candidatos if c.get("error")]
        print(f"{pid:8s} {papel['papel']:20s} {ok}/{len(modelos)} en {time.time() - t:3.0f} s {errores or ''}", flush=True)
        return pid, tid

    with ThreadPoolExecutor(max_workers=4) as ex:
        for pid, tid in ex.map(una, solo or list(REPARTO)):
            lote[pid] = tid
    lote_ruta.write_text(json.dumps(lote, indent=1, ensure_ascii=False))
    print("gasto real acumulado:", m.libro.totales()["real"])
    filas = []
    for pid in solo or list(REPARTO):
        meta = json.loads((rutas.trabajo / "figuritas" / lote[pid] / "meta.json").read_text())
        p = gente[pid]
        fila = [(ImageOps.fit(imagen.abrir(p.fotos[0]), (400, 400), centering=(0.5, 0.3)), f"{pid} · {meta['papel']}")]
        if p.avatar:
            fila.append((imagen.abrir(p.avatar), "avatar"))
        for c in meta["candidatos"]:
            if c.get("archivo"):
                fila.append((imagen.abrir(PROYECTO / c["archivo"]), f"#{c['i'] + 1} {'Pro' if c['modelo'] == PRO else 'NB2.1'}"))
        filas.append(fila)
    for h in hojas(filas, "figuritas_hoja"):
        print("hoja:", h.relative_to(PROYECTO))


def fondo(n_pro: int) -> None:
    m = motor()
    carpeta, tid = nuevo_trabajo("fondos")
    resultados = m.generar_varias([
        Peticion(tarea="fondo", prompt=PROMPT_FONDO, imagenes=[], modelo=PRO, tamano="4K", aspecto="3:2", variante=k)
        for k in range(n_pro)
    ])
    candidatos = []
    for k, r in enumerate(resultados):
        if isinstance(r, Exception):
            print(f"candidato {k + 1}: error {str(r)[:200]}")
            continue
        r.imagen.save(carpeta / f"cand_{k}.png")
        candidatos.append({"i": k, "archivo": f"trabajo/fondos/{tid}/cand_{k}.png", "coste": round(r.coste, 4)})
    (carpeta / "meta.json").write_text(json.dumps({"id": tid, "prompt": PROMPT_FONDO, "modelo": PRO, "candidatos": candidatos}, indent=1, ensure_ascii=False))
    ancho = 900
    imgs = [imagen.abrir(PROYECTO / c["archivo"]) for c in candidatos]
    minis = [i.resize((ancho, int(i.height * ancho / i.width)), Image.LANCZOS) for i in imgs]
    hoja = Image.new("RGB", (len(minis) * (ancho + 10) + 10, minis[0].height + 20), (24, 26, 30))
    for k, mini in enumerate(minis):
        hoja.paste(mini, (10 + k * (ancho + 10), 10))
        ImageDraw.Draw(hoja).text((20 + k * (ancho + 10), 16), f"#{k + 1}", font=imagen.fuente(40), fill=(255, 210, 0), stroke_width=4, stroke_fill=(0, 0, 0))
    hoja.save(DATOS / f"fondos_{tid}.jpg", quality=88)
    print("trabajo:", tid, "· hoja:", (DATOS / f"fondos_{tid}.jpg").relative_to(PROYECTO), "· gasto real acumulado:", m.libro.totales()["real"])


def elegir_figuritas(elegidos: dict) -> None:
    lote = json.loads((DATOS / "figuritas_lote.json").read_text())
    destino = PESSEBRE / "figuritas"
    destino.mkdir(parents=True, exist_ok=True)
    marca = f"{datetime.now():%Y%m%d-%H%M%S}"
    for pid, n in elegidos.items():
        tid = lote[pid]
        origen = rutas.trabajo / "figuritas" / tid / f"cand_{n - 1}.png"
        shutil.copyfile(origen, destino / f"{pid}.png")
        version = rutas.versiones / "pessebre" / "figuritas" / pid
        version.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origen, version / f"{marca}_{tid}_c{n}.png")
    # Hoja con todas las figuritas elegidas
    orden = [p for p in REPARTO if (destino / f"{p}.png").exists()]
    lado, cols = 420, 5
    filas = (len(orden) + cols - 1) // cols
    hoja = Image.new("RGB", (cols * (lado + 12) + 12, filas * (lado + 60) + 12), (250, 248, 244))
    d = ImageDraw.Draw(hoja)
    for k, pid in enumerate(orden):
        x, y = 12 + (k % cols) * (lado + 12), 12 + (k // cols) * (lado + 60)
        fig = ImageOps.contain(imagen.abrir(destino / f"{pid}.png"), (lado, lado), Image.LANCZOS)
        hoja.paste(fig, (x + (lado - fig.width) // 2, y + (lado - fig.height) // 2))
        d.text((x + lado // 2, y + lado + 28), f"{pid} · {REPARTO[pid]['papel']}", font=imagen.fuente(24), anchor="mm", fill=(60, 40, 30))
    hoja.save(PROYECTO / "salida" / "pessebre_figuritas.jpg", quality=90)
    (rutas.versiones / "pessebre" / "hojas").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PROYECTO / "salida" / "pessebre_figuritas.jpg", rutas.versiones / "pessebre" / "hojas" / f"pessebre_figuritas_{marca}.jpg")
    print("figuritas en pessebre/figuritas/ · hoja: salida/pessebre_figuritas.jpg")


def elegir_fondo(tid: str, n: int) -> None:
    origen = rutas.trabajo / "fondos" / tid / f"cand_{n - 1}.png"
    PESSEBRE.mkdir(exist_ok=True)
    shutil.copyfile(origen, PESSEBRE / "fondo.png")
    version = rutas.versiones / "pessebre" / "fondo"
    version.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origen, version / f"{datetime.now():%Y%m%d-%H%M%S}_{tid}_c{n}.png")
    imagen.abrir(origen).save(PROYECTO / "salida" / "pessebre_fondo.jpg", quality=92)
    print("fondo en pessebre/fondo.png · salida/pessebre_fondo.jpg")


def texto_chat(papel: dict, ficha: str = "") -> str:
    """El prompt de la figurita para pegarlo en el chat de Gemini junto a 1 o 2 fotos (sin API de pago)."""
    a, b = (int(v) for v in papel["aspecto"].split(":"))
    forma = "Square" if a == b else ("Horizontal" if a > b else "Vertical")
    texto = PROMPT_FIGURITA.format(descripcion=papel["descripcion"], ficha=f" Notes about this person: {ficha}." if ficha else "",
                                   refs="the photos attached to this message are real photos of this person", nota_avatar="")
    return f"{texto} {forma} image, {papel['aspecto']} aspect ratio."


def prompts() -> None:
    """Sin API de pago: el texto de cada persona para hacer su figurita en el chat de Gemini, arrastrando sus fotos."""
    if not REPARTO:
        sys.exit("No hay nadie en el reparto: pon el nombre de cada persona en «persona» de su papel, en trabajo/pessebre/reparto.json")
    gente = personas()
    (PESSEBRE / "figuritas").mkdir(parents=True, exist_ok=True)
    partes = ["# Figuretes al xat de Gemini", "",  # en catalán, como la guía figuretes_amb_gemini.md
              "Per a cada persona: obre un xat nou a Gemini (gemini.google.com o l'app), arrossega-hi una o dues fotos seves, "
              "enganxa el seu text i envia'l. Si no s'hi assembla, demana'n una altra. Descarrega la que més us agradi i desa-la a "
              "`pessebre/figuritas/` amb el nom que posa al seu apartat (també val .jpg).", ""]
    for pid, papel in REPARTO.items():
        partes += [f"## {pid} · {papel['papel']}", "", f"Desa-la com a `pessebre/figuritas/{pid}.png`", "",
                   "```text", texto_chat(papel, gente[pid].ficha if pid in gente else ""), "```", ""]
    ruta = DATOS / "prompts.md"
    ruta.write_text("\n".join(partes), encoding="utf-8")
    print(f"Fet: {ruta.relative_to(PROYECTO)} ({len(REPARTO)} {'persona' if len(REPARTO) == 1 else 'persones'})")


def preparar() -> None:
    """Para un pessebre nuevo: el reparto, el montaje y el fondo de ejemplo. Nunca sobrescribe nada."""
    rutas.crear()
    DATOS.mkdir(parents=True, exist_ok=True)
    PESSEBRE.mkdir(exist_ok=True)
    # Los mensajes de preparar van en catalán, como el README: es lo primero que ve quien empieza
    for nombre in ("reparto.json", "montaje.json"):
        destino = DATOS / nombre
        if destino.exists():
            print("ja hi era, no es toca:", destino.relative_to(PROYECTO))
        else:
            shutil.copyfile(datos_pessebre.EJEMPLO / nombre, destino)
            print("copiat:", destino.relative_to(PROYECTO))
    if (PESSEBRE / "fondo.png").exists():
        print("ja hi era, no es toca: pessebre/fondo.png")
    else:
        imagen.abrir(datos_pessebre.EJEMPLO / "fondo.jpg").save(PESSEBRE / "fondo.png")
        print("copiat: pessebre/fondo.png")
    print("Ara, a trabajo/pessebre/reparto.json, posa el nom de cada persona a «persona» del paper que fa.\n"
          "Les figuretes: de franc al xat de Gemini (figuretes_amb_gemini.md) o amb l'API de pagament (README).")


if __name__ == "__main__":
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if orden in ("figuritas", "elegir_figuritas", "prompts"):
        REPARTO.update(datos_pessebre.reparto())
    if orden == "preparar":
        preparar()
    elif orden == "prompts":
        prompts()
    elif orden == "figuritas":
        figuritas(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:])
    elif orden == "fondo":
        fondo(int(sys.argv[2]))
    elif orden == "elegir_figuritas":
        elegir_figuritas(json.loads(sys.argv[2]))
    elif orden == "elegir_fondo":
        elegir_fondo(sys.argv[2], int(sys.argv[3]))
    else:
        sys.exit(__doc__)
