"""Servidor local del editor (FastAPI). Solo escucha en 127.0.0.1."""

from __future__ import annotations

import hashlib
import io
import json
import re
import secrets
import shutil
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from . import imagen, prompts
from .ajustes import (
    ASPECTOS,
    PRECIOS,
    TAMANOS,
    TOKENS_PENSAMIENTO,
    TOKENS_POR_IMAGEN_ENTRADA,
    TOKENS_PROMPT,
    Rutas,
    cargar_ajustes,
    clave_api,
    guardar_ajustes,
)
from .motores import ErrorPresupuesto, Motor, MotorGemini, MotorSimulado, Peticion
from .proyecto import Persona, Proyecto, listar_personas, nfc

ESTATICOS = Path(__file__).parent / "static"
CARPETAS_PUBLICAS = {"personas", "avatares", "escenas", "trabajo", "salida", "versiones"}
TIPOS_TRABAJO = ("caras", "avatares", "escenas")
FOTOS_POR_CARA = 2
FOTOS_POR_AVATAR = 3
RE_TRABAJO = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{4}$")


class PetCara(BaseModel):
    persona: str
    caja_cabeza: list[float] = Field(min_length=4, max_length=4)
    contexto: float = Field(2.5, ge=1.2, le=6)
    modelo: str
    tamano: str = "1K"
    n: int = Field(3, ge=1, le=4)
    rotacion: Literal[0, 90, 180, 270] = 0  # giro horario para que la cabeza quede derecha


class PetMas(BaseModel):
    trabajo: str
    n: int = Field(2, ge=1, le=4)
    modelo: str | None = None
    tamano: str | None = None


class PetProcesar(BaseModel):
    trabajo: str
    candidato: int
    escala_mascara: float = Field(1.3, ge=0.5, le=3)
    difuminado: float = Field(0.25, ge=0, le=1)
    alinear: bool = True
    color: bool = True
    auto: bool = True


class PetPersona(BaseModel):
    persona: str


class PetVisible(BaseModel):
    persona: str
    visible: bool


class PetOrden(BaseModel):
    personas: list[str]


class PetAvatar(BaseModel):
    persona: str
    modelo: str
    tamano: str = "1K"
    n: int = Field(3, ge=1, le=4)
    ref_estilo: str | None = None


class PetEscena(BaseModel):
    descripcion: str
    modelo: str
    tamano: str = "4K"
    aspecto: str = "3:2"
    n: int = Field(2, ge=1, le=4)


class PetCandidato(BaseModel):
    trabajo: str
    candidato: int


class PetRuta(BaseModel):
    ruta: str


class PetAjustes(BaseModel):
    estilo: str | None = None
    descripcion_escena: str | None = None


def crear_motor(rutas: Rutas, ajustes: dict, modo: str) -> Motor:
    if modo == "real":
        clave = clave_api(rutas)
        if not clave:
            raise SystemExit("No encuentro la API key. Pon API_KEY=... en el fichero .env del proyecto.")
        return MotorGemini(rutas, ajustes, clave)
    return MotorSimulado(rutas, ajustes)


