# Check content indexes en rojo en main: la editorial firmada como traductor (30/12/2026)

## Problema
- `content-index-check.yml` falló dos veces seguidas en main: run 52775269986 (97fa6d53b) y run 52783006393 (4c24244f2).
- Fallo 1 (`paginas`): `comunidad/index.html:417` saltaba de h2 a h4. Viene de #3511 (WhatsApp en /comunidad/) y lo arregló #3524 (fusionada a las 16:53Z). Aquí no se toca.
- Fallo 2 (`general`, solo en el segundo run): `check-canonical-entity-ids.py` daba «"Trama Literaria" usa 2 @id distintos», `#org` de la editorial y `#persona` de /recomendaciones/traductores/trama-literaria/.

## Causa
La firma de Amazon de tres clásicos de Trama Literaria dice «Trama Literaria (Traductor)». `apply_ficha_completa` la guardó como `traductores` con `traductores_fuente` (amazon_ficha_firma, 28/12) y el catálogo le generó ficha de traductor. Pasa lo mismo con «DK» (27 libros) y con otros 8 sellos.

## Cambios (PR #3527)
- `scripts/reading_normalizar.py`: nuevas `es_el_sello` y `normalizar_persona_que_es_el_sello`, que van en `FUNCIONES` y por tanto corren en cada carga. Quitan el sello de traductores, ilustradores y narradores, comparando sin tildes, mayúsculas ni razón social. Si no queda nadie, el campo se va con su `_fuente`. Si el nombre es autor del libro (autoedición), se queda. `otros_papeles` no cambia: ahí hay editores reales autoeditados («Leopoldo Nemesio Pascual»).
- `scripts/reading-amazon-audit.py`: `apply_ficha_completa` filtra el sello antes de guardar.
- Datos: 38 libros reparados en 26 ficheros de `data/reading-catalogue/libros/`. Se quita la entrada `reading-traductor-trama-literaria` de `data/content-registry.json`.
- Tests: `tests/test_reading_normalizar.py::SelloComoPersona` (3 casos) y `tests/test_amazon_ficha_completa.py::test_el_sello_firmado_como_traductor_no_entra`.
- Fila: `.ci/pendientes/actions/2026-12-30-check-content-indexes-rojo-en-main-run-5.md`.

## Verificado
- pytest de normalizar, ficha completa y los tests de antes de cada push: 118 pasan.
- `import-reading-sheet.py --check`: OK.
- La puerta previa elige 482 contratos, así que los cubre Actions.

## Pendiente
- El resultado del dispatch de `content-index-check.yml` en `fix/traductor-es-editorial` está abajo.
