# Fes el teu pessebre

Un pessebre de figuretes de fang amb les cares de la teva família o del teu grup, per fer-ne una postal de Nadal i unes figures retallables. Així va quedar el nostre, el del GPI:

![El pessebre del GPI, Nadal 2026](ejemplo_pessebre/gpi/postal.jpg)

## Com funciona

1. **Les figuretes.** Gemini (Nano Banana Pro) converteix una o dues fotos de cada persona en una figureta de fang. Hi ha 13 papers: Nen Jesús, Mare de Déu, Sant Josep, tres reines, àngel, dos pastors, bugadera, pescador, castanyera i caganer. Els que no feu servir no surten.
2. **La postal i els retallables.** El programa treu el fons de cada figureta, la col·loca al seu lloc del pessebre amb la mida i la llum que toquen, i prepara els PDF per imprimir. És gratuït i es fa al teu ordinador.

## 1. Les figuretes, de franc, al xat de Gemini

No cal cap API de pagament: obre [figuretes_amb_gemini.md](figuretes_amb_gemini.md), arrossega al xat de Gemini una o dues fotos de la persona, enganxa el text del seu paper i descarrega la figureta. Es pot fer des del mòbil. Desa-les amb el nom de cada persona (`Anna.png`, `Pau.jpg`…).

Si teniu l'API de pagament de Gemini, el programa també les fa tot sol, per uns 0,23 $ per persona.

## 2. La postal i els retallables

### Amb un agent (el més fàcil)

1. Descarrega el repositori (botó **Code → Download ZIP**, o `git clone`).
2. Obre'l amb Claude Code (o Codex, Cursor…).
3. Digues-li: «Vull fer el pessebre amb la meva família».

Et preguntarà qui fa cada paper, et donarà els textos per a Gemini amb els vostres noms, recollirà les figuretes que li arrosseguis i farà la postal i els retallables. Si teniu l'API de pagament, pot fer ell les figuretes, avisant abans de gastar. Segueix [AGENTS.md](AGENTS.md).

### A mà

Les ordres, des de la carpeta del repositori. A Windows, `.venv\Scripts\python` en lloc de `.venv/bin/python`.

1. Instal·la [uv](https://docs.astral.sh/uv/) i després: `uv venv .venv --python 3.12` i `uv pip install --python .venv -r requirements.txt`.
2. `.venv/bin/python herramientas/pessebre.py preparar`
3. A `trabajo/pessebre/reparto.json`, escriu a `persona` el nom de qui fa cada paper (el mateix que el de la seva figureta) i canvia els `textos` dels retallables.
4. Les figuretes, a `pessebre/figuritas/<Nom>.png` (o `.jpg`):
   - Del xat de Gemini: desa-les aquí. `.venv/bin/python herramientas/pessebre.py prompts` et dona els textos amb els vostres noms.
   - Amb l'API de pagament: posa la clau en un fitxer `.env` (`API_KEY=...`) i 2-4 fotos de cada persona a `personas/<Nom>/`, executa `.venv/bin/python herramientas/pessebre.py figuritas 2 1`, mira `trabajo/pessebre/figuritas_hoja_*.jpg` i tria: `.venv/bin/python herramientas/pessebre.py elegir_figuritas '{"Anna": 3, "Pau": 1}'`.
5. `.venv/bin/python herramientas/montaje_pessebre.py recortar` (la primera vegada descarrega el model de retall, de gairebé 1 GB).
6. `.venv/bin/python herramientas/montaje_pessebre.py componer` i mira `trabajo/pessebre/postal_montaje_vista.jpg`. Si una figura queda massa gran, massa petita o mal posada, retoca el seu paper a `trabajo/pessebre/montaje.json` (`x`, `y`, `escala`, `espejo`, `luz`) i torna a compondre.
7. `.venv/bin/python herramientas/felicitacion.py pessebre "Bon Nadal 2026" "de la família ..." ca`: la postal queda a `salida/postal_final_pessebre_ca.png`.
8. `.venv/bin/python herramientas/montaje_pessebre.py hojas`: els retallables a `salida/pessebre_retallable.pdf` i el fons en A3 a `salida/pessebre_fons_A3.pdf`. Imprimeix-los al 100 %, millor en cartolina.

## El del GPI, d'exemple

A `ejemplo_pessebre/gpi/` hi ha les nostres 13 figuretes, com vam omplir el repartiment (amb descripcions fetes a mida per a cadascú) i un full de retallables.

![Les figuretes del GPI](ejemplo_pessebre/gpi/figuritas.jpg)

## Fotos i diners

- Les fotos només van a Google, per fer les figuretes. Al xat de Gemini, un xat temporal evita que es facin servir per millorar Gemini; amb l'API de pagament, Google no les fa servir.
- Res del que és vostre (fotos, figuretes, postals, la clau) no entra a git: el `.gitignore` ho deixa fora.
- Amb l'API de pagament, el programa no llança cap tanda que passi del límit d'`ajustes.json` (`presupuesto_usd`, 10 $ per defecte).

## Més

- [docs/proyecto.md](docs/proyecto.md): el projecte complet del GPI (en castellà), amb l'editor de cares de la postal dels elfs i la resta d'eines.
- Tests: `.venv/bin/python -m pytest -q`.
