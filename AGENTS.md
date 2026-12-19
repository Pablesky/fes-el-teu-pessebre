# For agents (Claude Code, Codex, Cursor…)

This repo turns a family or a group into clay figurines of a Catalan nativity scene (pessebre): a Christmas card and cut-out figures to print. When someone wants to make theirs, guide them step by step, in their own language (usually Catalan or Spanish), without assuming they can code. You run the commands.

## Rules

- **Money.** Only `pessebre.py figuritas` and `pessebre.py fondo` spend money (paid Gemini API). Before running them, say how many images and how much it costs, and wait for a yes: `figuritas 2 1` makes 3 candidates per person, about $0.23 per person. Without a paid API, the figurines are made in the Gemini chat (step 4). Everything else is free.
- **The API key.** The person puts it in `.env` (`API_KEY=...`). Don't ask for it in the chat, don't read `.env` and don't copy it anywhere. To check it without spending: `.venv/bin/python -m postal comprobar`.
- **Photos and figurines are private.** Don't send them anywhere (only to Gemini, when generating) and don't commit or push: `.gitignore` already leaves out `personas/`, `pessebre/`, `trabajo/`, `salida/` and `versiones/`.
- **Don't delete anything** in `trabajo/`, `versiones/` or `salida/`: the tools keep every version with its date.
- **Look before you show.** Open every image you produce (figurines, cut-outs, card) and check faces, edges and positions before handing it over.
- **Don't generate another background:** positions and perspective are measured on the one in `ejemplo_pessebre/`.

## Steps

From the repo root. On Windows, use `.venv\Scripts\python` instead of `.venv/bin/python`. Folder, file and command names are in Spanish.

1. **Environment**, once: with [uv](https://docs.astral.sh/uv/), `uv venv .venv --python 3.12` and `uv pip install --python .venv -r requirements.txt`.
2. `.venv/bin/python herramientas/pessebre.py preparar`: creates the folders and copies the example cast, layout and background. It never overwrites anything.
3. **Cast.** Show them the roles in `trabajo/pessebre/reparto.json` and ask who plays each one. Write each name in `persona`: it is also the name of their files, so no spaces or slashes. Empty roles don't appear. Adapt `descripcion` (the prompt, in English) to whoever plays the role: `King` instead of `Queen` for a man, `as a child` for a child (and lower their `alto_mm`, e.g. to 80). Put their family or group name in `textos`, which is printed on the cut-out sheets.
4. **Figurines**, depending on whether they have a paid API:
   - **No API: the Gemini chat.** `.venv/bin/python herramientas/pessebre.py prompts` writes one text per person to `trabajo/pessebre/prompts.md`. For each person, give them their text and explain: new chat at gemini.google.com or in the app, drag in 1 or 2 photos of the person, paste the text, send, and download the one they like best. When they hand it to you (dragging it into the chat or telling you where it is), copy it to `pessebre/figuritas/<Name>.png` (or `.jpg`) and look at it: one single figure, whole, on a light background.
   - **With API.** Have them put the key in `.env`, and check it. Ask for 2-4 photos of each person and save them in `personas/<Name>/`. If they mention features (hair, glasses, beard), write them in English on one line in `personas/<Name>/ficha.txt`. State the cost, wait for the yes and run `pessebre.py figuritas 2 1`. Show them `trabajo/pessebre/figuritas_hoja_*.jpg` and record their choice with `pessebre.py elegir_figuritas '{"Name": 3, ...}'`. If none looks like them, `pessebre.py figuritas 0 2 Name` makes 2 more with Pro (about $0.27).
5. `.venv/bin/python herramientas/montaje_pessebre.py recortar` and look at `trabajo/pessebre/recortes_control.jpg`: each figure without its background, nothing missing or extra. The first run downloads the BiRefNet cut-out model (almost 1 GB). If the Gemini watermark sneaks in, crop that corner off the figurine and run it again.
6. `.venv/bin/python herramientas/montaje_pessebre.py componer` and look at `trabajo/pessebre/postal_montaje_vista.jpg`. To move or resize a figure, edit its role in `trabajo/pessebre/montaje.json` (`x`, `y`: the foot of the base, in pixels of the 5056 × 3392 background; `escala`; `espejo` to mirror it; `luz` for brightness) and compose again.
7. `.venv/bin/python herramientas/felicitacion.py pessebre "Bon Nadal 2026" "de la família ..." ca`: adds the greeting strip. The final card is `salida/postal_final_pessebre_ca.png` (and `.jpg`).
8. `.venv/bin/python herramientas/montaje_pessebre.py hojas`: the cut-outs in `salida/pessebre_retallable.pdf` and the background in A3 in `salida/pessebre_fons_A3.pdf`. Print at 100 %.

## More or fewer people

- **Fewer than 13:** leave the spare roles empty.
- **More:** copy a role in `reparto.json` under a new key (e.g. `pastor_3`), give it a spot in `montaje.json` (in `figuras`, on the ground of the background, and in a row of `hojas`) and compose to check.

## References

- `figuretes_amb_gemini.md`: the Gemini chat guide for people (in Catalan), one text per role.
- `ejemplo_pessebre/gpi/`: the GPI's own, made with this repo (their cast with personalised descriptions, the figurines and the card).
- `docs/proyecto.md`: the full project, in Spanish (the face editor used for the elves card and the other tools).
- Tests: `.venv/bin/python -m pytest -q`.
