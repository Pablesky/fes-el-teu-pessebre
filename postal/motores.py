"""Motores de generación: simulado (gratis) y Gemini (de pago), con caché y libro de gastos."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import imagen
from .ajustes import Rutas, coste_desde_uso, estimar_coste


class ErrorPresupuesto(Exception):
    """La tanda de llamadas se pasaría del presupuesto."""


class ErrorMotor(Exception):
    """El modelo no devolvió una imagen (puede haber cobrado igualmente la entrada)."""

    def __init__(self, mensaje: str, coste: float = 0.0, uso: dict | None = None):
        super().__init__(mensaje)
        self.coste = coste
        self.uso = uso or {}


@dataclass
class Peticion:
    tarea: str  # "cara" | "avatar" | "escena"
    prompt: str
    imagenes: list[Image.Image]
    modelo: str
    tamano: str
    aspecto: str
    variante: int = 0
    pistas: dict = field(default_factory=dict)  # solo para el simulador; no se envían


@dataclass
class Resultado:
    imagen: Image.Image
    texto: str
    coste: float
    estimado: bool
    desde_cache: bool


class Libro:
    """Apunta cada llamada (real o simulada) en trabajo/gastos.jsonl."""

    def __init__(self, ruta: Path):
        self.ruta = ruta
        self._lock = threading.Lock()

    def apuntar(self, **datos) -> None:
        datos["fecha"] = datetime.now().isoformat(timespec="seconds")
        with self._lock, self.ruta.open("a", encoding="utf-8") as f:
            f.write(json.dumps(datos, ensure_ascii=False) + "\n")

    def totales(self) -> dict:
        t = {"real": 0.0, "simulado": 0.0, "llamadas_reales": 0, "llamadas_simuladas": 0}
        if self.ruta.exists():
            for linea in self.ruta.read_text(encoding="utf-8").splitlines():
                if not linea.strip():
                    continue
                d = json.loads(linea)
                if d.get("modo") == "real":
                    t["real"] += d.get("coste", 0.0)
                    t["llamadas_reales"] += 1
                else:
                    t["simulado"] += d.get("coste", 0.0)
                    t["llamadas_simuladas"] += 1
        t["real"] = round(t["real"], 6)
        t["simulado"] = round(t["simulado"], 6)
        return t


class Cache:
    """Guarda cada respuesta en disco para no pagar dos veces la misma petición."""

    def __init__(self, carpeta: Path):
        self.carpeta = carpeta
        carpeta.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def clave(modo: str, pet: Peticion) -> str:
        h = hashlib.sha256()
        h.update(json.dumps([modo, pet.tarea, pet.prompt, pet.modelo, pet.tamano, pet.aspecto, pet.variante]).encode())
        for img in pet.imagenes:
            h.update(f"{img.mode}{img.size}".encode())
            h.update(img.tobytes())
        return h.hexdigest()[:32]

    def existe(self, clave: str) -> bool:
        return (self.carpeta / f"{clave}.png").exists() and (self.carpeta / f"{clave}.json").exists()

    def leer(self, clave: str) -> tuple[Image.Image, dict] | None:
        if not self.existe(clave):
            return None
        datos = json.loads((self.carpeta / f"{clave}.json").read_text(encoding="utf-8"))
        return imagen.abrir(self.carpeta / f"{clave}.png"), datos

    def guardar(self, clave: str, img: Image.Image, datos: dict) -> None:
        img.save(self.carpeta / f"{clave}.png")
        (self.carpeta / f"{clave}.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")


class Motor:
    """Base común: caché, libro de gastos y llamadas en paralelo."""

    modo = "simulado"

    def __init__(self, rutas: Rutas, ajustes: dict):
        self.rutas = rutas
        self.ajustes = ajustes
        self.libro = Libro(rutas.gastos)
        self.cache = Cache(rutas.cache)

    def _llamar(self, pet: Peticion) -> tuple[Image.Image, str, dict, float, bool]:
        raise NotImplementedError

    def generar(self, pet: Peticion) -> Resultado:
        clave = self.cache.clave(self.modo, pet)
        guardado = self.cache.leer(clave)
        if guardado:
            img, datos = guardado
            return Resultado(img, datos.get("texto", ""), 0.0, False, True)
        try:
            img, texto, uso, coste, estimado = self._llamar(pet)
        except ErrorMotor as e:
            if e.coste:  # la llamada se hizo y Google cobra los tokens aunque no haya imagen
                self.libro.apuntar(
                    modo=self.modo, tarea=pet.tarea, modelo=pet.modelo, tamano=pet.tamano,
                    coste=round(e.coste, 5), estimado=False, uso=e.uso, fallida=True,
                )
            raise
        self.cache.guardar(clave, img, {"texto": texto, "uso": uso, "coste": coste, "modelo": pet.modelo})
        self.libro.apuntar(
            modo=self.modo,
            tarea=pet.tarea,
            modelo=pet.modelo,
            tamano=pet.tamano,
            coste=round(coste, 5),
            estimado=estimado,
            uso=uso,
        )
        return Resultado(img, texto, coste, estimado, False)

    def presupuestar(self, peticiones: list[Peticion]) -> float:
        """Coste estimado de las peticiones que no están ya en caché."""
        return sum(
            estimar_coste(p.modelo, p.tamano, len(p.imagenes))
            for p in peticiones
            if not self.cache.existe(self.cache.clave(self.modo, p))
        )

    def comprobar_presupuesto(self, peticiones: list[Peticion]) -> float:
        """El simulado no gasta, así que no hay nada que comprobar ni reservar."""
        return 0.0

    def generar_varias(self, peticiones: list[Peticion]) -> list[Resultado | Exception]:
        self.comprobar_presupuesto(peticiones)
        return self._en_paralelo(peticiones)

    def _en_paralelo(self, peticiones: list[Peticion]) -> list[Resultado | Exception]:
        def una(p: Peticion) -> Resultado | Exception:
            try:
                return self.generar(p)
            except Exception as e:  # cada candidato puede fallar por su cuenta
                return e

        with ThreadPoolExecutor(max_workers=max(1, min(4, len(peticiones)))) as ex:
            return list(ex.map(una, peticiones))


# --------------------------------------------------------------------------- simulado


def _sello(img: Image.Image, texto: str) -> None:
    """Marca las imágenes simuladas para que nunca se confundan con las de verdad."""
    d = ImageDraw.Draw(img)
    tam = max(16, img.width // 40)
    fuente = ImageFont.load_default(size=tam)
    caja = d.textbbox((0, 0), texto, font=fuente)
    margen = tam // 2
    d.rectangle((0, 0, caja[2] + 2 * margen, caja[3] + 2 * margen), fill=(20, 20, 20))
    d.text((margen, margen), texto, font=fuente, fill=(255, 210, 0))


def _simular_cara(pet: Peticion, rng: np.random.Generator) -> Image.Image:
    """Pega la cara de la referencia en la cabeza y luego imita lo que hace el modelo de
    verdad: devuelve el recorte un poco movido, escalado y con otro tono de color."""
    n = imagen.LADO_MODELO
    img = pet.imagenes[0].convert("RGB").resize((n, n))
    x0, y0, x1, y1 = (int(v) for v in pet.pistas.get("caja_cabeza", (384, 384, 640, 640)))
    w, h = max(8, x1 - x0), max(8, y1 - y0)
    if len(pet.imagenes) > 1:
        # Zona de la cabeza en un retrato de busto, sin apenas fondo alrededor.
        ref = ImageOps.fit(pet.imagenes[1].convert("RGB"), (512, 512), centering=(0.5, 0.4))
        cara = ref.crop((146, 70, 366, 380)).resize((w, h), Image.LANCZOS)
        alfa = Image.new("L", (w, h), 0)
        margen_x, margen_y = w * 0.06, h * 0.04
        ImageDraw.Draw(alfa).ellipse((margen_x, margen_y, w - 1 - margen_x, h - 1 - margen_y), fill=255)
        alfa = alfa.filter(ImageFilter.GaussianBlur(max(1, min(w, h) * 0.03)))
        img.paste(cara, (x0, y0), alfa)
    m = cv2.getRotationMatrix2D((n / 2, n / 2), float(rng.uniform(-0.6, 0.6)), float(1 + rng.uniform(-0.015, 0.015)))
    m[:, 2] += rng.uniform(-9, 9, 2)
    arr = cv2.warpAffine(np.asarray(img), m, (n, n), borderMode=cv2.BORDER_REFLECT)
    arr = np.clip(arr.astype(np.float32) * rng.uniform(0.92, 1.08, 3) + rng.uniform(-10, 10), 0, 255)
    salida = Image.fromarray(arr.astype(np.uint8))
    _sello(salida, f"SIMULADO v{pet.variante + 1}")
    return salida


def _simular_avatar(pet: Peticion, rng: np.random.Generator) -> Image.Image:
    if pet.imagenes:
        base = ImageOps.fit(pet.imagenes[0].convert("RGB"), (1024, 1024), centering=(0.5, 0.35))
    else:
        base = Image.new("RGB", (1024, 1024), (200, 200, 200))
    bgr = np.ascontiguousarray(np.asarray(base)[:, :, ::-1])
    dibujo = cv2.stylization(bgr, sigma_s=60, sigma_r=0.45)
    hsv = cv2.cvtColor(dibujo, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 0] = (hsv[..., 0] + rng.integers(-6, 7)) % 180
    hsv[..., 1] = np.clip(hsv[..., 1] * rng.uniform(1.05, 1.35), 0, 255)
    rgb = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)
    salida = Image.fromarray(rgb)
    _sello(salida, f"SIMULADO avatar v{pet.variante + 1}")
    return salida


def _simular_escena(pet: Peticion, rng: np.random.Generator) -> Image.Image:
    from .demo import dibujar_escena

    lado = {"1K": 1024, "2K": 1600, "4K": 2400}.get(pet.tamano, 1600)
    ancho, alto = imagen.dimensiones(pet.aspecto, lado)
    img, _ = dibujar_escena(int(pet.pistas.get("n_personas", 12)), ancho, alto, rng)
    _sello(img, f"SIMULADO escena v{pet.variante + 1}")
    return img


class MotorSimulado(Motor):
    """No llama a ninguna API: fabrica resultados creíbles y apunta lo que habría costado."""

    modo = "simulado"

    def _llamar(self, pet: Peticion):
        time.sleep(float(self.ajustes.get("latencia_simulada", 0.6)))
        rng = np.random.default_rng(int(self.cache.clave(self.modo, pet)[:8], 16))
        if pet.tarea == "cara":
            img = _simular_cara(pet, rng)
        elif pet.tarea == "avatar":
            img = _simular_avatar(pet, rng)
        else:
            img = _simular_escena(pet, rng)
        return img, "(simulado)", {}, estimar_coste(pet.modelo, pet.tamano, len(pet.imagenes)), True


# --------------------------------------------------------------------------- Gemini


def _a_dict(objeto) -> dict:
    if objeto is None:
        return {}
    try:
        return objeto.model_dump(exclude_none=True)
    except Exception:
        return {k: v for k, v in vars(objeto).items() if v is not None and not k.startswith("_")}


class MotorGemini(Motor):
    """Llama a la API de Gemini (Nano Banana). Cada llamada cuesta dinero."""

    modo = "real"

    def __init__(self, rutas: Rutas, ajustes: dict, clave: str, cliente=None):
        super().__init__(rutas, ajustes)
        if cliente is None:
            from google import genai

            cliente = genai.Client(api_key=clave)
        self.cliente = cliente
        self.metodo = ajustes.get("api_gemini", "interactions")
        self._lock_lote = threading.Lock()
        self._reservado = 0.0  # coste estimado de las tandas que están en marcha

    def comprobar_presupuesto(self, peticiones: list[Peticion]) -> float:
        nuevo = self.presupuestar(peticiones)
        gastado = self.libro.totales()["real"] + self._reservado
        limite = float(self.ajustes["presupuesto_usd"])
        if gastado + nuevo > limite:
            raise ErrorPresupuesto(
                f"Esta tanda costaría unos {nuevo:.2f} $ y ya llevas {gastado:.2f} $ de "
                f"{limite:.2f} $. Si quieres seguir, sube 'presupuesto_usd' en ajustes.json."
            )
        return nuevo

    def generar_varias(self, peticiones: list[Peticion]) -> list[Resultado | Exception]:
        # Varias tandas pueden ir a la vez: cada una reserva su coste estimado al empezar y
        # lo libera al acabar, así el tope también cuenta lo que está en marcha.
        with self._lock_lote:
            reserva = self.comprobar_presupuesto(peticiones)
            self._reservado += reserva
        try:
            return self._en_paralelo(peticiones)
        finally:
            with self._lock_lote:
                self._reservado -= reserva

    @staticmethod
    def _jpeg(img: Image.Image) -> bytes:
        return imagen.a_bytes(imagen.reducir(img, 2048), "JPEG", 95)

    def _llamar(self, pet: Peticion):
        if self.metodo == "generate_content":
            return self._generate_content(pet)
        try:
            return self._interactions(pet)
        except Exception as e:
            from google.genai import errors

            # Un 400/404 es un rechazo antes de generar (no se cobra): probamos la API clásica.
            if isinstance(e, errors.ClientError) and e.code in (400, 404):
                self.metodo = "generate_content"
                return self._generate_content(pet)
            raise

    def _interactions(self, pet: Peticion):
        entrada: list[dict] = [{"type": "text", "text": pet.prompt}]
        entrada += [
            {"type": "image", "data": base64.b64encode(self._jpeg(i)).decode(), "mime_type": "image/jpeg"}
            for i in pet.imagenes
        ]
        inter = self.cliente.interactions.create(
            model=pet.modelo,
            input=entrada,
            response_format={"type": "image", "aspect_ratio": pet.aspecto, "image_size": pet.tamano},
            store=False,  # que Google no guarde la conversación (son fotos de personas)
            timeout=300.0,
        )
        texto = inter.output_text or ""
        uso = _a_dict(inter.usage)
        if inter.output_image is None or not inter.output_image.data:
            errores = "; ".join(e.message for e in (inter.errors or []) if getattr(e, "message", None))
            raise ErrorMotor(
                f"El modelo no devolvió imagen (estado: {inter.status}). {texto} {errores}".strip(),
                coste_desde_uso(pet.modelo, pet.tamano, uso, con_imagen=False) if uso else 0.0,
                uso,
            )
        img = Image.open(io.BytesIO(base64.b64decode(inter.output_image.data))).convert("RGB")
        return self._cerrar(pet, img, texto, uso)

    def _generate_content(self, pet: Peticion):
        from google.genai import types

        partes: list = [pet.prompt]
        partes += [types.Part.from_bytes(data=self._jpeg(i), mime_type="image/jpeg") for i in pet.imagenes]
        resp = self.cliente.models.generate_content(
            model=pet.modelo,
            contents=partes,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE", "TEXT"],
                image_config=types.ImageConfig(aspect_ratio=pet.aspecto, image_size=pet.tamano),
            ),
        )
        img, textos = None, []
        for cand in resp.candidates or []:
            for parte in (cand.content.parts if cand.content else None) or []:
                if getattr(parte, "thought", False):
                    continue  # imágenes intermedias del "razonamiento"
                if parte.inline_data and parte.inline_data.data:
                    img = Image.open(io.BytesIO(parte.inline_data.data)).convert("RGB")
                elif parte.text:
                    textos.append(parte.text)
        texto = " ".join(textos)
        uso: dict = {}
        u = resp.usage_metadata
        if u:
            uso = {
                "total_input_tokens": u.prompt_token_count or 0,
                "total_output_tokens": u.candidates_token_count or 0,
                "total_thought_tokens": u.thoughts_token_count or 0,
            }
            if u.candidates_tokens_details:
                uso["output_tokens_by_modality"] = [
                    {"modality": str(getattr(d.modality, "value", d.modality)).lower(), "tokens": d.token_count or 0}
                    for d in u.candidates_tokens_details
                ]
        if img is None:
            raise ErrorMotor(
                f"El modelo no devolvió imagen. {texto}".strip(),
                coste_desde_uso(pet.modelo, pet.tamano, uso, con_imagen=False) if uso else 0.0,
                uso,
            )
        return self._cerrar(pet, img, texto, uso)

    @staticmethod
    def _cerrar(pet: Peticion, img: Image.Image, texto: str, uso: dict):
        if uso:
            return img, texto, uso, coste_desde_uso(pet.modelo, pet.tamano, uso), False
        return img, texto, uso, estimar_coste(pet.modelo, pet.tamano, len(pet.imagenes)), True
