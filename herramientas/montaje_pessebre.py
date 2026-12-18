"""Recortables y postal del pessebre, a partir de las figuritas elegidas (pessebre/figuritas/).

  .venv/bin/python herramientas/montaje_pessebre.py recortar [persona ...]   figuritas sin fondo → pessebre/recortes/
  .venv/bin/python herramientas/montaje_pessebre.py hojas                      recortables A4 y fondo A4/A3 → salida/*.pdf
  .venv/bin/python herramientas/montaje_pessebre.py componer                   la postal según trabajo/pessebre/montaje.json

Quién hace cada papel, el alto de cada figura y los textos de los recortables están en trabajo/pessebre/reparto.json;
dónde va cada papel en la postal y en las hojas, en montaje.json (ver datos_pessebre.py).
Nada de esto llama a la API de Gemini. El recorte usa el modelo BiRefNet de rembg (local) si está instalado.
"""

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

PROYECTO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROYECTO))
from postal import imagen  # noqa: E402
import datos_pessebre  # noqa: E402

PESSEBRE = PROYECTO / "pessebre"
DATOS = datos_pessebre.DATOS
VERSIONES = PROYECTO / "versiones" / "pessebre"
REPARTO: dict = {}  # {persona: el papel que hace, con su alto en mm}; se lee de reparto.json al arrancar
TEXTOS: dict = {}   # los textos de los recortables, también de reparto.json


def marca() -> str:
    return f"{datetime.now():%Y%m%d-%H%M%S}"


# ---------------------------------------------------------------- recortar


def plano_fondo(img: np.ndarray, muestras: np.ndarray, grado: int = 3, paso: int = 8) -> np.ndarray:
    """El fondo de estudio es un degradado suave: se ajusta un polinomio por canal, descartando lo que no encaja."""
    h, w = muestras.shape
    ys, xs = np.nonzero(muestras[::paso, ::paso])
    ys, xs = ys * paso, xs * paso

    def terminos(x, y):
        u, v = x / w * 2 - 1, y / h * 2 - 1
        return np.stack([u ** i * v ** j for i in range(grado + 1) for j in range(grado + 1 - i)], -1)

    A, valores = terminos(xs.astype(float), ys.astype(float)), img[ys, xs].astype(float)
    dentro = np.ones(len(ys), bool)
    for _ in range(3):
        coef, *_ = np.linalg.lstsq(A[dentro], valores[dentro], rcond=None)
        resto = np.abs(A @ coef - valores).max(1)
        dentro = resto < max(4.0, np.percentile(resto[dentro], 90))
    gy, gx = np.mgrid[0:h:paso, 0:w:paso]
    pequeno = (terminos(gx.astype(float), gy.astype(float)) @ coef).astype(np.float32)
    return cv2.resize(pequeno, (w, h), interpolation=cv2.INTER_LINEAR)


