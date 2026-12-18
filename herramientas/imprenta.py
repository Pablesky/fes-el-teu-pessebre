"""Hojas A3 y A4 con la postal de los elfos repetida, para imprimir en cartulina a una cara y recortar.

Uso: .venv/bin/python herramientas/imprenta.py   (gratis: no llama a la API)

  salida/POSTAL_NAVIDAD_2026_GPI_A3_8_postales.pdf   8 por hoja, de 12,7 x 10 cm (22 copias = 3 hojas)
  salida/POSTAL_NAVIDAD_2026_GPI_A4_4_postales.pdf   4 por hoja, de 12,4 x 9,8 cm (22 copias = 6 hojas)

Las postales van pegadas para aprovechar la hoja: cada corte separa dos. Una fila sí y otra no va boca abajo,
así en cada corte se toca franja verde con franja verde, o techo con techo, y no se nota si se va un poco.
Hay marcas de corte en el margen y crucecitas en las esquinas de dentro. Cada tanda se guarda en versiones/imprenta/.
"""

import io
import shutil
import sys
import zlib
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageCms

PROYECTO = Path(__file__).resolve().parent.parent
POSTAL = "POSTAL_NAVIDAD_2026_GPI"
HOJAS = {  # nombre: (ancho y alto de la hoja en mm, columnas, filas, margen mínimo en mm)
    "A3_8_postales": ((297, 420), 2, 4, 9),
    "A4_4_postales": ((297, 210), 2, 2, 7),
}
PPP = 600  # resolución de la postal ya colocada: de sobra, y la impresora no se atraganta
PT = 72 / 25.4  # puntos por milímetro


# Trozos de dibujo para el PDF. Todo en mm, desde la esquina de abajo a la izquierda de la hoja.

def num(*valores: float) -> bytes:
    return b" ".join(b"%.4f" % (v * PT) for v in valores)


def poner(x: float, y: float, ancho: float, alto: float, girada: bool) -> bytes:
    """Coloca la postal con la esquina de abajo a la izquierda en (x, y); girada = boca abajo."""
    matriz = (-ancho, 0, 0, -alto, x + ancho, y + alto) if girada else (ancho, 0, 0, alto, x, y)
    return b"q %s cm /Postal Do Q" % num(*matriz)


def linea(x1: float, y1: float, x2: float, y2: float, color: tuple = (0, 0, 0)) -> bytes:
    rgb = b" ".join(b"%.3f" % (c / 255) for c in color)
    return b"q %s w %s RG %s m %s l S Q" % (num(0.18), rgb, num(x1, y1), num(x2, y2))


def texto_vertical(x: float, y: float, cuerpo: float, texto: str) -> bytes:
    seguro = texto.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return b"BT /F1 %.1f Tf 0.45 g 0 1 -1 0 %s Tm (%s) Tj ET" % (cuerpo, num(x, y), seguro)


def colocar(tam: tuple[float, float], columnas: int, filas: int, margen: float, proporcion: float):
    """La postal más grande que cabe: devuelve su ancho, su alto y las líneas de corte verticales y horizontales."""
    ancho = min((tam[0] - 2 * margen) / columnas, (tam[1] - 2 * margen) / filas * proporcion)
    alto = ancho / proporcion
    x0, y0 = (tam[0] - columnas * ancho) / 2, (tam[1] - filas * alto) / 2
    return ancho, alto, [x0 + i * ancho for i in range(columnas + 1)], [y0 + j * alto for j in range(filas + 1)]


def dibujo(tam: tuple[float, float], columnas: int, filas: int, margen: float, proporcion: float) -> bytes:
    ancho, alto, xs, ys = colocar(tam, columnas, filas, margen, proporcion)
    trozos = [poner(x, y, ancho, alto, girada=(filas - 1 - j) % 2 == 1) for j, y in enumerate(ys[:-1]) for x in xs[:-1]]
    # Guías de dentro: trocitos claros sobre cada línea de corte interior, en los cruces
    claro, brazo = (225, 214, 188), 3
    for x in xs[1:-1]:
        trozos += [linea(x, max(y - brazo, ys[0]), x, min(y + brazo, ys[-1]), claro) for y in ys]
    for y in ys[1:-1]:
        trozos += [linea(max(x - brazo, xs[0]), y, min(x + brazo, xs[-1]), y, claro) for x in xs]
    # Marcas de corte en el margen blanco
    for y in ys:
        trozos += [linea(xs[0] - 11, y, xs[0] - 2, y), linea(xs[-1] + 2, y, xs[-1] + 11, y)]
    for x in xs:
        trozos += [linea(x, 3, x, ys[0] - 1), linea(x, ys[-1] + 1, x, tam[1] - 3)]
    trozos.append(texto_vertical(xs[0] - 13, ys[0] + 4, 6.5, "Imprimeix a mida real (100 %), en cartolina. Talla de marca a marca."))
    return b"\n".join(trozos)


def escribir_pdf(postal: Image.Image, tam: tuple[float, float], contenido: bytes, destino: Path) -> None:
    """PDF de una hoja: la postal va una sola vez dentro (en sRGB) y se dibuja repetida."""
    jpg = io.BytesIO()
    postal.save(jpg, "JPEG", quality=95, subsampling=0)
    perfil = zlib.compress(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    flujo = lambda dic, datos: b"<< %s /Length %d >>\nstream\n%s\nendstream" % (dic, len(datos), datos)  # noqa: E731
    objetos = [
        # PrintScaling None: el visor propone imprimir al 100 %, sin ajustar a la página
        b"<< /Type /Catalog /Pages 2 0 R /ViewerPreferences << /PrintScaling /None >> >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [%s] /Contents 4 0 R "
        b"/Resources << /XObject << /Postal 5 0 R >> /Font << /F1 7 0 R >> >> >>" % num(0, 0, *tam),
        flujo(b"", contenido),
        flujo(b"/Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace [/ICCBased 6 0 R] "
              b"/BitsPerComponent 8 /Filter /DCTDecode" % postal.size, jpg.getvalue()),
        flujo(b"/N 3 /Alternate /DeviceRGB /Filter /FlateDecode", perfil),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    salida = bytearray(b"%PDF-1.6\n%\xe2\xe3\xcf\xd3\n")
    posiciones = []
    for i, cuerpo in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n%s\nendobj\n" % (i, cuerpo)
    tabla = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, tabla)
    destino.write_bytes(bytes(salida))


def main() -> None:
    original = Image.open(PROYECTO / "salida" / f"{POSTAL}.png").convert("RGB")
    proporcion = original.width / original.height
    version = PROYECTO / "versiones" / "imprenta" / f"{datetime.now():%Y%m%d-%H%M%S}"
    version.mkdir(parents=True, exist_ok=True)
    for nombre, (tam, columnas, filas, margen) in HOJAS.items():
        ancho, alto, _, _ = colocar(tam, columnas, filas, margen, proporcion)
        px = round(ancho / 25.4 * PPP)
        postal = original.resize((px, round(px / proporcion)), Image.LANCZOS)
        pdf = version / f"{POSTAL}_{nombre}.pdf"
        escribir_pdf(postal, tam, dibujo(tam, columnas, filas, margen, proporcion), pdf)
        shutil.copyfile(pdf, PROYECTO / "salida" / pdf.name)
        print(f"salida/{pdf.name}: {columnas * filas} postales de {ancho / 10:.1f} x {alto / 10:.1f} cm, "
              f"{pdf.stat().st_size / 1e6:.1f} MB")
    print("versión en", version.relative_to(PROYECTO))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(__doc__)
    main()
