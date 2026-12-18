"""Operaciones de imagen: recortes, máscaras, alineado, color y composición."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

try:  # fotos de iPhone (.heic)
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover
    pass

LADO_MODELO = 1024
EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}

Caja = tuple[float, float, float, float]  # x0, y0, x1, y1


_FUENTES_SISTEMA = (
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
)


def fuente(tam: int):
    """Una fuente con acentos (la de Pillow por defecto no trae la «é»)."""
    from PIL import ImageFont

    for ruta in _FUENTES_SISTEMA:
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default(size=tam)


def abrir(ruta: Path | str) -> Image.Image:
    """Abre una imagen en RGB respetando la rotación EXIF de las fotos de móvil."""
    with Image.open(ruta) as img:
        return ImageOps.exif_transpose(img).convert("RGB")


def a_bytes(img: Image.Image, formato: str = "PNG", calidad: int = 95) -> bytes:
    buf = io.BytesIO()
    if formato.upper() in ("JPEG", "JPG"):
        img.convert("RGB").save(buf, "JPEG", quality=calidad)
    elif formato.upper() == "WEBP":
        img.save(buf, "WEBP", quality=calidad)
    else:
        img.save(buf, "PNG")
    return buf.getvalue()


def a_data_url(img: Image.Image, formato: str = "WEBP", calidad: int = 90) -> str:
    mime = {"WEBP": "image/webp", "PNG": "image/png", "JPEG": "image/jpeg"}[formato]
    return f"data:{mime};base64," + base64.b64encode(a_bytes(img, formato, calidad)).decode()


def reducir(img: Image.Image, lado_max: int) -> Image.Image:
    """Copia reducida para que el lado mayor no pase de lado_max."""
    if max(img.size) <= lado_max:
        return img.copy()
    copia = img.copy()
    copia.thumbnail((lado_max, lado_max), Image.LANCZOS)
    return copia


# --------------------------------------------------------------------------- recortes


def caja_recorte(caja_cabeza: Caja, contexto: float, ancho: int, alto: int) -> tuple[int, int, int]:
    """Cuadrado centrado en la cabeza, de lado contexto × tamaño de la cabeza, dentro de la escena."""
    x0, y0, x1, y1 = caja_cabeza
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    lado = int(round(max(x1 - x0, y1 - y0) * contexto))
    lado = max(64, min(lado, ancho, alto))
    x = int(round(cx - lado / 2))
    y = int(round(cy - lado / 2))
    x = min(max(0, x), ancho - lado)
    y = min(max(0, y), alto - lado)
    return x, y, lado


def recortar(escena: Image.Image, caja: tuple[int, int, int], lado_salida: int = LADO_MODELO) -> Image.Image:
    x, y, lado = caja
    return escena.crop((x, y, x + lado, y + lado)).resize((lado_salida, lado_salida), Image.LANCZOS)


_TRANSPUESTAS = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}


def rotar(img: Image.Image, grados: int) -> Image.Image:
    """Gira la imagen `grados` en sentido horario (múltiplos de 90, sin pérdidas)."""
    grados %= 360
    return img.copy() if grados == 0 else img.transpose(_TRANSPUESTAS[grados])


def rotar_caja(caja: Caja, grados: int, lado: int) -> Caja:
    """La misma caja después de girar `grados` en sentido horario un cuadrado de `lado` px."""
    grados %= 360
    x0, y0, x1, y1 = caja

    def punto(x: float, y: float) -> tuple[float, float]:
        if grados == 90:
            return lado - y, x
        if grados == 180:
            return lado - x, lado - y
        if grados == 270:
            return y, lado - x
        return x, y

    (ax, ay), (bx, by) = punto(x0, y0), punto(x1, y1)
    return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))


def caja_en_recorte(caja_cabeza: Caja, caja: tuple[int, int, int], lado_salida: int = LADO_MODELO) -> Caja:
    """Pasa la caja de la cabeza a coordenadas del recorte reescalado."""
    x, y, lado = caja
    s = lado_salida / lado
    x0, y0, x1, y1 = caja_cabeza
    return ((x0 - x) * s, (y0 - y) * s, (x1 - x) * s, (y1 - y) * s)


# --------------------------------------------------------------------------- máscaras


def mascara_elipse(lado: int, caja: Caja, escala: float = 1.0, difuminado: float = 0.0) -> np.ndarray:
    """Elipse inscrita en la caja (agrandada por `escala`) con borde suave. Valores en [0, 1].

    El difuminado se mete hacia dentro, así que la máscara casi no se sale de la elipse.
    """
    x0, y0, x1, y1 = caja
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rx, ry = (x1 - x0) / 2 * escala, (y1 - y0) / 2 * escala
    sigma = difuminado * min(rx, ry) / 2
    rx_in, ry_in = max(1.0, rx - sigma), max(1.0, ry - sigma)
    mascara = Image.new("L", (lado, lado), 0)
    ImageDraw.Draw(mascara).ellipse((cx - rx_in, cy - ry_in, cx + rx_in, cy + ry_in), fill=255)
    if sigma >= 0.5:
        mascara = mascara.filter(ImageFilter.GaussianBlur(sigma))
    return np.asarray(mascara, dtype=np.float32) / 255.0


# --------------------------------------------------------------------------- alineado y color


def alinear(candidato: np.ndarray, referencia: np.ndarray, excluir: np.ndarray) -> tuple[np.ndarray, dict]:
    """Corrige el pequeño desplazamiento/escala con el que el modelo devuelve el recorte.

    Estima una afinidad con ECC (invariante a cambios de brillo) usando solo la zona que
    NO es la cabeza, porque fuera de ella candidato y original deberían coincidir.
    """
    lado = referencia.shape[0]
    pequeno = 512
    s = pequeno / lado
    ref_g = cv2.cvtColor(cv2.resize(referencia, (pequeno, pequeno), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
    cand_g = cv2.cvtColor(cv2.resize(candidato, (pequeno, pequeno), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
    valida = (cv2.resize(excluir, (pequeno, pequeno)) < 0.05).astype(np.uint8) * 255
    warp = np.eye(2, 3, dtype=np.float32)
    criterio = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-5)
    try:
        cc, warp = cv2.findTransformECC(ref_g, cand_g, warp, cv2.MOTION_AFFINE, criterio, valida, 5)
    except cv2.error:
        return candidato, {"ok": False, "motivo": "el alineado no converge"}
    warp = warp.astype(np.float64)
    warp[:, 2] /= s
    escala = float(np.sqrt(abs(np.linalg.det(warp[:, :2]))))
    centro = np.array([lado / 2, lado / 2])
    dx, dy = (float(v) for v in warp[:, :2] @ centro + warp[:, 2] - centro)  # movimiento en el centro
    if abs(escala - 1) > 0.08 or max(abs(dx), abs(dy)) > 0.08 * lado:
        return candidato, {"ok": False, "motivo": "desplazamiento sospechoso, no se aplica"}
    alineado = cv2.warpAffine(
        candidato,
        warp,
        (lado, lado),
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REFLECT,
    )
    return alineado, {"ok": True, "cc": round(float(cc), 4), "dx": round(dx, 1), "dy": round(dy, 1), "escala": round(escala, 4)}


def zona_lejana(lado: int, caja: Caja, escala_mascara: float) -> np.ndarray:
    """Parte del recorte lejos de la cabeza, donde el modelo no debería haber cambiado nada
    (salvo el color al redibujar). Si el recorte es muy ajustado, se acerca un poco."""
    for escala in (max(2.2, escala_mascara * 1.7), 1.9, 1.6):
        fuera = mascara_elipse(lado, caja, escala, 0.0) < 0.5
        if fuera.mean() >= 0.05:
            return fuera.astype(np.float32)
    return np.zeros((lado, lado), np.float32)


def corregir_deriva(candidato: np.ndarray, referencia: np.ndarray, lejos: np.ndarray, familias: int = 12) -> tuple[np.ndarray, dict]:
    """Deshace los cambios de color que mete el modelo al redibujar el recorte entero.

    La deriva no es uniforme (en una prueba real avivó el rojo del fondo y aclaró el jersey
    sin tocar lo demás), así que se corrige por familias de color: se agrupan los colores del
    candidato en la zona `lejos`, se mide cuánto se movió cada familia respecto al original y
    ese desplazamiento se aplica a los píxeles de colores parecidos, estén donde estén. Los
    colores nuevos (piel, barba, pelo) quedan como los pintó el modelo. Una familia cuyo
    desplazamiento no es coherente (contenido nuevo que cae en la zona lejana) se descarta."""
    info = {"familias": 0}
    sel = lejos > 0.5
    if sel.sum() < 2000:
        return candidato, info
    rng = np.random.default_rng(0)
    c_lejos = candidato[sel].astype(np.float32)
    r_lejos = referencia[sel].astype(np.float32)
    idx = rng.choice(len(c_lejos), min(20000, len(c_lejos)), replace=False)
    c_m, r_m = c_lejos[idx], r_lejos[idx]
    k = int(min(familias, len(np.unique(c_m.astype(np.uint8), axis=0))))
    cv2.setRNGSeed(0)
    criterio = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    try:
        _, etiquetas, centros = cv2.kmeans(c_m, k, None, criterio, 2, cv2.KMEANS_PP_CENTERS)
    except cv2.error:
        return candidato, info
    etiquetas = etiquetas.ravel()
    elegidos: list[tuple[np.ndarray, np.ndarray, float]] = []
    for j in range(k):
        m = etiquetas == j
        if m.sum() < 50:
            continue
        delta = r_m[m] - c_m[m]
        desplazamiento = np.median(delta, axis=0)
        if float(np.median(np.abs(delta - desplazamiento).max(axis=1))) > 20:
            continue  # incoherente: no es deriva, es contenido nuevo
        radio = float(np.median(np.linalg.norm(c_m[m] - centros[j], axis=1)))
        elegidos.append((centros[j], desplazamiento, max(12.0, 2.0 * radio)))
    if not elegidos:
        return candidato, info
    centros = np.array([e[0] for e in elegidos], np.float32)
    desplaz = np.array([e[1] for e in elegidos], np.float32)
    sigma = np.array([e[2] for e in elegidos], np.float32)
    lado = candidato.shape[0]
    p = min(512, lado)
    pixeles = cv2.resize(candidato, (p, p), interpolation=cv2.INTER_AREA).reshape(-1, 3).astype(np.float32)
    d2 = ((pixeles[:, None, :] - centros[None, :, :]) ** 2).sum(-1)
    w = np.exp(-d2 / (2 * sigma[None, :] ** 2))
    total = w.sum(1, keepdims=True)
    campo = (w @ desplaz) / np.maximum(total, 1e-6) * np.clip(total, 0, 1)
    campo = cv2.resize(campo.reshape(p, p, 3).astype(np.float32), (lado, lado), interpolation=cv2.INTER_LINEAR)
    info["familias"] = len(elegidos)
    return np.clip(candidato.astype(np.float32) + campo + 0.5, 0, 255).astype(np.uint8), info


def mascara_cambios(
    candidato: np.ndarray, referencia: np.ndarray, caja: Caja, escala_zona: float, lejos: np.ndarray | None = None
) -> tuple[np.ndarray, float]:
    """Lo que el modelo cambió de verdad alrededor de la cabeza (una melena que cae por los
    hombros, una cabeza más grande que la del figurante, una barba larga...). Se queda con
    las manchas de cambio que tocan la cabeza y no pasan de una elipse `escala_zona` veces la
    caja. El umbral se adapta al ruido que queda en la zona lejana. Devuelve (máscara, umbral)."""
    lado = referencia.shape[0]
    diff = np.abs(candidato.astype(np.int16) - referencia.astype(np.int16)).max(axis=2).astype(np.float32)
    diff = cv2.GaussianBlur(diff, (0, 0), 1.5)
    umbral = 24.0
    if lejos is not None and (lejos > 0.5).sum() > 1000:
        umbral = max(24.0, 1.5 * float(np.percentile(diff[lejos > 0.5], 90)) + 10)
    binaria = (diff > umbral).astype(np.uint8)
    binaria = cv2.morphologyEx(binaria, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    binaria = cv2.morphologyEx(binaria, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21)))
    cabeza = mascara_elipse(lado, caja, 1.0, 0.0) > 0.5
    _, etiquetas = cv2.connectedComponents(binaria)
    tocan = np.unique(etiquetas[cabeza & (binaria > 0)])
    cambios = np.isin(etiquetas, tocan[tocan > 0])
    zona = mascara_elipse(lado, caja, escala_zona, 0.0) > 0.5
    return cambios & zona, umbral


def suavizar(binaria: np.ndarray, difuminado: float, caja: Caja) -> np.ndarray:
    """Borde suave hacia fuera: el degradado cae en zona que el modelo no tocó, donde
    original y candidato (ya corregido de color) coinciden, así que no deja costura."""
    x0, y0, x1, y1 = caja
    sigma = max(0.5, difuminado * min(x1 - x0, y1 - y0) / 8)
    k = 2 * int(round(sigma)) + 1
    dilatada = cv2.dilate(binaria.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    return np.clip(cv2.GaussianBlur(dilatada.astype(np.float32), (0, 0), sigma), 0, 1)


# --------------------------------------------------------------------------- parches y composición


def construir_parche(
    candidato: Image.Image,
    recorte: Image.Image,
    caja_cabeza_rec: Caja,
    lado: int,
    escala_mascara: float = 1.3,
    difuminado: float = 0.25,
    alinear_on: bool = True,
    color_on: bool = True,
    auto_on: bool = True,
) -> tuple[Image.Image, dict]:
    """Convierte un candidato en un parche RGBA listo para pegar sobre la escena.

    `recorte` es el original que se mandó al modelo; `lado` es el tamaño del recorte en la
    escena (en píxeles reales), al que se reduce el parche. Con `auto_on`, la máscara es la
    elipse más todo lo que el modelo cambió pegado a la cabeza (p. ej. el pelo largo).
    """
    n = LADO_MODELO
    ref = np.asarray(recorte.convert("RGB").resize((n, n), Image.LANCZOS))
    cand = np.asarray(candidato.convert("RGB").resize((n, n), Image.LANCZOS))
    excluir = mascara_elipse(n, caja_cabeza_rec, escala_mascara * 1.35, 0.0)
    info: dict = {"alineado": None}
    if alinear_on:
        cand, info["alineado"] = alinear(cand, ref, excluir)
    lejos = zona_lejana(n, caja_cabeza_rec, escala_mascara)
    if color_on:
        cand, info["color"] = corregir_deriva(cand, ref, lejos)
    binaria = mascara_elipse(n, caja_cabeza_rec, escala_mascara, 0.0) > 0.5
    if auto_on:
        cambios, umbral = mascara_cambios(cand, ref, caja_cabeza_rec, max(2.0, escala_mascara * 1.9), lejos)
        info["auto_px"] = int((cambios & ~binaria).sum())
        info["umbral"] = round(umbral, 1)
        binaria = binaria | cambios
    mascara = suavizar(binaria, difuminado, caja_cabeza_rec)
    parche = Image.fromarray(cand).resize((lado, lado), Image.LANCZOS).convert("RGBA")
    alfa = Image.fromarray((mascara * 255).astype(np.uint8)).resize((lado, lado), Image.BILINEAR)
    parche.putalpha(alfa)
    return parche, info


def componer(escena: Image.Image, capas: list[tuple[Image.Image, int, int]]) -> Image.Image:
    """Pega los parches (RGBA) en orden sobre la escena."""
    base = escena.convert("RGBA")
    for parche, x, y in capas:
        base.alpha_composite(parche, (int(x), int(y)))
    return base.convert("RGB")


def dimensiones(aspecto: str, lado_largo: int) -> tuple[int, int]:
    a, b = (int(v) for v in aspecto.split(":"))
    if a >= b:
        return lado_largo, int(round(lado_largo * b / a))
    return int(round(lado_largo * a / b)), lado_largo