def recortar_figurita(ruta: Path) -> tuple[Image.Image, dict]:
    rgb = np.asarray(Image.open(ruta).convert("RGB"))
    img = rgb.astype(np.float32)
    h, w = img.shape[:2]
    lum, croma = img.mean(2), img.max(2) - img.min(2)

    # 1. Fondo de estudio: claro, sin color y unido al borde → se ajusta el degradado
    borde = np.concatenate([img[:12].reshape(-1, 3), img[-12:].reshape(-1, 3), img[:, :12].reshape(-1, 3), img[:, -12:].reshape(-1, 3)])
    claro = ((lum > np.median(borde) - 35) & (croma < 16)).astype(np.uint8)
    _, etiquetas = cv2.connectedComponents(claro, connectivity=4)
    ids = np.unique(np.concatenate([etiquetas[0], etiquetas[-1], etiquetas[:, 0], etiquetas[:, -1]]))
    semilla = np.isin(etiquetas, ids[ids > 0])
    semilla = cv2.erode(semilla.astype(np.uint8), np.ones((21, 21), np.uint8)) > 0
    B = plano_fondo(img, semilla)
    dist = np.sqrt(((img - B) ** 2).sum(2))
    razon = lum / np.maximum(B.mean(2), 1)

    # 2. Sombra en el suelo del estudio: gris, algo más oscura que el fondo, por debajo de la peana
    filas_color = np.nonzero((croma > 30).sum(1) > 3)[0]
    y_color0, y_color1 = (filas_color[0], filas_color[-1]) if len(filas_color) else (0, h)
    alto_fig = y_color1 - y_color0
    zona_suelo = np.zeros((h, w), bool)
    zona_suelo[int(y_color1 - 0.18 * alto_fig):] = True
    sombra = zona_suelo & (croma < 14) & (razon > 0.45) & (razon < 0.985)
    # el suelo claro fuera de la peana es fondo seguro (sin tocar lo pintado dentro, como la espuma del agua)
    cerrado = cv2.morphologyEx((croma > 30).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8)) > 0
    suelo_claro = zona_suelo & (croma < 14) & (razon > 0.80) & ~cerrado

    # 3. Segmentación: el modelo BiRefNet (rembg) si está instalado; si no, GrabCut con pistas.
    #    GrabCut no distingue bien el blanco de una camisa del blanco del estudio (la espalda de Pablo).
    modelo = mascara_modelo(rgb)
    if modelo is not None:
        fig, metodo = (modelo > 0.5) & ~suelo_claro, MODELO_RECORTE
    else:
        fig, metodo = segmentar_grabcut(rgb, dist, croma, sombra, suelo_claro), "grabcut"

    # 4. Limpieza: fuera manchas sueltas (pero no la aureola) y se tapan agujeros pequeños
    n, comp, stats, _ = cv2.connectedComponentsWithStats(fig.astype(np.uint8), connectivity=8)
    fig = np.isin(comp, [k for k in range(1, n) if stats[k, cv2.CC_STAT_AREA] > 1500])
    n, comp, stats, _ = cv2.connectedComponentsWithStats((~fig).astype(np.uint8), connectivity=4)
    ids_borde = set(np.unique(np.concatenate([comp[0], comp[-1], comp[:, 0], comp[:, -1]])))
    agujeros_reales = []
    for k in range(1, n):
        if k in ids_borde:
            continue
        zona = comp == k
        # un hueco de fondo de verdad (entre el bastón y el cuerpo) es grande y casi igual al degradado;
        # el modelo ya los distingue bien, así que con él solo se tapan motas
        grande = stats[k, cv2.CC_STAT_AREA] > (1500 if modelo is not None else 2500)
        if grande and (modelo is not None or np.median(dist[zona]) < 7):
            agujeros_reales.append(k)
        else:
            fig |= zona

    # 5. Borde suave: en una franja de 3 px se calcula la transparencia contra el fondo conocido
    fig_u8 = fig.astype(np.uint8)
    nucleo = cv2.erode(fig_u8, np.ones((7, 7), np.uint8))
    fuera = cv2.dilate(fig_u8, np.ones((7, 7), np.uint8)) == 0
    franja = (nucleo == 0) & ~fuera
    _, lab = cv2.distanceTransformWithLabels((1 - nucleo).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    zy, zx = np.nonzero(nucleo)
    lut_y, lut_x = np.zeros(lab.max() + 1, np.int32), np.zeros(lab.max() + 1, np.int32)
    lut_y[lab[zy, zx]], lut_x[lab[zy, zx]] = zy, zx
    fy, fx = np.nonzero(franja)
    ny, nx = lut_y[lab[fy, fx]], lut_x[lab[fy, fx]]
    F_in, I, Bf = img[ny, nx], img[fy, fx], B[fy, fx]
    contraste = np.sqrt(((F_in - Bf) ** 2).sum(1))
    alfa_proy = np.clip(((I - Bf) * (F_in - Bf)).sum(1) / np.maximum(contraste ** 2, 1), 0, 1)
    suave = modelo[fy, fx] if modelo is not None else cv2.GaussianBlur(fig.astype(np.float32), (0, 0), 1.2)[fy, fx]
    alfa = nucleo.astype(np.float32)
    # solo vale la mezcla si el píxel está de verdad entre el fondo y la figura (una sombra gris no lo está)
    resto = np.sqrt((((I - Bf) - alfa_proy[:, None] * (F_in - Bf)) ** 2).sum(1))
    alfa[fy, fx] = np.where((contraste > 30) & (resto < 18), alfa_proy, suave)
    alfa = np.where(franja, cv2.GaussianBlur(alfa, (0, 0), 0.7), alfa)
    color = img.copy()
    color[fy, fx] = F_in  # sin el blanco del estudio colándose en el borde

    # 6. Recorte ajustado con un margen
    ys, xs = np.nonzero(alfa > 0.02)
    x0, y0, x1, y1 = max(xs.min() - 8, 0), max(ys.min() - 8, 0), min(xs.max() + 9, w), min(ys.max() + 9, h)
    rgba = np.dstack([np.clip(color, 0, 255), alfa * 255]).astype(np.uint8)[y0:y1, x0:x1]
    info = {"origen": str(ruta.relative_to(PROYECTO)), "caja": [int(x0), int(y0), int(x1), int(y1)],
            "agujeros_de_fondo": len(agujeros_reales), "metodo": metodo}
    return Image.fromarray(rgba, "RGBA"), info


MODELO_RECORTE = "birefnet-general"  # rembg lo descarga la primera vez en ~/.rembg/models (unos 970 MB)
_sesion = None


def mascara_modelo(rgb: np.ndarray) -> np.ndarray | None:
    """Máscara suave (0-1) del modelo de recorte; None si rembg no está instalado."""
    global _sesion
    try:
        from rembg import new_session, remove
    except ImportError:
        return None
    if _sesion is None:
        _sesion = new_session(MODELO_RECORTE)
    return np.asarray(remove(Image.fromarray(rgb), session=_sesion, only_mask=True), dtype=np.float32) / 255


def segmentar_grabcut(rgb, dist, croma, sombra, suelo_claro) -> np.ndarray:
    """GrabCut a media resolución con pistas: seguro figura / probable / seguro fondo."""
    h, w = dist.shape
    s = 0.5
    peq = lambda a, interp=cv2.INTER_AREA: cv2.resize(a, None, fx=s, fy=s, interpolation=interp)  # noqa: E731
    dist_s, croma_s = peq(dist), peq(croma)
    sombra_s = peq(sombra.astype(np.uint8), cv2.INTER_NEAREST) > 0
    m = np.full(dist_s.shape, cv2.GC_PR_BGD, np.uint8)
    probable = ((dist_s > 14) | (croma_s > 14)) & ~sombra_s
    m[probable] = cv2.GC_PR_FGD
    seguro = (((dist_s > 50) & ~sombra_s) | (croma_s > 28)).astype(np.uint8)
    m[cv2.erode(seguro, np.ones((3, 3), np.uint8)) > 0] = cv2.GC_FGD
    lejos = cv2.dilate(probable.astype(np.uint8), np.ones((31, 31), np.uint8)) == 0
    m[lejos] = cv2.GC_BGD
    m[peq(suelo_claro.astype(np.uint8), cv2.INTER_NEAREST) > 0] = cv2.GC_BGD
    bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(peq(rgb), m, None, bgd, fgd, 4, cv2.GC_INIT_WITH_MASK)
    fig_s = ((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)).astype(np.float32)
    return cv2.resize(fig_s, (w, h), interpolation=cv2.INTER_LINEAR) > 0.5


def ruta_figurita(pid: str) -> Path | None:
    """pessebre/figuritas/<persona>.png, o .jpg/.jpeg/.webp si se descargó del chat de Gemini."""
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        if (ruta := PESSEBRE / "figuritas" / f"{pid}{ext}").exists():
            return ruta
    return None


def recortar(solo: list[str]) -> None:
    destino = PESSEBRE / "recortes"
    destino.mkdir(parents=True, exist_ok=True)
    m = marca()
    infos = json.loads((destino / "recortes.json").read_text()) if (destino / "recortes.json").exists() else {}
    for pid in solo or list(REPARTO):
        ruta = ruta_figurita(pid)
        if ruta is None:
            print(f"aviso: falta la figurita de {pid} (pessebre/figuritas/{pid}.png o .jpg); no se recorta", flush=True)
            continue
        recorte, info = recortar_figurita(ruta)
        recorte.save(destino / f"{pid}.png")
        version = VERSIONES / "recortes" / pid
        version.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(destino / f"{pid}.png", version / f"{m}.png")
        infos[pid] = info | {"tamano": list(recorte.size)}
        print(f"{pid:8s} {recorte.size} {info['metodo']} · huecos de fondo: {info['agujeros_de_fondo']}", flush=True)
    (destino / "recortes.json").write_text(json.dumps(infos, indent=1, ensure_ascii=False))
    hoja_control([p for p in REPARTO if (destino / f"{p}.png").exists()])


def hoja_control(gente: list[str]) -> None:
    """Cada recorte sobre un fondo oscuro y sobre uno de color, para ver halos y trozos perdidos."""
    lado, filas = 300, []
    for pid in gente:
        rec = Image.open(PESSEBRE / "recortes" / f"{pid}.png")
        fila = []
        for color in [(52, 62, 44), (200, 40, 140)]:
            lienzo = Image.new("RGBA", (lado, lado), color + (255,))
            mini = ImageOps.contain(rec, (lado - 10, lado - 10), Image.LANCZOS)
            lienzo.alpha_composite(mini, ((lado - mini.width) // 2, (lado - mini.height) // 2))
            fila.append(lienzo.convert("RGB"))
        filas.append((pid, fila))
    cols = 4  # dos personas por fila (oscuro + color cada una)
    por_fila = cols // 2
    alto = (len(filas) + por_fila - 1) // por_fila
    hoja = Image.new("RGB", (cols * (lado + 6) + 6, alto * (lado + 6) + 6), (20, 20, 20))
    d = ImageDraw.Draw(hoja)
    for k, (pid, fila) in enumerate(filas):
        for j, img in enumerate(fila):
            x, y = 6 + ((k % por_fila) * 2 + j) * (lado + 6), 6 + (k // por_fila) * (lado + 6)
            hoja.paste(img, (x, y))
        d.text((12 + (k % por_fila) * 2 * (lado + 6), 10 + (k // por_fila) * (lado + 6)), pid, font=imagen.fuente(20),
               fill=(255, 210, 0), stroke_width=3, stroke_fill=(0, 0, 0))
    hoja.save(DATOS / "recortes_control.jpg", quality=88)
    print("control:", (DATOS / "recortes_control.jpg").relative_to(PROYECTO))


# ---------------------------------------------------------------- recortables para imprimir

MM = 300 / 25.4  # píxeles por milímetro a 300 ppp
A4 = (round(210 * MM), round(297 * MM))
A4_APAISADO, A3_APAISADO = (A4[1], A4[0]), (round(420 * MM), round(297 * MM))
# El alto de cada figura en mm (de la corona o la aureola a la peana, según la postura) es "alto_mm" de su papel en
# reparto.json, y el reparto en hojas y filas, "hojas" de montaje.json
LINEA = (70, 70, 70)


def fuente_ttc(ruta: str, tam: int, estilo: str):
    from PIL import ImageFont
    for i in range(16):
        try:
            f = ImageFont.truetype(ruta, tam, index=i)
        except OSError:
            break
        if f.getname()[1] == estilo:
            return f
    return imagen.fuente(tam)


def letra_titulo(tam: int):
    return fuente_ttc("/System/Library/Fonts/Supplemental/SnellRoundhand.ttc", tam, "Bold")


def letra(tam: int, estilo: str = "Regular"):
    return fuente_ttc("/System/Library/Fonts/Avenir Next.ttc", tam, estilo)


def elipse(mm: float) -> np.ndarray:
    lado = round(mm * MM) | 1
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (lado, lado))


def pieza(pid: str, escala: float) -> Image.Image:
    """La figura con su línea de corte a 2,5 mm y una pestaña abajo para doblar hacia atrás."""
    rec = Image.open(PESSEBRE / "recortes" / f"{pid}.png")
    ys, xs = np.nonzero(np.asarray(rec)[:, :, 3] > 128)
    rec = rec.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    alto = round(REPARTO[pid]["alto_mm"] * escala * MM)
    fig = rec.resize((round(rec.width * alto / rec.height), alto), Image.LANCZOS)
    margen, pestana, solape, r = round(2.5 * MM), round(15 * MM), round(6 * MM), round(3 * MM)
    # holgura de sobra: si la forma toca el borde del lienzo, el cierre morfológico rellena hasta el borde
    holgura = 120
    W, H = fig.width + 2 * (margen + holgura), fig.height + margen + pestana + 2 * holgura
    ox, oy = margen + holgura, margen + holgura
    S = np.zeros((H, W), np.uint8)
    S[oy:oy + fig.height, ox:ox + fig.width] = np.asarray(fig)[:, :, 3] > 128
    P = cv2.dilate(S, elipse(5.0))                          # 2,5 mm alrededor de la figura
    P = cv2.morphologyEx(P, cv2.MORPH_CLOSE, elipse(8.0))   # sin entrantes estrechos imposibles de cortar
    y_f = int(np.nonzero(S.any(1))[0].max())               # la línea de doblez, al pie de la peana
    cols = np.nonzero(S[y_f - round(0.08 * fig.height):y_f + 1].any(0))[0]
    xc = (cols.min() + cols.max()) / 2
    ancho_p = max(cols.max() - cols.min(), round(28 * MM))
    xi, xd = int(xc - ancho_p / 2), int(xc + ancho_p / 2)
    P[y_f + 1:] = 0
    T = np.zeros_like(P)
    cv2.rectangle(T, (xi, y_f - solape), (xd, y_f + pestana - r), 1, -1)
    cv2.rectangle(T, (xi + r, y_f + pestana - r), (xd - r, y_f + pestana), 1, -1)
    for x in (xi + r, xd - r):
        cv2.circle(T, (x, y_f + pestana - r), r, 1, -1)
    P = cv2.morphologyEx(np.maximum(P, T), cv2.MORPH_CLOSE, elipse(4.0))

    lienzo = Image.new("RGB", (W, H), "white")
    lienzo.paste(fig, (ox, oy), fig)
    arr = np.asarray(lienzo).copy()
    contornos, _ = cv2.findContours(P, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.polylines(arr, contornos, True, LINEA, 4, cv2.LINE_AA)
    lienzo = Image.fromarray(arr)
    d = ImageDraw.Draw(lienzo)
    x, raya, paso = xi + round(1.5 * MM), round(2.5 * MM), round(4.5 * MM)
    while x < xd - round(1.5 * MM):
        d.line((x, y_f, min(x + raya, xd - round(1.5 * MM)), y_f), fill=LINEA, width=4)
        x += paso
    cx, cy = (xi + xd) / 2, y_f + pestana / 2
    d.text((cx, cy - round(2.2 * MM)), pid, font=letra(round(3.4 * MM), "Demi Bold"), anchor="mm", fill=(95, 95, 95))
    d.text((cx, cy + round(2.6 * MM)), REPARTO[pid]["papel"], font=letra(round(2.8 * MM)), anchor="mm", fill=(120, 120, 120))
    ys, xs = np.nonzero(P)
    return lienzo.crop((xs.min() - 4, ys.min() - 4, xs.max() + 5, ys.max() + 5))


def paginas_recortables() -> tuple[list[Image.Image], float]:
    margen, cabecera, pie, hueco = round(8 * MM), round(15 * MM), round(13 * MM), round(4 * MM)
    ancho, alto = A4[0] - 2 * margen, A4[1] - 2 * margen - cabecera - pie
    por_hojas = datos_pessebre.hojas(REPARTO)
    # la escala más grande (hasta 1) con la que cada fila cabe a lo ancho y cada hoja a lo alto
    gente = [pid for hoja in por_hojas for fila in hoja for pid in fila]
    for escala in np.arange(1.0, 0.7, -0.01):
        piezas = {pid: pieza(pid, escala) for pid in gente}
        ancho_ok = all(sum(piezas[p].width for p in fila) + hueco * (len(fila) - 1) <= ancho for hoja in por_hojas for fila in hoja)
        alto_ok = all(sum(max(piezas[p].height for p in fila) for fila in hoja) + hueco * (len(hoja) - 1) <= alto for hoja in por_hojas)
        if ancho_ok and alto_ok:
            break
    paginas = []
    for n, filas in enumerate(por_hojas, 1):
        pagina = Image.new("RGB", A4, "white")
        d = ImageDraw.Draw(pagina)
        d.text((A4[0] / 2, margen + cabecera / 2), TEXTOS["titulo_recortables"], font=letra_titulo(round(9 * MM)), anchor="mm", fill=(120, 30, 30))
        altos = [max(piezas[i].height for i in fila) for fila in filas]
        libre = (alto - sum(altos)) / (len(filas) + 1)
        y = margen + cabecera + libre
        for fila, h_fila in zip(filas, altos):
            w_fila = sum(piezas[i].width for i in fila) + hueco * (len(fila) - 1)
            x = margen + (ancho - w_fila) / 2
            for i in fila:
                p = piezas[i]
                pagina.paste(p, (round(x), round(y + h_fila - p.height)))
                x += p.width + hueco
            y += h_fila + libre
        for k, linea in enumerate(TEXTOS["instrucciones"]):
            d.text((A4[0] / 2, A4[1] - margen - pie + round((3.5 + 4.6 * k) * MM)), linea, font=letra(round(2.9 * MM)), anchor="mm", fill=(90, 90, 90))
        d.text((A4[0] - margen, A4[1] - margen), f"{n}/{len(por_hojas)}", font=letra(round(2.6 * MM)), anchor="rd", fill=(150, 150, 150))
        paginas.append(pagina)
    return paginas, float(escala)


def pagina_fons(tamano: tuple[int, int]) -> Image.Image:
    W, H = tamano
    margen, pie = round(8 * MM), round(7 * MM)
    foto = ImageOps.contain(Image.open(PESSEBRE / "fondo.png").convert("RGB"), (W - 2 * margen, H - 2 * margen - pie), Image.LANCZOS)
    pagina = Image.new("RGB", tamano, "white")
    x, y = (W - foto.width) // 2, margen + (H - 2 * margen - pie - foto.height) // 2
    pagina.paste(foto, (x, y))
    ImageDraw.Draw(pagina).text((W / 2, y + foto.height + pie / 2 + round(1 * MM)), TEXTOS["pie_fondo"],
                                font=letra(round(2.9 * MM)), anchor="mm", fill=(110, 110, 110))
    return pagina


def guardar_pdf(paginas: list[Image.Image], nombre: str, m: str) -> Path:
    version = VERSIONES / "retallable" / m
    version.mkdir(parents=True, exist_ok=True)
    for k, p in enumerate(paginas, 1):
        p.save(version / f"{Path(nombre).stem}_p{k}.png")
    pdf = version / nombre
    paginas[0].save(pdf, "PDF", resolution=300, save_all=True, append_images=paginas[1:])
    shutil.copyfile(pdf, PROYECTO / "salida" / nombre)
    return PROYECTO / "salida" / nombre


def hojas() -> None:
    m = marca()
    paginas, escala = paginas_recortables()
    fons_a4 = pagina_fons(A4_APAISADO)
    pdf = guardar_pdf(paginas + [fons_a4], "pessebre_retallable.pdf", m)
    pdf_a3 = guardar_pdf([pagina_fons(A3_APAISADO)], "pessebre_fons_A3.pdf", m)
    for k, p in enumerate(paginas + [fons_a4], 1):
        vista = p.copy()
        vista.thumbnail((1400, 1400), Image.LANCZOS)
        vista.save(DATOS / f"retallable_p{k}.jpg", quality=88)
    print(f"escala {escala:.2f} (figura de pie ≈ {100 * escala:.0f} mm) · {len(paginas)} hojas de figuras + fondo A4")
    print(pdf.relative_to(PROYECTO), "·", pdf_a3.relative_to(PROYECTO), "· versión en", (VERSIONES / "retallable" / m).relative_to(PROYECTO))


# ---------------------------------------------------------------- postal

# En la postal cada figura mide "alto_postal_mm" de su papel si lo tiene (el Nen Jesús va algo más grande que en
# papel, para que se le vea la cara); si no, "alto_mm".
# La perspectiva (alto_de_pie) y las zonas de barro (TERRACOTA_ESCENA) están medidas en el fondo de ejemplo:
# con otro fondo habría que medirlas de nuevo.
ESCALA_FONDO = 5056 / 1800  # las medidas de perspectiva se tomaron en una vista de 1800 px de ancho
# Partes de barro de la escena (pozo y casitas de delante), para igualar la luz con las peanas
TERRACOTA_ESCENA = [(1250, 1798, 1573, 2163), (4817, 2079, 5056, 2388), (0, 2331, 169, 2697)]


def alto_de_pie(y: float) -> float:
    """Alto en píxeles de una figura de pie con el pie en y: crece hacia delante como las casitas del fondo."""
    y_vista = y / ESCALA_FONDO
    return ESCALA_FONDO * 260 * (50 + 0.127 * (y_vista - 330)) / (50 + 0.127 * 470)


def a_lineal(x: np.ndarray) -> np.ndarray:
    x = np.clip(x / 255, 0, 1)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def a_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return 255 * np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)


def pixeles_terracota(rgb_u8: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2HSV)
    return (hsv[..., 0] >= 4) & (hsv[..., 0] <= 18) & (hsv[..., 1] >= 70) & (hsv[..., 1] <= 210) & (hsv[..., 2] >= 80) & (hsv[..., 2] <= 245)


def ganancia_luz(fondo_u8: np.ndarray, gente: list[str]) -> np.ndarray:
    """Cuánto hay que multiplicar cada canal (en luz lineal) para que el barro de las figuras se vea como el de la escena."""
    escena = np.concatenate([fondo_u8[y0:y1, x0:x1][pixeles_terracota(fondo_u8[y0:y1, x0:x1])] for x0, y0, x1, y1 in TERRACOTA_ESCENA])
    figuras = []
    for pid in gente:
        rec = np.asarray(Image.open(PESSEBRE / "recortes" / f"{pid}.png"))
        base = rec[int(rec.shape[0] * 0.88):]
        sel = pixeles_terracota(np.ascontiguousarray(base[..., :3])) & (base[..., 3] > 230)
        figuras.append(base[..., :3][sel])
    figuras = np.concatenate(figuras)
    return np.median(a_lineal(escena.astype(np.float32)), 0) / np.median(a_lineal(figuras.astype(np.float32)), 0)


def componer() -> None:
    fondo_u8 = np.asarray(Image.open(PESSEBRE / "fondo.png").convert("RGB"))
    H, W = fondo_u8.shape[:2]
    figuras = datos_pessebre.figuras(REPARTO)
    for pid in [p for p in figuras if not (PESSEBRE / "recortes" / f"{p}.png").exists()]:
        print(f"aviso: {pid} todavía no tiene recorte (montaje_pessebre.py recortar) y no sale en la postal")
        del figuras[pid]
    if not figuras:
        sys.exit("No hay ninguna figura que poner en la postal")
    ganancia = ganancia_luz(fondo_u8, list(figuras))
    print("ganancia de luz (R, G, B):", np.round(ganancia, 3))
    lienzo = fondo_u8.astype(np.float32)
    colocadas = {}
    for pid, c in sorted(figuras.items(), key=lambda kv: kv[1]["y"]):  # de atrás hacia delante
        rec = Image.open(PESSEBRE / "recortes" / f"{pid}.png")
        ys, xs = np.nonzero(np.asarray(rec)[:, :, 3] > 128)
        rec = rec.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
        alto = round(REPARTO[pid]["alto_postal_mm"] / 100 * alto_de_pie(c.get("y_escala", c["y"])) * c.get("escala", 1.0))
        fig = rec.resize((round(rec.width * alto / rec.height), alto), Image.LANCZOS)
        if c.get("espejo"):
            fig = ImageOps.mirror(fig)
        f = np.asarray(fig).astype(np.float32)
        a = f[..., 3:] / 255
        cols = np.nonzero((a[int(alto * 0.92):, :, 0] > 0.5).any(0))[0]
        ancho_base = cols.max() - cols.min()
        x0 = round(c["x"] - (cols.min() + cols.max()) / 2)
        y0 = round(c["y"] - alto)
        # sombra de contacto bajo la peana
        sombra = np.zeros((H, W), np.float32)
        cv2.ellipse(sombra, (round(c["x"]), round(c["y"] - 0.03 * ancho_base)), (round(0.6 * ancho_base), round(0.11 * ancho_base)), 0, 0, 360, 1.0, -1)
        sombra = cv2.GaussianBlur(sombra, (0, 0), 0.07 * ancho_base)
        lienzo *= (1 - 0.5 * sombra)[..., None]
        # luz de la escena: el color de la figura en luz lineal, por la ganancia
        color = a_srgb(a_lineal(f[..., :3]) * ganancia * c.get("luz", 1.0))
        # pegar (recortando lo que se salga del fondo)
        fx0, fy0 = max(0, -x0), max(0, -y0)
        fx1, fy1 = min(fig.width, W - x0), min(fig.height, H - y0)
        zona = lienzo[y0 + fy0:y0 + fy1, x0 + fx0:x0 + fx1]
        aa = a[fy0:fy1, fx0:fx1]
        zona[:] = zona * (1 - aa) + color[fy0:fy1, fx0:fx1] * aa
        colocadas[pid] = {"caja": [x0, y0, x0 + fig.width, y0 + fig.height], "alto": alto}
    postal = Image.fromarray(np.clip(lienzo, 0, 255).astype(np.uint8))
    destino = DATOS / "postal_montaje.png"
    postal.save(destino)
    (DATOS / "postal_montaje.json").write_text(json.dumps(colocadas, indent=1, ensure_ascii=False))
    vista = postal.copy()
    vista.thumbnail((1800, 1800), Image.LANCZOS)
    vista.save(DATOS / "postal_montaje_vista.jpg", quality=90)
    # Cada versión con su montaje, y la última en salida/postal_pessebre.png (de ahí la lee felicitacion.py)
    m = marca()
    version = PROYECTO / "versiones" / "postales" / "pessebre"
    version.mkdir(parents=True, exist_ok=True)
    postal.save(version / f"postal_pessebre_{m}.png")
    postal.save(version / f"postal_pessebre_{m}.jpg", quality=93)
    shutil.copyfile(DATOS / "montaje.json", version / f"postal_pessebre_{m}_montaje.json")
    shutil.copyfile(DATOS / "reparto.json", version / f"postal_pessebre_{m}_reparto.json")
    shutil.copyfile(version / f"postal_pessebre_{m}.png", PROYECTO / "salida" / "postal_pessebre.png")
    shutil.copyfile(version / f"postal_pessebre_{m}.jpg", PROYECTO / "salida" / "postal_pessebre.jpg")
    print("salida/postal_pessebre.png", postal.size, "· versión:", (version / f"postal_pessebre_{m}.png").relative_to(PROYECTO))


if __name__ == "__main__":
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if orden in ("recortar", "hojas", "componer"):
        REPARTO.update(datos_pessebre.reparto())
        TEXTOS.update(datos_pessebre.textos())
    if orden == "recortar":
        recortar(sys.argv[2:])
    elif orden == "hojas":
        hojas()
    elif orden == "componer":
        componer()
    else:
        sys.exit(__doc__)
