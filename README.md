# Postal de Navidad 2026

Editor local para meter, de una en una, las caras del despacho en una escena navideña generada con IA (Gemini / Nano Banana).

## Arrancar

Demo con 12 personas inventadas, en modo simulado (no llama a ninguna API ni gasta nada):

```bash
.venv/bin/python -m postal demo --abrir
```

Con vuestros datos (por defecto también en simulado):

```bash
.venv/bin/python -m postal servir --abrir
```

En modo real (cada generación cuesta dinero; lee la API key de `API_KEY` en `.env`):

```bash
.venv/bin/python -m postal servir --modo real --abrir
```

Comprobar la clave sin gastar (solo consulta los modelos):

```bash
.venv/bin/python -m postal comprobar
```

Todo se abre en http://127.0.0.1:8765. Si hay que rehacer el entorno:

```bash
uv venv .venv --python 3.12 && uv pip install --python .venv -r requirements.txt
```

## Preparar los datos

```
personas/
  Lucía/
    frente.jpg
    sonriendo.jpg
    ficha.txt     ← una línea: "pelo rizado castaño, gafas redondas, barba corta"
  Javi/
    ...
```

- El nombre de la carpeta es el que verás en el editor.
- 2-4 fotos por persona: una de frente con buena luz, otra sonriendo, con gafas si las lleva habitualmente. Valen `.jpg`, `.png`, `.webp` y `.heic`.
- `ficha.txt` es opcional, pero ayuda: se mete en los prompts para que los figurantes de la escena ya se parezcan y para reforzar el parecido.

## Flujo de trabajo

1. **Escena**: ajusta el estilo y la descripción, genera 2 escenas (por defecto con Nano Banana Pro a 4K) y quédate con una. También puedes subir una tuya.
2. **Avatares**: un avatar por persona en el estilo final. En cuanto apruebes el primero, elígelo en «Copiar el estilo del avatar de» para que los demás salgan iguales.
3. **Caras**: elige a la persona, arrastra un recuadro sobre la cabeza del figurante (con el pelo) y dale a «Generar». Si el figurante está boca abajo o tumbado, indícalo en «Cabeza»: el recorte se gira para que al modelo le llegue la cabeza derecha y luego se deshace el giro. Elige un candidato, ajusta el tamaño de la máscara y el difuminado y acepta. Deja marcada «Incluir pelo largo» para que entre todo lo que el modelo dibuje pegado a la cabeza (una melena o una cabeza más grande que la del figurante). Cada cara es una capa: puedes rehacerla, ocultarla o cambiar el orden, y cada escena guarda sus propias caras. Si alguna cara se resiste, usa «2 más con Pro».
4. **Exportar postal**: deja la última en `salida/postal_<escena>.png` (y `.jpg`) y guarda una versión con fecha en `versiones/postales/`.

## Versiones: nunca se pierde nada

Cada vez que algo cambia se guarda una copia con fecha, aunque se sustituya después:

| Carpeta | Qué guarda |
|---|---|
| `versiones/avatares/<persona>/` | Cada avatar aceptado |
| `versiones/caras/<escena>/<persona>/` | Cada cara aceptada en cada escena: el parche y un `.json` con sus parámetros, para poder recuperarla |
| `versiones/postales/<escena>/` | Cada exportación (PNG y JPG) |
| `versiones/mosaicos/` | Cada mosaico de avatares |
| `versiones/imprenta/` | Cada tanda de hojas para imprimir |
| `versiones/pessebre/` | Figuritas y fondo elegidos, recortes sin fondo y cada tanda de recortables (PNG y PDF) |
| `versiones/postales/pessebre/` | Cada montaje de la postal del pessebre, con su `montaje.json` |

Las imágenes candidatas que devuelve el modelo también se quedan en `trabajo/caras/`, `trabajo/avatares/` y `trabajo/escenas/`, con un `meta.json` por trabajo.

## Herramientas para hacer muchas caras a la vez