def crear_app(raiz: Path, modo: str = "simulado", motor: Motor | None = None) -> FastAPI:
    raiz = Path(raiz).resolve()
    rutas = Rutas(raiz)
    rutas.crear()
    ajustes = cargar_ajustes(rutas)
    motor = motor or crear_motor(rutas, ajustes, modo)
    proyecto = Proyecto(rutas)
    clave_secreta = clave_api(rutas) or ""

    app = FastAPI(title="Postal de Navidad")
    app.mount("/static", StaticFiles(directory=ESTATICOS), name="static")

    @app.middleware("http")
    async def sin_cache_en_la_interfaz(request, call_next):
        # Que el navegador revalide siempre el HTML/JS/CSS (si no cambian, responde 304).
        respuesta = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            respuesta.headers["Cache-Control"] = "no-cache"
        return respuesta

    # ------------------------------------------------------------------ utilidades

    def rel(ruta: Path) -> str:
        return ruta.resolve().relative_to(raiz).as_posix()

    def url(ruta: Path | None) -> str | None:
        if ruta is None or not ruta.exists():
            return None
        return f"/media/{quote(rel(ruta))}?v={ruta.stat().st_mtime_ns}"

    def mini(ruta: Path, lado: int = 240) -> str:
        return f"/miniatura/{quote(rel(ruta))}?lado={lado}&v={ruta.stat().st_mtime_ns}"

    def segura(ruta: str) -> Path:
        destino = (raiz / ruta).resolve()
        try:
            partes = destino.relative_to(raiz).parts
        except ValueError:
            raise HTTPException(403, "Ruta fuera del proyecto")
        if not partes or partes[0] not in CARPETAS_PUBLICAS:
            raise HTTPException(403, "Ruta no permitida")
        if not destino.is_file():
            raise HTTPException(404, "No existe")
        return destino

    def limpiar_error(e: Exception) -> str:
        texto = f"{type(e).__name__}: {e}" if not str(e) else str(e)
        if clave_secreta:
            texto = texto.replace(clave_secreta, "***")
        return texto[:500]

    def personas() -> dict[str, Persona]:
        return {p.id: p for p in listar_personas(rutas)}

    def persona(pid: str) -> Persona:
        p = personas().get(nfc(pid))
        if p is None:
            raise HTTPException(404, f"No hay ninguna carpeta personas/{pid}")
        return p

    def validar(modelo: str, tamano: str, aspecto: str | None = None) -> None:
        if modelo not in PRECIOS:
            raise HTTPException(400, f"Modelo desconocido: {modelo}")
        if tamano not in TAMANOS:
            raise HTTPException(400, f"Tamaño desconocido: {tamano}")
        if aspecto is not None and aspecto not in ASPECTOS:
            raise HTTPException(400, f"Proporción desconocida: {aspecto}")

    @lru_cache(maxsize=64)
    def _ref(ruta: str, _mtime: int) -> Image.Image:
        return imagen.reducir(imagen.abrir(ruta), 1536)

    def cargar_ref(ruta: Path) -> Image.Image:
        return _ref(str(ruta), ruta.stat().st_mtime_ns)

    def nuevo_trabajo(tipo: str) -> tuple[Path, str]:
        tid = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
        carpeta = rutas.trabajo / tipo / tid
        carpeta.mkdir(parents=True)
        return carpeta, tid

    # ---- versiones: nada se sobrescribe sin dejar copia

    def marca() -> str:
        return f"{datetime.now():%Y%m%d-%H%M%S}"

    def nombre_escena() -> str:
        return Path(proyecto.datos.get("escena") or "sin_escena").stem

    def libre(ruta: Path) -> Path:
        """La misma ruta o, si ya existe, una con _2, _3... para no pisar nada."""
        k, candidata = 2, ruta
        while candidata.exists() or candidata.with_suffix(".jpg").exists():
            candidata = ruta.with_name(f"{ruta.stem}_{k}{ruta.suffix}")
            k += 1
        return candidata

    def versionar(origen: Path, carpeta: Path, nombre: str) -> Path:
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = libre(carpeta / nombre)
        shutil.copyfile(origen, destino)
        return destino

    def leer_trabajo(tid: str, tipo: str | None = None) -> tuple[Path, dict]:
        if not RE_TRABAJO.match(tid):
            raise HTTPException(400, "Identificador de trabajo no válido")
        for t in (tipo,) if tipo else TIPOS_TRABAJO:
            carpeta = rutas.trabajo / t / tid
            if (carpeta / "meta.json").exists():
                return carpeta, json.loads((carpeta / "meta.json").read_text(encoding="utf-8"))
        raise HTTPException(404, "No encuentro ese trabajo")

    def guardar_meta(carpeta: Path, meta: dict) -> None:
        (carpeta / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    def candidato(meta: dict, i: int) -> dict:
        c = next((c for c in meta["candidatos"] if c["i"] == i and c.get("archivo")), None)
        if c is None:
            raise HTTPException(404, "Ese candidato no existe")
        return c

    def candidatos_json(meta: dict) -> list[dict]:
        return [{**c, "url": url(raiz / c["archivo"]) if c.get("archivo") else None} for c in meta["candidatos"]]

    def imagenes_trabajo(carpeta: Path, meta: dict) -> list[Image.Image]:
        imagenes = [imagen.abrir(carpeta / "recorte.png")] if meta["tipo"] == "caras" else []
        for r in meta["refs"]:
            ruta = raiz / r
            if not ruta.exists():
                raise HTTPException(409, f"Falta la imagen de referencia {r}")
            imagenes.append(cargar_ref(ruta))
        return imagenes

    def lanzar(carpeta: Path, meta: dict, imagenes: list[Image.Image], n: int, modelo: str, tamano: str) -> None:
        desde = len(meta["candidatos"])
        peticiones = [
            Peticion(
                tarea=meta["tarea"],
                prompt=meta["prompt"],
                imagenes=imagenes,
                modelo=modelo,
                tamano=tamano,
                aspecto=meta["aspecto"],
                variante=desde + k,
                pistas=meta.get("pistas", {}),
            )
            for k in range(n)
        ]
        try:
            resultados = motor.generar_varias(peticiones)
        except ErrorPresupuesto as e:
            raise HTTPException(402, limpiar_error(e))
        for k, r in enumerate(resultados):
            i = desde + k
            if isinstance(r, Exception):
                meta["candidatos"].append({"i": i, "error": limpiar_error(r), "modelo": modelo})
                continue
            archivo = carpeta / f"cand_{i}.png"
            r.imagen.save(archivo)
            meta["candidatos"].append(
                {"i": i, "archivo": rel(archivo), "coste": round(r.coste, 4), "cache": r.desde_cache,
                 "modelo": modelo, "tamano": tamano, "texto": (r.texto or "")[:300]}
            )
        guardar_meta(carpeta, meta)

    def respuesta_trabajo(carpeta: Path, meta: dict) -> dict:
        extra = {}
        if meta["tipo"] == "caras":
            extra = {"recorte": url(carpeta / "recorte.png"), "caja_recorte": meta["caja_recorte"]}
        return {
            "trabajo": meta["id"],
            "tipo": meta["tipo"],
            "persona": meta.get("persona"),
            "candidatos": candidatos_json(meta),
            "gastos": motor.libro.totales(),
            **extra,
        }

    def parche(carpeta: Path, meta: dict, pet: PetProcesar) -> tuple[Image.Image, dict]:
        c = candidato(meta, pet.candidato)
        x, y, lado = meta["caja_recorte"]
        img, info = imagen.construir_parche(
            imagen.abrir(raiz / c["archivo"]),
            imagen.abrir(carpeta / "recorte.png"),
            tuple(meta["caja_cabeza_rec"]),
            lado,
            pet.escala_mascara,
            pet.difuminado,
            pet.alinear,
            pet.color,
            pet.auto,
        )
        # El recorte se mandó girado para que la cabeza quedara derecha: se deshace el giro.
        return imagen.rotar(img, -meta.get("rotacion", 0)), info

    def estado() -> dict:
        lista = listar_personas(rutas)
        nombres = {p.id: p.nombre for p in lista}
        capas = proyecto.capas()
        con_capa = {c["persona"] for c in capas}
        escena = proyecto.escena()
        guardadas = sorted(
            (e for e in rutas.escenas.iterdir() if e.suffix.lower() in imagen.EXTENSIONES),
            key=lambda e: e.stat().st_mtime,
            reverse=True,
        )
        return {
            "modo": motor.modo,
            "presupuesto": float(ajustes["presupuesto_usd"]),
            "gastos": motor.libro.totales(),
            "precios": PRECIOS,
            "estimacion": {
                "tokens_imagen_entrada": TOKENS_POR_IMAGEN_ENTRADA,
                "tokens_prompt": TOKENS_PROMPT,
                "tokens_pensamiento": TOKENS_PENSAMIENTO,
                "fotos_por_cara": FOTOS_POR_CARA,
                "fotos_por_avatar": FOTOS_POR_AVATAR,
            },
            "ajustes": {
                k: ajustes[k]
                for k in (
                    "modelo_iterar", "modelo_final", "tamano_cara", "tamano_avatar", "tamano_escena",
                    "aspecto_escena", "contexto", "escala_mascara", "difuminado", "estilo", "descripcion_escena",
                )
            },
            "aspectos": ASPECTOS,
            "tamanos": TAMANOS,
            "escena": (
                {"url": url(proyecto.ruta_escena()), "ruta": rel(proyecto.ruta_escena()), "ancho": escena.width, "alto": escena.height}
                if escena
                else None
            ),
            "escenas_guardadas": [{"ruta": rel(e), "mini": mini(e, 320)} for e in guardadas],
            "personas": [
                {
                    "id": p.id,
                    "nombre": p.nombre,
                    "ficha": p.ficha,
                    "fotos": [mini(f) for f in p.fotos[:4]],
                    "n_fotos": len(p.fotos),
                    "avatar": url(p.avatar) if p.avatar else None,
                    "avatar_mini": mini(p.avatar) if p.avatar else None,
                    "tiene_capa": p.id in con_capa,
                }
                for p in lista
            ],
            "capas": [
                {**c, "nombre": nombres.get(c["persona"], c["persona"]), "url": url(raiz / c["parche"])}
                for c in capas
            ],
        }

    # ------------------------------------------------------------------ rutas

    @app.get("/")
    def inicio():
        return FileResponse(ESTATICOS / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/media/{ruta:path}")
    def media(ruta: str):
        return FileResponse(segura(ruta), headers={"Cache-Control": "max-age=3600"})

    @app.get("/miniatura/{ruta:path}")
    def miniatura(ruta: str, lado: int = 240):
        origen = segura(ruta)
        lado = max(32, min(lado, 1024))
        firma = hashlib.sha1(f"{origen}|{origen.stat().st_mtime_ns}|{lado}".encode()).hexdigest()[:20]
        destino = rutas.trabajo / "miniaturas" / f"{firma}.jpg"
        if not destino.exists():
            destino.parent.mkdir(parents=True, exist_ok=True)
            img = imagen.abrir(origen)
            img.thumbnail((lado, lado), Image.LANCZOS)
            img.save(destino, "JPEG", quality=85)
        return FileResponse(destino, headers={"Cache-Control": "max-age=86400"})

    @app.get("/api/estado")
    def api_estado():
        return estado()

    @app.post("/api/ajustes")
    def api_ajustes(pet: PetAjustes):
        for campo in ("estilo", "descripcion_escena"):
            valor = getattr(pet, campo)
            if valor is not None:
                ajustes[campo] = valor.strip()
        guardar_ajustes(rutas, ajustes)
        return {"ok": True}

    # ---- caras

    @app.post("/api/cara/generar")
    def cara_generar(pet: PetCara):
        p = persona(pet.persona)
        validar(pet.modelo, pet.tamano)
        escena = proyecto.escena()
        if escena is None:
            raise HTTPException(400, "Primero elige una escena base")
        x0, y0, x1, y1 = pet.caja_cabeza
        x0, x1 = sorted((max(0, x0), min(escena.width, x1)))
        y0, y1 = sorted((max(0, y0), min(escena.height, y1)))
        if x1 - x0 < 8 or y1 - y0 < 8:
            raise HTTPException(400, "El recuadro de la cabeza es demasiado pequeño")
        cabeza = (x0, y0, x1, y1)
        refs = ([p.avatar] if p.avatar else []) + p.fotos[:FOTOS_POR_CARA]
        if not refs:
            raise HTTPException(400, f"No hay fotos de {p.nombre} en personas/{p.id}/")
        caja = imagen.caja_recorte(cabeza, pet.contexto, escena.width, escena.height)
        recorte = imagen.recortar(escena, caja)
        caja_rec = imagen.caja_en_recorte(cabeza, caja)
        if pet.rotacion:  # p. ej. un elfo boca abajo: al modelo le llega la cabeza derecha
            recorte = imagen.rotar(recorte, pet.rotacion)
            caja_rec = imagen.rotar_caja(caja_rec, pet.rotacion, imagen.LADO_MODELO)
        carpeta, tid = nuevo_trabajo("caras")
        recorte.save(carpeta / "recorte.png")
        meta = {
            "tipo": "caras",
            "id": tid,
            "tarea": "cara",
            "persona": p.id,
            "prompt": prompts.prompt_cara(ajustes, p.ficha, bool(p.avatar), min(len(p.fotos), FOTOS_POR_CARA)),
            "aspecto": "1:1",
            "modelo": pet.modelo,
            "tamano": pet.tamano,
            "caja_cabeza": list(cabeza),
            "contexto": pet.contexto,
            "rotacion": pet.rotacion,
            "caja_recorte": list(caja),
            "caja_cabeza_rec": list(caja_rec),
            "refs": [rel(r) for r in refs],
            "pistas": {"caja_cabeza": list(caja_rec)},
            "candidatos": [],
            "escena": proyecto.datos.get("escena"),
            "fecha": datetime.now().isoformat(timespec="seconds"),
        }
        guardar_meta(carpeta, meta)
        lanzar(carpeta, meta, imagenes_trabajo(carpeta, meta), pet.n, pet.modelo, pet.tamano)
        return respuesta_trabajo(carpeta, meta)

    @app.post("/api/mas")
    def mas(pet: PetMas):
        carpeta, meta = leer_trabajo(pet.trabajo)
        modelo, tamano = pet.modelo or meta["modelo"], pet.tamano or meta["tamano"]
        validar(modelo, tamano)
        lanzar(carpeta, meta, imagenes_trabajo(carpeta, meta), pet.n, modelo, tamano)
        return respuesta_trabajo(carpeta, meta)

    @app.post("/api/cara/procesar")
    def cara_procesar(pet: PetProcesar):
        carpeta, meta = leer_trabajo(pet.trabajo, "caras")
        img, info = parche(carpeta, meta, pet)
        x, y, lado = meta["caja_recorte"]
        return {"previa": imagen.a_data_url(img, "WEBP", 92), "x": x, "y": y, "lado": lado, "info": info}

    # ---- capas

    @app.post("/api/capas/aceptar")
    def capas_aceptar(pet: PetProcesar):
        carpeta, meta = leer_trabajo(pet.trabajo, "caras")
        img, info = parche(carpeta, meta, pet)
        nombre = hashlib.sha1(meta["persona"].encode()).hexdigest()[:8]
        destino = rutas.trabajo / "capas" / f"capa_{nombre}_{meta['id']}_{pet.candidato}.png"
        destino.parent.mkdir(parents=True, exist_ok=True)
        img.save(destino)
        x, y, lado = meta["caja_recorte"]
        capa = {
            "persona": meta["persona"],
            "trabajo": meta["id"],
            "candidato": pet.candidato,
            "x": x,
            "y": y,
            "lado": lado,
            "parche": rel(destino),
            "caja_cabeza": meta["caja_cabeza"],
            "contexto": meta["contexto"],
            "rotacion": meta.get("rotacion", 0),
            "escala_mascara": pet.escala_mascara,
            "difuminado": pet.difuminado,
            "alinear": pet.alinear,
            "color": pet.color,
            "auto": pet.auto,
            "visible": True,
            "info": info,
        }
        proyecto.poner_capa(capa)
        # Cada cara aceptada queda guardada para siempre, aunque luego se sustituya.
        version = versionar(destino, rutas.versiones / "caras" / nombre_escena() / meta["persona"],
                            f"{marca()}_{meta['id']}_c{pet.candidato + 1}.png")
        version.with_suffix(".json").write_text(json.dumps(capa, indent=1, ensure_ascii=False), encoding="utf-8")
        return estado()

    @app.post("/api/capas/visible")
    def capas_visible(pet: PetVisible):
        proyecto.visible(nfc(pet.persona), pet.visible)
        return estado()

    @app.post("/api/capas/quitar")
    def capas_quitar(pet: PetPersona):
        proyecto.quitar_capa(nfc(pet.persona))
        return estado()

    @app.post("/api/capas/orden")
    def capas_orden(pet: PetOrden):
        proyecto.ordenar([nfc(p) for p in pet.personas])
        return estado()

    # ---- avatares

    @app.post("/api/avatar/generar")
    def avatar_generar(pet: PetAvatar):
        p = persona(pet.persona)
        validar(pet.modelo, pet.tamano)
        if not p.fotos:
            raise HTTPException(400, f"No hay fotos de {p.nombre} en personas/{p.id}/")
        refs = p.fotos[:FOTOS_POR_AVATAR]
        estilo = None
        if pet.ref_estilo:
            otra = persona(pet.ref_estilo)
            if otra.avatar and otra.id != p.id:
                estilo = otra.avatar
        carpeta, tid = nuevo_trabajo("avatares")
        meta = {
            "tipo": "avatares",
            "id": tid,
            "tarea": "avatar",
            "persona": p.id,
            "prompt": prompts.prompt_avatar(ajustes, p.ficha, len(refs), estilo is not None),
            "aspecto": "1:1",
            "modelo": pet.modelo,
            "tamano": pet.tamano,
            "refs": [rel(r) for r in refs + ([estilo] if estilo else [])],
            "pistas": {},
            "candidatos": [],
            "fecha": datetime.now().isoformat(timespec="seconds"),
        }
        guardar_meta(carpeta, meta)
        lanzar(carpeta, meta, imagenes_trabajo(carpeta, meta), pet.n, pet.modelo, pet.tamano)
        return respuesta_trabajo(carpeta, meta)

    @app.post("/api/avatar/aceptar")
    def avatar_aceptar(pet: PetCandidato):
        _, meta = leer_trabajo(pet.trabajo, "avatares")
        c = candidato(meta, pet.candidato)
        destino = rutas.avatares / f"{meta['persona']}.png"
        shutil.copyfile(raiz / c["archivo"], destino)
        versionar(destino, rutas.versiones / "avatares" / meta["persona"], f"{marca()}_{meta['id']}_c{pet.candidato + 1}.png")
        return estado()

    # ---- escena

    @app.post("/api/escena/generar")
    def escena_generar(pet: PetEscena):
        validar(pet.modelo, pet.tamano, pet.aspecto)
        if not pet.descripcion.strip():
            raise HTTPException(400, "Describe la escena")
        ajustes["descripcion_escena"] = pet.descripcion.strip()
        guardar_ajustes(rutas, ajustes)
        lista = listar_personas(rutas)
        carpeta, tid = nuevo_trabajo("escenas")
        meta = {
            "tipo": "escenas",
            "id": tid,
            "tarea": "escena",
            "prompt": prompts.prompt_escena(ajustes, pet.descripcion, [p.ficha for p in lista]),
            "aspecto": pet.aspecto,
            "modelo": pet.modelo,
            "tamano": pet.tamano,
            "refs": [],
            "pistas": {"n_personas": max(1, len(lista))},
            "candidatos": [],
            "fecha": datetime.now().isoformat(timespec="seconds"),
        }
        guardar_meta(carpeta, meta)
        lanzar(carpeta, meta, [], pet.n, pet.modelo, pet.tamano)
        return respuesta_trabajo(carpeta, meta)

    @app.post("/api/escena/aceptar")
    def escena_aceptar(pet: PetCandidato):
        _, meta = leer_trabajo(pet.trabajo, "escenas")
        c = candidato(meta, pet.candidato)
        destino = rutas.escenas / f"escena_{meta['id']}_{pet.candidato}.png"
        shutil.copyfile(raiz / c["archivo"], destino)
        proyecto.poner_escena(destino)
        return estado()

    @app.post("/api/escena/usar")
    def escena_usar(pet: PetRuta):
        ruta = segura(pet.ruta)
        if ruta.parent.resolve() != rutas.escenas.resolve():
            raise HTTPException(400, "Solo se pueden usar imágenes de la carpeta escenas/")
        proyecto.poner_escena(ruta)
        return estado()

    @app.post("/api/escena/subir")
    async def escena_subir(archivo: UploadFile = File(...)):
        datos = await archivo.read()
        try:
            with Image.open(io.BytesIO(datos)) as img:
                img = ImageOps.exif_transpose(img).convert("RGB")
        except Exception:
            raise HTTPException(400, "Eso no parece una imagen")
        destino = rutas.escenas / f"subida_{datetime.now():%Y%m%d-%H%M%S}.png"
        img.save(destino)
        proyecto.poner_escena(destino)
        return estado()

    # ---- exportar

    @app.post("/api/exportar")
    def exportar():
        img = proyecto.componer()
        if img is None:
            raise HTTPException(400, "No hay escena que exportar")
        # Cada exportación se guarda como versión; en salida/ queda la última de cada escena.
        escena = nombre_escena()
        version = libre(rutas.versiones / "postales" / escena / f"postal_{escena}_{marca()}.png")
        version.parent.mkdir(parents=True, exist_ok=True)
        img.save(version)
        img.save(version.with_suffix(".jpg"), "JPEG", quality=95)
        ultima = rutas.salida / f"postal_{escena}.png"
        shutil.copyfile(version, ultima)
        shutil.copyfile(version.with_suffix(".jpg"), ultima.with_suffix(".jpg"))
        return {
            "png": url(ultima),
            "jpg": url(ultima.with_suffix(".jpg")),
            "ruta": rel(ultima),
            "version": rel(version),
        }

    return app
