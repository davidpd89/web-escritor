# t20 · Lo que da Amazon frente a lo que publica la ficha (24/12/2026)

Sin abrir Amazon ni Edge: almacén del lector local (`%LOCALAPPDATA%/amazon-fichas-estado/reading-amazon-audit/audit.json`,
2012 fichas) contra `data/reading-catalogue/libros` y `assets/reading-market.json` de origin/main.
Script reproducible: `python scripts/amazon_frente_a_ficha.py --hoy 2026-12-24` (muestra 15 por salir + 15 del último
mes + 10 más vendidos = 40).

| campo | Amazon | web | lo pierde |
|---|---|---|---|
| formatos (>1) | 15 | 13 | 2: publicación pendiente |
| portada por formato | 3 | 1 | 2: publicación pendiente |
| páginas | 39 | 39 | — |
| peso | 12 | 6 | 6: publicación pendiente |
| medidas | 8 | 6 | 2: publicación pendiente |
| saga y número | 2 | 2 | — |
| edad | 4 | 3 | 1: publicación pendiente |
| traductor / ilustrador | 0 / 0 | 0 / 0 | — |
| valoración y votos (reading-market.json) | 15 | 13 | 2: publicación pendiente |
| categorías | 39 | 34 | 5: publicación pendiente |
| fecha | 40 | 40 | — |
| sinopsis | 28 | 20 | 8: 6 publicación pendiente, 1 en inglés (rechazo correcto), **1 cita inicial** |
| más vendidos | 17 | 15 | 2: publicación pendiente |
| audiolibro: narrador / duración | 0 / 0 | 0 / 0 | **el lector no los captura** |

## Hallazgos
1. **Sinopsis que abre con una cita se tira entera** (gravedad media, arreglado). `editorial_excerpt` descartaba todo
   párrafo que empieza con comillas; con un solo párrafo no había extracto y `sinopsis_de` devolvía None. En el
   almacén entero: 41 fichas publicadas sin sinopsis por esto (isbn-9788498297522, isbn-9791387690649…).
   Arreglo en el origen (`scripts/reading_editorial_sources.py`): si todos los párrafos abren con comillas, se usa lo
   que sigue a la cita (si arranca frase de ≥10 palabras) o el párrafo entero. La cita de prensa junto a la sinopsis
   sigue fuera. Afecta también a las fuentes editoriales que daban extracto vacío por lo mismo.
2. **Publicación del lector pendiente** (gravedad media, no es de esta tarea): todo lo leído el 24/12 no está en
   `data/reading-amazon-audit.json`; la publicación de las 18 h cayó en `visual-regression-qa.yml` (run 51636908139,
   publish.log). Los pasos de aplicación sí llevan esos campos (verificado: con el registro publicado no hay pérdida).
3. **Narrador y duración del audiolibro**: 0 en el lector (lee la ficha impresa; 121 fichas tienen ASIN de audiolibro).
   Hace falta extraerlos en `amazon_edge_extraer.js` y probarlo con Edge: pendiente (gravedad baja).

## Verificaciones
- `tests/test_sinopsis_cita_inicial.py` nuevo (4 casos) + enriquecimiento/sinopsis: 53 passed; 1 fallo previo de
  entorno (`test_month_only…` necesita HTML generado que no está en git).
- Sobre el almacén real: los 10 casos de cita probados dan sinopsis; el ejemplo da «A Jordi Cruz Gómez le diagnosticaron…».
- Tests rápidos de la norma: 58 passed. `puerta_previa.py`: todo en verde.

## Pendiente
- Tras fusionar, la siguiente lectura/publicación del lector aplica las 41 sinopsis (`apply_synopsis`).
- Arreglar la publicación del lector (visual-regression) y capturar narrador/duración: tareas aparte.
