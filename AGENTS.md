# Para agentes (Claude Code, Codex, Cursor…)

Este repo hace un pessebre de figuritas de barro con las caras de una familia o un grupo: una postal de Navidad y figuras recortables para imprimir. Cuando alguien quiera hacer el suyo, guíale paso a paso, en su idioma y sin dar por hecho que sabe programar. Los comandos los lanzas tú.

## Reglas

- **Dinero.** Solo gastan `pessebre.py figuritas` y `pessebre.py fondo`, que usan la API de pago de Gemini. Antes de lanzarlos di cuántas imágenes y cuánto cuesta, y espera un sí: `figuritas 2 1` son 3 candidatas por persona, unos 0,23 $ por persona. Si no tiene API de pago, las figuritas se hacen en el chat de Gemini (paso 4). Todo lo demás es gratis.
- **La clave.** La pone la persona en `.env` (`API_KEY=...`). No se la pidas por el chat, no leas `.env` y no la copies a ningún sitio. Para comprobarla sin gastar: `.venv/bin/python -m postal comprobar`.
- **Fotos y figuritas son privadas.** No las mandes a ningún sitio (solo a Gemini, al generar) y no hagas commit ni push: el `.gitignore` ya deja fuera `personas/`, `pessebre/`, `trabajo/`, `salida/` y `versiones/`.
- **No borres nada** de `trabajo/`, `versiones/` ni `salida/`: el programa guarda cada versión con fecha.
- **Mira antes de enseñar.** Abre cada imagen que salga (figuritas, recortes, postal) y comprueba caras, bordes y posiciones antes de dársela.
- **No generes otro fondo:** las posiciones y la perspectiva están medidas en el de `ejemplo_pessebre/`.

## Pasos

Desde la raíz del repo. En Windows, `.venv\Scripts\python` en vez de `.venv/bin/python`.

1. **Entorno**, una vez: con [uv](https://docs.astral.sh/uv/), `uv venv .venv --python 3.12` y `uv pip install --python .venv -r requirements.txt`.
2. `.venv/bin/python herramientas/pessebre.py preparar`: crea las carpetas y copia el reparto, el montaje y el fondo de ejemplo. No sobrescribe nada.
3. **Reparto.** Enséñale los papeles de `trabajo/pessebre/reparto.json` y pregunta quién hace cada uno. Escribe cada nombre en `persona`: es también el nombre de sus ficheros, así que sin espacios ni barras. Los papeles vacíos no salen. Adapta la `descripcion` (es el prompt, en inglés) a quien lo hace: `King` en vez de `Queen` si es un hombre, `as a child` si es un niño (y baja su `alto_mm`, por ejemplo a 80). Pon su familia o grupo en `textos`.
4. **Figuritas**, según tenga o no API de pago:
   - **Sin API, en el chat de Gemini.** `.venv/bin/python herramientas/pessebre.py prompts` deja un texto por persona en `trabajo/pessebre/prompts.md`. Para cada persona, dale su texto y explícale: chat nuevo en gemini.google.com o en la app, arrastrar 1 o 2 fotos suyas, pegar el texto, enviar y descargar la que más le guste. Cuando te la pase, arrastrándola al chat o diciéndote dónde está, cópiala a `pessebre/figuritas/<Nombre>.png` (o `.jpg`) y mírala: una sola figura, entera, sobre fondo claro.
   - **Con API.** Que ponga la clave en `.env` y compruébala. Pídele 2-4 fotos de cada persona y guárdalas en `personas/<Nombre>/`. Si te cuenta rasgos (pelo, gafas, barba), escríbelos en inglés y en una línea en `personas/<Nombre>/ficha.txt`. Di el coste, espera el sí y lanza `pessebre.py figuritas 2 1`. Enséñale `trabajo/pessebre/figuritas_hoja_*.jpg` y apunta su elección con `pessebre.py elegir_figuritas '{"Nombre": 3, ...}'`. Si ninguna se parece, `pessebre.py figuritas 0 2 Nombre` hace 2 más con Pro (unos 0,27 $).
5. `.venv/bin/python herramientas/montaje_pessebre.py recortar` y mira `trabajo/pessebre/recortes_control.jpg`: cada figura sin fondo, sin trozos de más ni de menos. La primera vez descarga el modelo de recorte BiRefNet (casi 1 GB). Si se cuela la marca de agua de Gemini, recorta esa esquina de la figurita y repite.
6. `.venv/bin/python herramientas/montaje_pessebre.py componer` y mira `trabajo/pessebre/postal_montaje_vista.jpg`. Para mover o cambiar de tamaño una figura, edita su papel en `trabajo/pessebre/montaje.json` (`x`, `y`: el pie de la peana, en píxeles del fondo de 5056 × 3392; `escala`; `espejo`; `luz`) y vuelve a componer.
7. `.venv/bin/python herramientas/felicitacion.py pessebre "Bon Nadal 2026" "de la família ..." ca`: añade la franja con el texto. La postal final es `salida/postal_final_pessebre_ca.png` (y `.jpg`).
8. `.venv/bin/python herramientas/montaje_pessebre.py hojas`: los recortables en `salida/pessebre_retallable.pdf` y el fondo en A3 en `salida/pessebre_fons_A3.pdf`. Se imprimen al 100 %.

## Más o menos gente

- **Menos de 13:** deja vacíos los papeles que sobran.
- **Más:** copia un papel en `reparto.json` con otra clave (por ejemplo `pastor_3`), dale sitio en `montaje.json` (en `figuras`, sobre el suelo del fondo, y en una fila de `hojas`) y compón para comprobarlo.

## Referencias

- `figuritas_con_gemini.md`: la guía del chat de Gemini, con un texto por papel.
- `ejemplo_pessebre/gpi/`: el del GPI, hecho con este repo (su reparto con descripciones a medida, las figuritas y la postal).
- `docs/proyecto.md`: el proyecto completo (el editor de caras de la postal de los elfos y el resto de herramientas).
- Tests: `.venv/bin/python -m pytest -q`.