Lo que se hizo para las tres postales de elfos está en `herramientas/` (scripts) y `trabajo/lote/` (datos):

| Fichero | Para qué |
|---|---|
| `detectar_cabezas.py` | Localiza las cabezas de cada escena con un modelo de texto de Gemini (céntimos). Deja el resultado en `trabajo/lote/cabezas.json` |
| `trabajo/lote/reparto.json` | Qué elfo es cada persona en cada escena |
| `generar_caras.py <escena> <n_nb21> <n_pro>` | Genera candidatos para todos los elfos de una escena, en paralelo (de pago) |
| `hoja_caras.py <escena>` | Hojas para comparar candidatos ya pegados |
| `aceptar_caras.py <escena> '{"Laia": 2, ...}'` | Acepta los elegidos y exporta (gratis) |
| `rehacer_persona.py <persona> 2 2` y `aceptar_persona.py <persona> '{"1": 3, "2": 3, "3": 3}'` | Rehacen la cara de una persona en las tres escenas, con comparación antes/después |
| `rehacer_avatar.py <persona> 2 2` | Avatares nuevos para una persona, con hoja para comparar |
| `mosaico.py [es] [ca] [en]` | El mosaico con todos los avatares sobre el mismo fondo marfil (recortados con BiRefNet), en castellano, catalán e inglés: `salida/mosaico_avatares.png`, `_ca` y `_en` (gratis) |
| `retoque.py generar 2 libro "x0,y0,x1,y1" 3 "<prompt>"` y `retoque.py aceptar <trabajo> <n>` | Corrigen una zona concreta con Pro (p. ej. el título del libro) y la pegan como capa encima, versionada |
| `felicitacion.py elfos_2 "Bon Nadal 2026" "des del GPI" ca` | Añade la franja con el texto debajo de la postal: `salida/postal_final_<escena>_<sufijo>.png`, con versiones en `versiones/postales_final/` |
| `imprenta.py` | Hojas para imprimir en cartulina, a una cara, y recortar la postal de los elfos (gratis): `salida/POSTAL_NAVIDAD_2026_GPI_A3_8_postales.pdf` (8 de 12,7 × 10 cm por A3) y `_A4_4_postales.pdf` (4 de 12,4 × 9,8 cm por A4) |

Se lanzan desde la carpeta del proyecto, por ejemplo `.venv/bin/python herramientas/mosaico.py`.

## El pessebre

Las mismas 13 personas como figuritas de barro de un pessebre catalán. Los datos están en `trabajo/pessebre/` y van por papeles (caganer, Mare de Déu, reines…), no por personas:

- `reparto.json`: quién hace cada papel (`persona`, el nombre de su carpeta en `personas/`), la descripción que va en el prompt, el alto de la figura y los textos de los recortables.
- `montaje.json`: dónde va cada papel en la postal y en qué hoja y fila de los recortables.

| Paso | Para qué |
|---|---|
| `pessebre.py preparar` | Para empezar uno nuevo: copia el reparto, el montaje y el fondo de `ejemplo_pessebre/`, sin sobrescribir nada (gratis) |
| `pessebre.py figuritas 2 1` | Tres candidatas de figurita por persona (de pago, unos 0,23 $ por persona) |
| `pessebre.py fondo 3` | El decorado sin figuras, con Pro a 4K (de pago, unos 0,25 $ cada uno) |
| `pessebre.py elegir_figuritas '{"Pablo": 3, ...}'` y `pessebre.py elegir_fondo <trabajo> <n>` | Dejan lo elegido en `pessebre/` (gratis) |
| `montaje_pessebre.py recortar` | Quita el fondo blanco de cada figurita con el modelo BiRefNet (rembg, en local) y afina el borde contra el degradado del estudio |
| `montaje_pessebre.py hojas` | Recortables para imprimir: `salida/pessebre_retallable.pdf` (dos A4 de figuras a unos 9 cm con línea de corte y pestaña, más el fondo en A4) y `salida/pessebre_fons_A3.pdf` |
| `montaje_pessebre.py componer` | Monta la postal según `trabajo/pessebre/montaje.json` (posición de cada figura; el tamaño sale de la perspectiva), iguala la luz con el barro de la escena y deja `salida/postal_pessebre.png`. Luego `felicitacion.py pessebre "Bon Nadal 2026" "des del GPI" ca` le pone la franja |

