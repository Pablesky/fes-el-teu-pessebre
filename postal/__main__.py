"""Línea de órdenes: python -m postal {servir,demo,comprobar}."""

from __future__ import annotations

import argparse
import threading
import webbrowser
from pathlib import Path

from .ajustes import PRECIOS, RAIZ_PROYECTO, Rutas, clave_api


def _arrancar(raiz: Path, modo: str, puerto: int, abrir: bool) -> None:
    import uvicorn

    from .servidor import crear_app

    app = crear_app(raiz, modo)
    direccion = f"http://127.0.0.1:{puerto}"
    aviso = "REAL: cada generación cuesta dinero" if modo == "real" else "SIMULADO: no gasta nada"
    print(f"\n  Postal de Navidad -> {direccion}\n  Datos en: {raiz}\n  Modo {aviso}\n")
    if abrir:
        threading.Timer(1.0, lambda: webbrowser.open(direccion)).start()
    uvicorn.run(app, host="127.0.0.1", port=puerto, log_level="warning")


def _comprobar() -> int:
    """Comprueba la API key consultando los modelos (no genera nada, así que no cuesta)."""
    clave = clave_api(Rutas(RAIZ_PROYECTO))
    if not clave:
        print("No encuentro la API key: pon API_KEY=... en el fichero .env del proyecto.")
        return 1
    from google import genai

    cliente = genai.Client(api_key=clave)
    fallos = 0
    for modelo in PRECIOS:
        try:
            info = cliente.models.get(model=modelo)
            print(f"  OK     {modelo} ({info.display_name})")
        except Exception as e:
            fallos += 1
            print(f"  FALLO  {modelo}: {str(e).replace(clave, '***')[:200]}")
    return 1 if fallos else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m postal", description="Editor de la postal de Navidad")
    ordenes = parser.add_subparsers(dest="orden", required=True)

    servir = ordenes.add_parser("servir", help="Arranca el editor con tus datos")
    servir.add_argument("--raiz", type=Path, default=RAIZ_PROYECTO, help="Carpeta del proyecto (por defecto, esta)")
    servir.add_argument("--modo", choices=["simulado", "real"], default="simulado")
    servir.add_argument("--puerto", type=int, default=8765)
    servir.add_argument("--abrir", action="store_true", help="Abre el navegador")

    demo = ordenes.add_parser("demo", help="Crea datos inventados en ./demo y arranca en modo simulado")
    demo.add_argument("--puerto", type=int, default=8765)
    demo.add_argument("--abrir", action="store_true")
    demo.add_argument("--rehacer", action="store_true", help="Borra ./demo y lo crea de nuevo")

    ordenes.add_parser("comprobar", help="Comprueba la API key sin gastar nada")

    args = parser.parse_args(argv)
    if args.orden == "comprobar":
        return _comprobar()
    if args.orden == "demo":
        from .demo import crear_demo

        raiz = RAIZ_PROYECTO / "demo"
        crear_demo(raiz, rehacer=args.rehacer)
        _arrancar(raiz, "simulado", args.puerto, args.abrir)
        return 0
    _arrancar(args.raiz.resolve(), args.modo, args.puerto, args.abrir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
