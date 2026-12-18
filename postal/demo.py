"""Datos inventados para probar el editor sin fotos reales y sin gastar."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import imagen
from .ajustes import Rutas, cargar_ajustes
from .proyecto import Proyecto


@dataclass
class PersonaDemo:
    nombre: str
    piel: tuple[int, int, int]
    pelo: tuple[int, int, int]
    peinado: str  # corto | largo | rizado | calvo | coleta
    gafas: bool
    barba: bool
    jersey: tuple[int, int, int]
    ficha: str


PERSONAS_DEMO = [
    PersonaDemo("Ana", (241, 200, 170), (70, 45, 30), "largo", False, False, (200, 40, 50), "long brown hair, no glasses"),
    PersonaDemo("Bruno", (225, 180, 150), (25, 25, 25), "corto", True, True, (30, 110, 60), "short black hair, beard, thick glasses"),
    PersonaDemo("Carla", (250, 215, 190), (215, 165, 70), "coleta", False, False, (40, 70, 160), "blonde ponytail"),
    PersonaDemo("Dani", (190, 140, 105), (40, 25, 15), "rizado", False, False, (230, 180, 40), "dark curly hair"),
    PersonaDemo("Elena", (245, 205, 180), (165, 60, 30), "largo", True, False, (120, 40, 140), "red hair, round glasses"),
    PersonaDemo("Fer", (210, 165, 130), (150, 150, 150), "calvo", False, True, (200, 90, 30), "bald, grey beard"),
    PersonaDemo("Gema", (160, 110, 80), (25, 15, 10), "rizado", False, False, (20, 140, 150), "afro hair, big earrings"),
    PersonaDemo("Hugo", (240, 195, 165), (110, 70, 40), "corto", False, False, (150, 30, 40), "short brown hair, round face"),
    PersonaDemo("Inés", (235, 190, 160), (30, 30, 30), "corto", True, False, (70, 70, 70), "black bob haircut, glasses"),
    PersonaDemo("Javi", (220, 175, 140), (175, 125, 75), "corto", False, True, (70, 120, 40), "light brown hair, short beard"),
    PersonaDemo("Lola", (250, 210, 185), (235, 205, 125), "largo", False, False, (220, 100, 140), "long blonde hair"),
    PersonaDemo("Marco", (200, 150, 115), (55, 35, 25), "corto", True, False, (40, 40, 120), "short hair, thin glasses"),
]


def _tono(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return tuple(int(max(0, min(255, c * factor))) for c in color)


def dibujar_retrato(p: PersonaDemo, rng: np.random.Generator) -> Image.Image:
    """Un retrato de busto esquemático (768×1024) con los rasgos de la ficha."""
    ancho, alto = 768, 1024
    fondo = tuple(int(v) for v in rng.integers(195, 240, 3))
    img = Image.new("RGB", (ancho, alto), fondo)
    d = ImageDraw.Draw(img)
    cx = ancho // 2
    if p.peinado == "largo":
        d.rounded_rectangle((cx - 195, 250, cx + 195, 830), radius=160, fill=p.pelo)
    d.ellipse((cx - 330, 770, cx + 330, 1320), fill=p.jersey)
    d.rectangle((cx - 62, 600, cx + 62, 800), fill=_tono(p.piel, 0.88))
    d.ellipse((cx - 178, 420, cx - 122, 515), fill=_tono(p.piel, 0.95))
    d.ellipse((cx + 122, 420, cx + 178, 515), fill=_tono(p.piel, 0.95))
    d.ellipse((cx - 150, 250, cx + 150, 650), fill=p.piel)
    if p.peinado in ("corto", "largo", "coleta"):
        d.chord((cx - 162, 222, cx + 162, 525), start=180, end=360, fill=p.pelo)
        d.pieslice((cx - 162, 222, cx + 162, 480), start=195, end=285, fill=p.pelo)
    elif p.peinado == "rizado":
        for ang in np.linspace(np.pi, 2 * np.pi, 12):
            x, y = cx + 150 * np.cos(ang), 410 + 170 * np.sin(ang)
            d.ellipse((x - 58, y - 58, x + 58, y + 58), fill=p.pelo)
    elif p.peinado == "calvo":
        d.ellipse((cx - 158, 380, cx - 118, 480), fill=p.pelo)
        d.ellipse((cx + 118, 380, cx + 158, 480), fill=p.pelo)
    if p.peinado == "coleta":
        d.ellipse((cx + 115, 290, cx + 235, 540), fill=p.pelo)
    d.line((cx - 92, 408, cx - 30, 400), fill=_tono(p.pelo, 0.8), width=9)
    d.line((cx + 30, 400, cx + 92, 408), fill=_tono(p.pelo, 0.8), width=9)
    for ox in (-60, 60):
        d.ellipse((cx + ox - 27, 428, cx + ox + 27, 468), fill=(250, 250, 250))
        d.ellipse((cx + ox - 12, 436, cx + ox + 12, 460), fill=(45, 35, 30))
    d.line((cx, 470, cx - 14, 530, cx + 6, 536), fill=_tono(p.piel, 0.75), width=6)
    if p.barba:
        d.chord((cx - 152, 430, cx + 152, 665), start=8, end=172, fill=p.pelo)
    d.arc((cx - 62, 535, cx + 62, 600), start=20, end=160, fill=(150, 45, 45), width=9)
    if p.gafas:
        for ox in (-60, 60):
            d.rounded_rectangle((cx + ox - 48, 415, cx + ox + 48, 482), radius=16, outline=(30, 30, 30), width=8)
        d.line((cx - 12, 445, cx + 12, 445), fill=(30, 30, 30), width=7)
    d.text((cx, 930), p.nombre, anchor="mm", font=imagen.fuente(88), fill=(255, 255, 255), stroke_width=5, stroke_fill=(30, 30, 30))
    return img


def _personaje(d: ImageDraw.ImageDraw, cx: float, cy: float, h: float, rng: np.random.Generator) -> list[int]:
    """Un figurante genérico (cabeza gris, jersey de color). Devuelve la caja de su cabeza."""
    w = 0.78 * h
    jersey = tuple(int(v) for v in rng.integers(40, 230, 3))
    d.rounded_rectangle((cx - 1.05 * h, cy + 0.55 * h, cx + 1.05 * h, cy + 2.4 * h), radius=int(0.4 * h), fill=jersey)
    for k in range(-3, 4):
        x, y, r = cx + k * 0.28 * h, cy + 1.15 * h, 0.08 * h
        d.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], fill=(245, 245, 245))
    piel = (212, 192, 172)
    d.rectangle((cx - 0.16 * h, cy + 0.35 * h, cx + 0.16 * h, cy + 0.65 * h), fill=_tono(piel, 0.9))
    d.ellipse((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), fill=piel)
    d.chord((cx - w / 2 - 0.04 * h, cy - h / 2 - 0.06 * h, cx + w / 2 + 0.04 * h, cy + 0.12 * h), start=180, end=360, fill=(115, 115, 115))
    for ox in (-0.17, 0.17):
        r = 0.045 * h
        d.ellipse((cx + ox * h - r, cy + 0.02 * h - r, cx + ox * h + r, cy + 0.02 * h + r), fill=(40, 40, 40))
    d.arc((cx - 0.15 * h, cy + 0.1 * h, cx + 0.15 * h, cy + 0.3 * h), start=20, end=160, fill=(120, 50, 50), width=max(2, int(0.03 * h)))
    if rng.random() < 0.33:
        d.polygon(
            [(cx - w / 2 - 0.05 * h, cy - 0.38 * h), (cx + w / 2 + 0.05 * h, cy - 0.38 * h), (cx + 0.6 * h, cy - 1.0 * h)],
            fill=(200, 30, 40),
        )
        d.rounded_rectangle((cx - w / 2 - 0.08 * h, cy - 0.47 * h, cx + w / 2 + 0.08 * h, cy - 0.33 * h), radius=int(0.06 * h), fill=(250, 250, 250))
        r = 0.1 * h
        d.ellipse((cx + 0.6 * h - r, cy - 1.0 * h - r, cx + 0.6 * h + r, cy - 1.0 * h + r), fill=(250, 250, 250))
    return [int(cx - w / 2 - 0.04 * h), int(cy - h / 2 - 0.06 * h), int(cx + w / 2 + 0.04 * h), int(cy + h / 2)]


def dibujar_escena(n: int, ancho: int, alto: int, rng: np.random.Generator) -> tuple[Image.Image, list[list[int]]]:
    """Escena navideña de mentira con n figurantes en dos filas. Devuelve la imagen y las
    cajas de las cabezas (útiles para tests)."""
    img = Image.new("RGB", (ancho, alto), (120, 30, 40))
    d = ImageDraw.Draw(img)
    grosor = max(2, ancho // 500)
    suelo = int(alto * 0.72)
    d.rectangle((0, suelo, ancho, alto), fill=(110, 75, 45))
    for x in range(0, ancho + ancho // 6, max(1, ancho // 14)):
        d.line((x, suelo, x - ancho // 20, alto), fill=(92, 60, 35), width=grosor)
    vx0, vy0, vx1, vy1 = int(ancho * 0.04), int(alto * 0.07), int(ancho * 0.2), int(alto * 0.33)
    d.rectangle((vx0, vy0, vx1, vy1), fill=(40, 60, 110), outline=(240, 235, 225), width=grosor * 3)
    d.line(((vx0 + vx1) // 2, vy0, (vx0 + vx1) // 2, vy1), fill=(240, 235, 225), width=grosor * 2)
    d.line((vx0, (vy0 + vy1) // 2, vx1, (vy0 + vy1) // 2), fill=(240, 235, 225), width=grosor * 2)
    for _ in range(70):
        x, y = rng.integers(vx0 + 8, vx1 - 8), rng.integers(vy0 + 8, vy1 - 8)
        r = int(rng.integers(1, 4)) * grosor
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255))
    colores = [(255, 210, 60), (80, 200, 120), (240, 80, 80), (90, 150, 255)]
    for i in range(32):
        x = int(ancho * (i + 0.5) / 32)
        y = int(alto * 0.035 + np.sin(i / 2) * alto * 0.012)
        r = max(4, ancho // 260)
        d.ellipse((x - r, y - r, x + r, y + r), fill=colores[i % 4])
    ax, base, alto_arbol = int(ancho * 0.89), suelo + int(alto * 0.06), int(alto * 0.64)
    for k in range(3):
        mitad = int(ancho * (0.1 - 0.022 * k))
        abajo = base - k * alto_arbol // 4
        arriba = abajo - alto_arbol // 2
        d.polygon([(ax - mitad, abajo), (ax + mitad, abajo), (ax, arriba)], fill=(30, 110 + 15 * k, 55))
    d.rectangle((ax - ancho // 80, base, ax + ancho // 80, base + alto // 25), fill=(90, 55, 30))
    for _ in range(26):
        y = int(rng.integers(base - alto_arbol + alto // 8, base - 10))
        mitad = (base - y) / alto_arbol * ancho * 0.09
        x = int(ax + rng.uniform(-mitad, mitad))
        r = max(5, ancho // 200)
        d.ellipse((x - r, y - r, x + r, y + r), fill=colores[int(rng.integers(0, 4))])
    cima = base - alto_arbol + alto // 40
    r = alto * 0.035
    d.polygon(
        [(ax + r * np.cos(a) * (1 if i % 2 == 0 else 0.45), cima + r * np.sin(a) * (1 if i % 2 == 0 else 0.45))
         for i, a in enumerate(np.linspace(-np.pi / 2, 1.5 * np.pi, 11)[:-1])],
        fill=(255, 215, 0),
    )
    cajas: list[list[int]] = []
    x0, x1 = ancho * 0.07, ancho * 0.76
    atras, delante = n // 2, n - n // 2
    for j in range(atras):
        cajas.append(_personaje(d, x0 + (x1 - x0) * (j + 1) / (atras + 1), alto * 0.34, alto * 0.085, rng))
    for j in range(delante):
        cajas.append(_personaje(d, x0 + (x1 - x0) * (j + 0.5) / delante, alto * 0.6, alto * 0.1, rng))
    return img, cajas


def crear_demo(raiz: Path, rehacer: bool = False) -> list[list[int]]:
    """Crea un proyecto de prueba en `raiz` con 12 personas inventadas y una escena."""
    if rehacer and raiz.exists():
        shutil.rmtree(raiz)
    rutas = Rutas(raiz)
    rutas.crear()
    rng = np.random.default_rng(2026)
    for p in PERSONAS_DEMO:
        carpeta = rutas.personas / p.nombre
        carpeta.mkdir(parents=True, exist_ok=True)
        retrato = dibujar_retrato(p, rng)
        if not (carpeta / "foto1.png").exists():
            retrato.save(carpeta / "foto1.png")
        if not (carpeta / "ficha.txt").exists():
            (carpeta / "ficha.txt").write_text(p.ficha + "\n", encoding="utf-8")
    escena, cajas = dibujar_escena(len(PERSONAS_DEMO), 2400, 1600, np.random.default_rng(7))
    ruta_escena = rutas.escenas / "escena_demo.png"
    if not ruta_escena.exists():
        escena.save(ruta_escena)
    (rutas.trabajo / "cajas_demo.json").write_text(json.dumps(cajas), encoding="utf-8")
    cargar_ajustes(rutas)
    proyecto = Proyecto(rutas)
    if proyecto.ruta_escena() is None:
        proyecto.poner_escena(ruta_escena)
    return cajas
