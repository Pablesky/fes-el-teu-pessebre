"""Personas (a partir de personas/) y estado del proyecto: escena base y capas de caras."""

from __future__ import annotations

import json
import shutil
import threading
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image

from . import imagen
from .ajustes import Rutas


def nfc(texto: str) -> str:
    """macOS puede guardar 'Inés' descompuesto; normalizamos para comparar nombres."""
    return unicodedata.normalize("NFC", texto)


@dataclass
class Persona:
    id: str
    nombre: str
    fotos: list[Path]
    ficha: str
    avatar: Path | None


def listar_personas(rutas: Rutas) -> list[Persona]:
    """Cada subcarpeta de personas/ es una persona: sus fotos + un ficha.txt opcional."""
    personas: list[Persona] = []
    if not rutas.personas.exists():
        return personas
    carpetas = sorted(
        (c for c in rutas.personas.iterdir() if c.is_dir() and not c.name.startswith(".")),
        key=lambda c: nfc(c.name).lower(),
    )
    for carpeta in carpetas:
        pid = nfc(carpeta.name)
        fotos = sorted(
            f for f in carpeta.iterdir() if f.suffix.lower() in imagen.EXTENSIONES and not f.name.startswith(".")
        )
        ficha_txt = carpeta / "ficha.txt"
        ficha = ficha_txt.read_text(encoding="utf-8").strip() if ficha_txt.exists() else ""
        avatar = rutas.avatares / f"{pid}.png"
        nombre = pid.replace("_", " ").strip()
        personas.append(
            Persona(
                id=pid,
                nombre=nombre[:1].upper() + nombre[1:],
                fotos=fotos,
                ficha=ficha,
                avatar=avatar if avatar.exists() else None,
            )
        )
    return personas


class Proyecto:
    """proyecto.json: la escena base y una capa (parche RGBA) por persona."""

    def __init__(self, rutas: Rutas):
        self.rutas = rutas
        self.lock = threading.RLock()
        self.datos: dict = {"escena": None, "capas_por_escena": {}}
        if rutas.proyecto.exists():
            self.datos.update(json.loads(rutas.proyecto.read_text(encoding="utf-8")))
        antiguas = self.datos.pop("capas", None)  # formato anterior: una sola lista de capas
        if antiguas and self.datos.get("escena"):
            self.datos.setdefault("capas_por_escena", {}).setdefault(self.datos["escena"], antiguas)
        self._escena: tuple[tuple[str, int], Image.Image] | None = None

    def guardar(self) -> None:
        with self.lock:
            tmp = self.rutas.proyecto.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.datos, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            tmp.replace(self.rutas.proyecto)

    def rel(self, ruta: Path) -> str:
        return ruta.resolve().relative_to(self.rutas.raiz.resolve()).as_posix()

    # ------------------------------------------------------------------ escena

    def ruta_escena(self) -> Path | None:
        rel = self.datos.get("escena")
        if not rel:
            return None
        ruta = self.rutas.raiz / rel
        return ruta if ruta.exists() else None

    def escena(self) -> Image.Image | None:
        ruta = self.ruta_escena()
        if ruta is None:
            return None
        firma = (str(ruta), ruta.stat().st_mtime_ns)
        if self._escena is None or self._escena[0] != firma:
            self._escena = (firma, imagen.abrir(ruta))
        return self._escena[1]

    def poner_escena(self, ruta: Path) -> None:
        """Cambia la escena base. Cada escena conserva sus propias caras, así que se puede
        ir y volver entre versiones sin perder nada."""
        with self.lock:
            if self.rutas.proyecto.exists():
                copia = self.rutas.trabajo / f"proyecto_{datetime.now():%Y%m%d-%H%M%S}.json"
                shutil.copyfile(self.rutas.proyecto, copia)
            self.datos["escena"] = self.rel(ruta)
            self.guardar()

    # ------------------------------------------------------------------ capas

    def capas(self) -> list[dict]:
        """Capas de la escena actual (cada escena tiene las suyas)."""
        escena = self.datos.get("escena")
        if not escena:
            return []
        return self.datos.setdefault("capas_por_escena", {}).setdefault(escena, [])

    def capa(self, persona: str) -> dict | None:
        return next((c for c in self.capas() if c["persona"] == persona), None)

    def poner_capa(self, capa: dict) -> None:
        with self.lock:
            capas = self.capas()
            for i, c in enumerate(capas):
                if c["persona"] == capa["persona"]:
                    capas[i] = capa
                    break
            else:
                capas.append(capa)
            self.guardar()

    def quitar_capa(self, persona: str) -> None:
        with self.lock:
            capas = self.capas()
            capas[:] = [c for c in capas if c["persona"] != persona]
            self.guardar()

    def visible(self, persona: str, visible: bool) -> None:
        with self.lock:
            capa = self.capa(persona)
            if capa:
                capa["visible"] = visible
                self.guardar()

    def ordenar(self, personas: list[str]) -> None:
        """Reordena las capas (las primeras quedan debajo)."""
        with self.lock:
            posicion = {p: i for i, p in enumerate(personas)}
            self.capas().sort(key=lambda c: posicion.get(c["persona"], len(posicion)))
            self.guardar()

    def componer(self) -> Image.Image | None:
        escena = self.escena()
        if escena is None:
            return None
        parches = []
        for c in self.capas():
            ruta = self.rutas.raiz / c["parche"]
            if c.get("visible", True) and ruta.exists():
                with Image.open(ruta) as p:
                    parches.append((p.convert("RGBA"), c["x"], c["y"]))
        return imagen.componer(escena, parches)
