"""Rutas del proyecto, ajustes editables, precios y lectura de la API key."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent

# Precios oficiales de la API de Gemini, tier de pago, consultados en noviembre de 2026
# (https://aistudio.google.com/docs/pricing). USD por millón de tokens, y cuántos tokens
# ocupa cada imagen de salida según su tamaño.
PRECIOS: dict[str, dict] = {
    "gemini-nano-banana-2.1": {
        "nombre": "Nano Banana 2.1",
        "entrada": 1.50,
        "texto_salida": 7.50,  # incluye el "thinking"
        "imagen_salida": 30.00,
        "tokens_imagen": {"1K": 1120, "2K": 1680, "4K": 3780},
    },
    "gemini-3-pro-image": {
        "nombre": "Nano Banana Pro",
        "entrada": 2.00,
        "texto_salida": 12.00,
        "imagen_salida": 120.00,
        "tokens_imagen": {"1K": 1120, "2K": 1120, "4K": 2000},
    },
}

# Estimaciones conservadoras para lo que no sabemos antes de llamar.
TOKENS_POR_IMAGEN_ENTRADA = 1120
TOKENS_PROMPT = 400
TOKENS_PENSAMIENTO = 600

ASPECTOS = ["3:2", "16:9", "4:3", "1:1", "21:9", "2:3", "3:4", "9:16"]
TAMANOS = ["1K", "2K", "4K"]

AJUSTES_POR_DEFECTO: dict = {
    "presupuesto_usd": 10.0,
    "modelo_iterar": "gemini-nano-banana-2.1",
    "modelo_final": "gemini-3-pro-image",
    "tamano_cara": "1K",
    "tamano_avatar": "1K",
    "tamano_escena": "4K",
    "aspecto_escena": "3:2",
    "contexto": 2.5,
    "escala_mascara": 1.3,
    "difuminado": 0.25,
    "latencia_simulada": 0.6,
    "estilo": (
        "3D animated feature film style: stylised, appealing characters with slightly "
        "caricatured proportions, soft global illumination, warm Christmas lighting, "
        "detailed textures"
    ),
    "descripcion_escena": (
        "A cosy, funny Christmas group picture of the members of a university research "
        "office. They pose in two rows in front of a decorated Christmas tree, wearing "
        "ugly Christmas sweaters, with fairy lights, a window with snow outside and a "
        "few laptops and coffee mugs as props."
    ),
    # Plantillas de los prompts (en inglés, que los modelos siguen mejor). Las llaves
    # {así} se rellenan solas; puedes reescribir el resto a tu gusto.
    "plantilla_cara": (
        "Image 1 is a square crop from a larger Christmas illustration. Replace ONLY the "
        "head (face and hair) of the character in the centre of image 1 with the person "
        "from the reference images ({refs}). The new head must have this person's own face, "
        "hairstyle, hair length and hair colour, even where they differ from the original "
        "character. Render it in exactly the same art style and lighting as the rest of "
        "image 1, at the same position and angle and roughly the same size, but with this "
        "person's own face shape and proportions (for example a long narrow face stays long "
        "and narrow). Leave the body, pose, clothing, hats and background untouched. The "
        "person must be clearly recognisable. Return the whole crop with identical framing "
        "and composition.{ficha}"
    ),
    "plantilla_avatar": (
        "Create a character portrait of the person in the reference photo{s} in this art "
        "style: {estilo}. Head and shoulders, facing the viewer, friendly smile, plain light "
        "background, centred, with the head filling about half of the frame. Preserve their "
        "identity: face shape, eyes, nose, mouth, skin tone, hairstyle and hair colour, "
        "facial hair and glasses exactly as in the photos.{ficha}{ref_estilo}"
    ),
    "plantilla_escena": (
        "{descripcion}\n\nArt style: {estilo}.\nThere are exactly {n} characters, well "
        "separated, all with their faces clearly visible in front or three-quarter view, "
        "heads of similar size, no overlapping heads and nothing covering the faces.\n"
        "Characters (any order):\n{personajes}"
    ),
}


def precio_imagen(modelo: str, tamano: str) -> float:
    """Precio de una imagen de salida, en USD."""
    p = PRECIOS[modelo]
    return p["tokens_imagen"][tamano] * p["imagen_salida"] / 1e6


def estimar_coste(modelo: str, tamano: str, n_imagenes_entrada: int) -> float:
    """Coste estimado (algo pesimista) de una llamada, en USD."""
    p = PRECIOS[modelo]
    entrada = n_imagenes_entrada * TOKENS_POR_IMAGEN_ENTRADA + TOKENS_PROMPT
    return (
        precio_imagen(modelo, tamano)
        + entrada * p["entrada"] / 1e6
        + TOKENS_PENSAMIENTO * p["texto_salida"] / 1e6
    )


def coste_desde_uso(modelo: str, tamano: str, uso: dict, con_imagen: bool = True) -> float:
    """Coste real a partir del recuento de tokens que devuelve la API."""
    p = PRECIOS[modelo]
    por_modalidad = {
        m.get("modality"): m.get("tokens") or 0
        for m in (uso.get("output_tokens_by_modality") or [])
    }
    tokens_imagen = por_modalidad.get("image") or (p["tokens_imagen"][tamano] if con_imagen else 0)
    # La API a veces cuenta más tokens de salida de los que desglosa por modalidad (en la
    # primera prueba real: 1473 de salida, 1120 de imagen y nada más). Lo que sobra se cobra
    # aquí a precio de texto.
    tokens_texto = max(por_modalidad.get("text", 0), (uso.get("total_output_tokens") or 0) - tokens_imagen)
    tokens_texto += uso.get("total_thought_tokens") or 0
    tokens_entrada = uso.get("total_input_tokens") or 0
    return (
        tokens_entrada * p["entrada"]
        + tokens_imagen * p["imagen_salida"]
        + tokens_texto * p["texto_salida"]
    ) / 1e6


@dataclass(frozen=True)
class Rutas:
    """Carpetas de datos de un proyecto (el real o el de demo)."""

    raiz: Path

    @property
    def personas(self) -> Path:
        return self.raiz / "personas"

    @property
    def avatares(self) -> Path:
        return self.raiz / "avatares"

    @property
    def escenas(self) -> Path:
        return self.raiz / "escenas"

    @property
    def trabajo(self) -> Path:
        return self.raiz / "trabajo"

    @property
    def salida(self) -> Path:
        return self.raiz / "salida"

    @property
    def versiones(self) -> Path:
        """Todas las versiones de avatares, caras y postales: nunca se borra nada."""
        return self.raiz / "versiones"

    @property
    def cache(self) -> Path:
        return self.trabajo / "cache"

    @property
    def gastos(self) -> Path:
        return self.trabajo / "gastos.jsonl"

    @property
    def proyecto(self) -> Path:
        return self.raiz / "proyecto.json"

    @property
    def ajustes(self) -> Path:
        return self.raiz / "ajustes.json"

    def crear(self) -> None:
        for carpeta in (self.personas, self.avatares, self.escenas, self.trabajo, self.salida, self.cache, self.versiones):
            carpeta.mkdir(parents=True, exist_ok=True)


def cargar_ajustes(rutas: Rutas) -> dict:
    """Lee ajustes.json (lo crea con los valores por defecto si no existe)."""
    ajustes = dict(AJUSTES_POR_DEFECTO)
    if rutas.ajustes.exists():
        ajustes.update(json.loads(rutas.ajustes.read_text(encoding="utf-8")))
    else:
        guardar_ajustes(rutas, ajustes)
    return ajustes


def guardar_ajustes(rutas: Rutas, ajustes: dict) -> None:
    rutas.ajustes.write_text(json.dumps(ajustes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def leer_env(ruta: Path) -> dict[str, str]:
    """Parser mínimo de ficheros .env (CLAVE=valor, admite comillas y comentarios)."""
    valores: dict[str, str] = {}
    if not ruta.is_file():
        return valores
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        clave = clave.strip().removeprefix("export ").strip()
        valores[clave] = valor.strip().strip('"').strip("'")
    return valores


NOMBRES_CLAVE = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "API_KEY")


def clave_api(rutas: Rutas) -> str | None:
    """Busca la API key en el entorno y en el .env del proyecto (sin imprimirla nunca)."""
    for nombre in NOMBRES_CLAVE:
        if os.environ.get(nombre):
            return os.environ[nombre]
    for env in (rutas.raiz / ".env", RAIZ_PROYECTO / ".env"):
        valores = leer_env(env)
        for nombre in NOMBRES_CLAVE:
            if valores.get(nombre):
                return valores[nombre]
    return None
