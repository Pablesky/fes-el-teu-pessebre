# Fes el teu pessebre

Un pessebre de figuritas de barro con las caras de tu familia o de tu grupo, para hacer una postal de Navidad y unas figuras recortables. Así quedó el nuestro, el del GPI:

![El pessebre del GPI, Nadal 2026](ejemplo_pessebre/gpi/postal.jpg)

## Cómo funciona

1. **Las figuritas.** Gemini (Nano Banana Pro) convierte una o dos fotos de cada persona en una figurita de barro. Hay 13 papeles: Nen Jesús, Mare de Déu, Sant Josep, tres reines, àngel, dos pastors, bugadera, pescador, castanyera y caganer. Los que no uséis no salen.
2. **La postal y los recortables.** El programa quita el fondo a cada figurita, la coloca en su sitio del pessebre con su tamaño y su luz, y prepara los PDF para imprimir. Es gratis y se hace en tu ordenador.

## 1. Las figuritas, gratis, en el chat de Gemini

No hace falta API de pago: abre [figuritas_con_gemini.md](figuritas_con_gemini.md), arrastra al chat de Gemini 1 o 2 fotos de la persona, pega el texto de su papel y descarga la figurita. Se puede hacer desde el móvil. Guárdalas con el nombre de cada persona (`Anna.png`, `Pau.jpg`…).

Si tenéis API de pago de Gemini, el programa también las hace solo, a unos 0,23 $ por persona.

## 2. La postal y los recortables

### Con un agente (lo más fácil)

1. Descarga el repo (botón **Code → Download ZIP**, o `git clone`).
2. Ábrelo con Claude Code (o Codex, Cursor…).
3. Dile: «Quiero hacer el pessebre con mi familia».

Te preguntará quién hace cada papel, te dará los textos para Gemini con vuestros nombres, recogerá las figuritas que le arrastres y hará la postal y los recortables. Si tenéis API de pago, puede hacer él las figuritas, avisando antes de gastar. Sigue [AGENTS.md](AGENTS.md).

### A mano

Los comandos, desde la carpeta del repo. En Windows, `.venv\Scripts\python` en vez de `.venv/bin/python`.

1. Instala [uv](https://docs.astral.sh/uv/) y luego: `uv venv .venv --python 3.12` y `uv pip install --python .venv -r requirements.txt`.
2. `.venv/bin/python herramientas/pessebre.py preparar`
3. En `trabajo/pessebre/reparto.json`, escribe en `persona` el nombre de quien hace cada papel (el mismo que el de su figurita) y cambia los `textos` de los recortables.
4. Las figuritas, en `pessebre/figuritas/<Nombre>.png` (o `.jpg`):
   - Del chat de Gemini: guárdalas ahí. `.venv/bin/python herramientas/pessebre.py prompts` te da los textos con vuestros nombres.
   - Con API de pago: pon la clave en un fichero `.env` (`API_KEY=...`) y 2-4 fotos de cada persona en `personas/<Nombre>/`, lanza `.venv/bin/python herramientas/pessebre.py figuritas 2 1`, mira `trabajo/pessebre/figuritas_hoja_*.jpg` y elige: `.venv/bin/python herramientas/pessebre.py elegir_figuritas '{"Anna": 3, "Pau": 1}'`.
5. `.venv/bin/python herramientas/montaje_pessebre.py recortar` (la primera vez descarga el modelo de recorte, de casi 1 GB).
6. `.venv/bin/python herramientas/montaje_pessebre.py componer` y mira `trabajo/pessebre/postal_montaje_vista.jpg`. Si una figura queda grande, pequeña o mal puesta, retoca su papel en `trabajo/pessebre/montaje.json` (`x`, `y`, `escala`, `espejo`, `luz`) y vuelve a componer.
7. `.venv/bin/python herramientas/felicitacion.py pessebre "Bon Nadal 2026" "de la família ..." ca`: la postal queda en `salida/postal_final_pessebre_ca.png`.
8. `.venv/bin/python herramientas/montaje_pessebre.py hojas`: los recortables en `salida/pessebre_retallable.pdf` y el fondo en A3 en `salida/pessebre_fons_A3.pdf`. Imprímelos al 100 %, mejor en cartulina.

## El del GPI, de ejemplo

En `ejemplo_pessebre/gpi/` están nuestras 13 figuritas, cómo rellenamos el reparto (con descripciones a medida de cada uno) y una hoja de recortables.

![Las figuritas del GPI](ejemplo_pessebre/gpi/figuritas.jpg)

## Fotos y dinero

- Las fotos solo van a Google, para hacer las figuritas. En el chat de Gemini, un chat temporal evita que se usen para mejorar Gemini; con la API de pago, Google no las usa.
- Nada vuestro (fotos, figuritas, postales, la clave) entra en git: lo deja fuera el `.gitignore`.
- Con API de pago, el programa no lanza una tanda que pase del tope de `ajustes.json` (`presupuesto_usd`, 10 $ de entrada).

## Más

- [docs/proyecto.md](docs/proyecto.md): el proyecto completo del GPI, con el editor de caras de la postal de los elfos y el resto de herramientas.
- Tests: `.venv/bin/python -m pytest -q`.
