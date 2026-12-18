"""Construcción de los prompts a partir de las plantillas de ajustes.json."""

from __future__ import annotations

from .ajustes import AJUSTES_POR_DEFECTO


class _Huecos(dict):
    """Deja vacíos los huecos {desconocidos} en vez de fallar."""

    def __missing__(self, clave: str) -> str:
        return ""


def _rellenar(ajustes: dict, nombre: str, **valores) -> str:
    plantilla = ajustes.get(nombre) or AJUSTES_POR_DEFECTO[nombre]
    try:
        return plantilla.format_map(_Huecos(valores)).strip()
    except (ValueError, IndexError) as e:
        raise ValueError(f"La plantilla '{nombre}' de ajustes.json está mal escrita: {e}") from e


def _ficha(ficha: str) -> str:
    ficha = ficha.strip()
    return f" Notes about this person: {ficha}" if ficha else ""


def referencias_cara(con_avatar: bool, n_fotos: int) -> str:
    """Explica al modelo qué es cada imagen de referencia (la 1 es el recorte)."""
    partes = []
    i = 2
    if con_avatar:
        partes.append(f"image {i} is their character design in the target art style")
        i += 1
    if n_fotos == 1:
        partes.append(f"image {i} is a real photo of them")
    elif n_fotos > 1:
        partes.append(f"images {i} to {i + n_fotos - 1} are real photos of them")
    return "; ".join(partes)


def prompt_cara(ajustes: dict, ficha: str, con_avatar: bool, n_fotos: int) -> str:
    return _rellenar(
        ajustes,
        "plantilla_cara",
        refs=referencias_cara(con_avatar, n_fotos),
        ficha=_ficha(ficha),
        estilo=ajustes.get("estilo", ""),
    )


def prompt_avatar(ajustes: dict, ficha: str, n_fotos: int, con_ref_estilo: bool) -> str:
    ref = (
        " The last image is another character from the same project: match its art style "
        "exactly, but not its face."
        if con_ref_estilo
        else ""
    )
    return _rellenar(
        ajustes,
        "plantilla_avatar",
        s="s" if n_fotos > 1 else "",
        estilo=ajustes.get("estilo", ""),
        ficha=_ficha(ficha),
        ref_estilo=ref,
    )


def prompt_escena(ajustes: dict, descripcion: str, fichas: list[str]) -> str:
    personajes = "\n".join(f"- {f.strip() or 'an adult'}" for f in fichas) or "- an adult"
    return _rellenar(
        ajustes,
        "plantilla_escena",
        descripcion=descripcion.strip(),
        estilo=ajustes.get("estilo", ""),
        n=max(1, len(fichas)),
        personajes=personajes,
    )
