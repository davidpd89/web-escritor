# Contratos del catálogo en rojo: referencias semánticas sin acabar en 900 s (02/01/2027)

## Diagnóstico
- Runs rojos 53261839230 (3805f881b) y 53266149802 (be4069f40): único fallo `TIEMPO tests/test-public-semantic-references.py: sin terminar en 900 s`.
- El commit «culpable» del vigilante (#3720, meta de próximos libros) **no** es la causa: el mismo TIEMPO ya salía en
  53246251719 y 53217509726 (antes de #3720) y en el verde 53255066119 tardó 808 s. El verde 53260103847 (468 s) fue un runner rápido.
- Causa: el contrato recorre ~71.000 páginas pegado al tope. En `contratos-catalogo.yml` la caché de eventos
  (`HTML_EVENTOS_DIR`) no se calienta y este contrato, el primero en arrancar, grababa todas las páginas: grabar eventos +
  zlib + escribir cuesta más que tokenizar (local, 1.500 fichas: 25,7 s con caché fría frente a 17,7 s sin grabar).

## Cambio (en origen, sin subir el tope ni tocar workflows)
- `scripts/html_eventos.py`: opción `SOLO_LEER` en `HTMLParser` (y `eventos(..., grabar=False)`): lee la caché si está;
  si no, tokeniza de verdad sin grabar.
- `tests/test-public-semantic-references.py`: `SOLO_LEER = True` y handler más ligero (sin `lower()` redundantes, atributos
  aria con `isdisjoint`, lógica de img/label/a/form solo para esas etiquetas, cierre rápido en `handle_endtag`, texto
  descartado sin `strip()` si el padre ya tiene nombre).
- `tests/test_html_eventos.py`: prueba de `SOLO_LEER` (no graba en fallo; con la caché caliente no llama al tokenizador).

## Verificado (local)
- Paridad viejo/nuevo en 1.500 páginas reales (0 errores ambos) y 400 mutadas con todas las clases de fallo (5.032 errores idénticos).
- Tiempo (1.500 fichas): caché fría 25,7 → 17,7 s (−31 %, 0 ficheros escritos); caliente 8,9 → 7,0 s (−21 %).
- `pytest tests/test_html_eventos.py tests/test-public-integrity-guards-unit.py`: 26 pasan. Puerta corta de la norma: 62 pasan.
- `puerta_previa.py`: superó 600 s en local (páginas no materializadas); la cubre Actions.

## Pendiente
- Ver en el run despachado y en el siguiente de main que `test-public-semantic-references.py` baja claramente de 900 s (lo sigue el jefe).
- Ajeno: `tests/test-reader-review-outbound.mjs` rojo en «Contratos en main» (run 53233199283) y en local sobre origin/main; fila en `.ci/pendientes/actions/`.

## Enlaces
- Rojos: https://github.com/davidpd89/web-escritor/actions/runs/53261839230 · https://github.com/davidpd89/web-escritor/actions/runs/53266149802
- PR y run despachado: ver la salida de la sesión / cuerpo de la PR.