La postal del pessebre no redibuja ninguna cara: cada figura es la figurita aprobada, recortada y colocada.

### El pessebre con otras caras

`ejemplo_pessebre/` trae los 13 papeles sin nadie asignado, su sitio en la postal y en los recortables, y el fondo (el decorado sin figuras). Solo hacen falta las fotos y una API key de Gemini; las figuritas cuestan unos 0,23 $ por persona.

1. Entorno: `uv venv .venv --python 3.12 && uv pip install --python .venv -r requirements.txt`, y la clave en `.env` como `API_KEY=...`.
2. `.venv/bin/python herramientas/pessebre.py preparar`
3. Fotos en `personas/<Nombre>/`, como en «Preparar los datos». Un avatar del editor en `avatares/<Nombre>.png` ayuda al parecido, pero no hace falta.
4. En `trabajo/pessebre/reparto.json`, el nombre de cada persona en `persona` del papel que hace (un papel vacío no sale) y vuestro grupo en `textos`. La `descripcion` es el prompt, en inglés: adaptadla si hace falta.
5. `pessebre.py figuritas 2 1` (de pago). Mira `trabajo/pessebre/figuritas_hoja_*.jpg` y elige con `pessebre.py elegir_figuritas '{"Nombre": 3, ...}'`.
6. `montaje_pessebre.py recortar` y `montaje_pessebre.py componer`, y mira `trabajo/pessebre/postal_montaje_vista.jpg`. Si una figura queda grande, pequeña o mal puesta, retoca su papel en `montaje.json` (`escala`, `x`, `y`, `espejo`, `luz`) y vuelve a componer.
7. `felicitacion.py pessebre "Bon Nadal 2026" "des de ..." ca` deja la postal en `salida/postal_final_pessebre_ca.png`, y `montaje_pessebre.py hojas`, los recortables.

Para más papeles, añádelos a `reparto.json` y dales sitio en `montaje.json`. Con otro fondo habría que medir de nuevo la perspectiva (`alto_de_pie` y `TERRACOTA_ESCENA` en `montaje_pessebre.py`). Las letras de los recortables y de la franja son de macOS; en otro sistema sale otra fuente.

## Salidas a mano

Dos carpetas en la raíz con lo final, para no buscar en `salida/`:

- `postal_salida/`: la postal de los elfos (PNG, JPG, versión para WhatsApp y hojas A3 y A4 para imprimir y recortar) y el mosaico de avatares en castellano, catalán e inglés.
- `pesebre_salidas/`: la postal del pessebre, los recortables en PDF, el fondo, la hoja de figuritas y cada figurita suelta, con fondo blanco (`figuritas/`) o transparente (`figuritas_sin_fondo/`).

Si cambia algo, `.venv/bin/python herramientas/salidas_rapidas.py` las pone al día: crea las carpetas si no están, copia solo lo que ha cambiado y nunca borra.

## Dinero

- La cabecera muestra lo gastado de verdad y el tope (`presupuesto_usd` en `ajustes.json`; 10 $ por defecto). En modo real, una tanda que se pasaría del tope no se lanza.
- En modo simulado se apunta lo que habría costado, para que puedas calcular antes de gastar.
- Cada respuesta se guarda en `trabajo/cache/`: repetir exactamente la misma petición sale gratis.
- Cada llamada queda apuntada en `trabajo/gastos.jsonl`, con los tokens que cuenta Google.
- Precios oficiales (noviembre de 2026): Nano Banana 2.1 cuesta 0,034 $ (1K), 0,05 $ (2K) o 0,11 $ (4K) por imagen. Nano Banana Pro cuesta 0,134 $ (1K o 2K) o 0,24 $ (4K).

## Ajustes

