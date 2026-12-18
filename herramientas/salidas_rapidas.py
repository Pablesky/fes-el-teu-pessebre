"""Copia las salidas finales a dos carpetas de acceso rápido en la raíz del proyecto (las crea si no están).

  postal_salida/    la postal de los elfos (PNG, JPG, versión para WhatsApp y hojas A3 y A4 para
                    imprimir y recortar) y el mosaico de avatares en castellano, catalán (_ca) e inglés (_en)
  pesebre_salidas/  la postal del pessebre, los recortables en PDF (A4 y fondo A3), el fondo, la hoja con
                    las figuritas, y cada figurita suelta: figuritas/ (fondo blanco) y figuritas_sin_fondo/ (PNG transparente)

Uso: .venv/bin/python herramientas/salidas_rapidas.py
Gratis. Solo copia lo que ha cambiado y nunca borra nada de estas carpetas.
"""

import filecmp
import shutil
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
SALIDA = PROYECTO / "salida"

ARCHIVOS = {
    "postal_salida": ["POSTAL_NAVIDAD_2026_GPI.png", "POSTAL_NAVIDAD_2026_GPI.jpg", "POSTAL_NAVIDAD_2026_GPI_whatsapp.jpg",
                      "mosaico_avatares.png", "mosaico_avatares_ca.png", "mosaico_avatares_en.png",
                      "POSTAL_NAVIDAD_2026_GPI_A3_8_postales.pdf", "POSTAL_NAVIDAD_2026_GPI_A4_4_postales.pdf"],
    "pesebre_salidas": ["POSTAL_PESSEBRE_2026_GPI.png", "POSTAL_PESSEBRE_2026_GPI.jpg", "POSTAL_PESSEBRE_2026_GPI_whatsapp.jpg",
                        "pessebre_retallable.pdf", "pessebre_fons_A3.pdf", "pessebre_figuritas.jpg", "pessebre_fondo.jpg"],
}
CARPETAS = {  # destino: carpeta de origen (se copian sus PNG)
    "pesebre_salidas/figuritas": PROYECTO / "pessebre" / "figuritas",
    "pesebre_salidas/figuritas_sin_fondo": PROYECTO / "pessebre" / "recortes",
}


def copiar(origen: Path, destino: Path) -> str:
    if not origen.exists():
        return "falta"
    if destino.exists() and filecmp.cmp(origen, destino, shallow=False):
        return "igual"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(origen, destino)
    return "copiado"


def main() -> None:
    cuenta = {"copiado": 0, "igual": 0, "falta": 0}
    for carpeta, nombres in ARCHIVOS.items():
        (PROYECTO / carpeta).mkdir(exist_ok=True)
        for nombre in nombres:
            estado = copiar(SALIDA / nombre, PROYECTO / carpeta / nombre)
            cuenta[estado] += 1
            if estado == "falta":
                print("no está en salida/:", nombre)
    for carpeta, origen in CARPETAS.items():
        for png in sorted(origen.glob("*.png")):
            cuenta[copiar(png, PROYECTO / carpeta / png.name)] += 1
    print(f"copiados {cuenta['copiado']} · ya estaban iguales {cuenta['igual']} · faltan {cuenta['falta']}")
    for carpeta in ARCHIVOS:
        archivos = [p for p in (PROYECTO / carpeta).rglob("*") if p.is_file()]
        print(f"{carpeta}/: {len(archivos)} archivos, {sum(p.stat().st_size for p in archivos) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