`ajustes.json` se crea al arrancar por primera vez. Puedes cambiar el presupuesto, los modelos y tamaños por defecto, el estilo, la descripción de la escena y las plantillas de los prompts (`plantilla_cara`, `plantilla_avatar` y `plantilla_escena`). Si lo editas a mano, reinicia el servidor.

Si la API nueva de Gemini (Interactions) diera problemas, añade `"api_gemini": "generate_content"` para usar la clásica. El editor ya cambia solo a la clásica si Google rechaza la petición con un error 400 o 404.

## Cómo funciona por dentro

1. Se recorta un cuadrado centrado en la cabeza (contexto × tamaño de la cabeza) y se sube a 1024 px.
2. Se manda a Gemini con el prompt, el avatar y dos fotos de la persona. La conversación no se guarda en Google (`store=False`).
3. El modelo redibuja el recorte entero: a veces lo desplaza un poco y casi siempre le cambia algo el color, y no de forma uniforme (en una prueba real avivó el rojo del fondo y aclaró el jersey). Por eso:
   - se alinea con ECC (OpenCV), mirando solo lo que no es la cabeza;
   - el color se corrige por familias: se mide cuánto se movió cada color del fondo y se deshace solo en los colores parecidos, así que la piel, el pelo o la barba nuevos se quedan como los pintó el modelo.
4. La máscara es una elipse alrededor de la cabeza más todo lo que el modelo cambió pegado a ella. Para decidir qué cuenta como cambio, el umbral se adapta al ruido que queda en el resto del recorte. El borde se difumina hacia fuera, donde original y candidato ya coinciden, para que no quede costura. El resultado se guarda como capa RGBA encima de la escena.

## Privacidad

- El servidor solo escucha en `127.0.0.1`: no es accesible desde la red.
- Las fotos solo salen del ordenador en modo real, hacia la API de Google. En el tier de pago Google no usa ese contenido para mejorar sus productos.
- `.gitignore` excluye `personas/`, avatares, escenas, trabajo, salida, versiones, las figuritas (`pessebre/`), `3dfigures/`, `ajustes.json` y `.env`. En el repositorio solo hay código, tests y `ejemplo_pessebre/`, que no lleva nombres y cuyo fondo no tiene a nadie.

## Código

| Fichero | Qué hace |
|---|---|
| `postal/ajustes.py` | Rutas, ajustes, precios y lectura de la API key |
| `postal/imagen.py` | Recortes, máscaras, alineado, color y composición |
| `postal/motores.py` | Motor simulado y motor Gemini, caché, libro de gastos y tope de presupuesto |
| `postal/prompts.py` | Prompts a partir de las plantillas |
| `postal/proyecto.py` | Personas (`personas/`) y estado del proyecto (escena y capas) |
| `postal/servidor.py` | API local (FastAPI) |
| `postal/static/` | Interfaz (HTML, CSS y JS sin frameworks) |
| `postal/demo.py` | Datos inventados para la demo |

Tests: `.venv/bin/python -m pytest -q`

## Estado

- Modo simulado: probado de principio a fin con los tests y en el navegador.
- Modo real (API Interactions, SDK `google-genai` 3.0): probado a fondo con Nano Banana 2.1 y Pro el 7 y el 28 de noviembre de 2026, con avatares, escenas a 4K y unas 140 caras. Cada llamada tarda entre 12 y 40 segundos.
- Resultado: tres postales del taller de elfos (`salida/postal_elfos_1/2/3`) con las 13 caras y un mosaico de avatares. A 28 de noviembre llevamos gastados unos 16 $.
- Final de los elfos: `salida/POSTAL_NAVIDAD_2026_GPI.png` (y `_whatsapp.jpg`).
- Pessebre (29 de noviembre de 2026): `salida/POSTAL_PESSEBRE_2026_GPI.png` (y `_whatsapp.jpg`), los recortables en PDF y la hoja de figuritas. Gasto total: unos 20,5 $ (el montaje y los recortables no llaman a la API).
