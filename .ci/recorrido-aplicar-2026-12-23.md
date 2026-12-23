# Recorrido móvil: Aplicar sin recarga y valores sin libros (fila 024) — 23/12/2026

Fila: `.ci/pendientes/revisar-17-12/2026-12-17-fusion-024-jefe19-16-12-tarea-codex-catalogo-movil.md`.
Rama `recorrido-aplicar-2026-12-23`.

## Cambios
- `qa/recorrido-bugs-movil.mjs`:
  - `aplicarSinRecarga`: con un filtro de páginas puesto, pulsa «Aplicar filtros» y «Ver resultados»; cuenta los
    `load` y deja una marca en `window`. Falla (`aplicar-recarga-*`, alta) si hay recarga; también avisa si el
    listado queda a 0 o el panel no se cierra.
  - `valoresSinLibros`: casillas y «Solo mostrar» visibles con recuento 0 que se pueden pulsar; cada extensión de
    páginas habilitada; el extremo de precio (`max-1`, `min+1`) y de fecha (`hasta.max`, `desde.min`) que permiten
    los campos. Falla (`valor-vacio-pulsable-*`) si alguno deja 0 libros.
  - `QA_SOLO=filtros` corre solo esas dos (≈4 min frente a ≈14 del recorrido entero).
- `assets/reading-catalogue.js` (sin cambio visual): sin filtro de fecha o precio, sus límites se calculaban con
  `dateV === v || baseMatch(...)`, así que entraban los próximos. Ahora `inBase()` (baseMatch memoizado por tarjeta).
- `tests/test_recorrido_aplicar_vacios.py`: 4 tests de contrato.

## Verificado
- Recorrido en la web publicada (Pixel 7 e iPhone 13): Aplicar y Ver resultados sin recarga (0 load); 0 casillas
  vacías pulsables; páginas, precio y «hasta» con libros. **Fallo real**: «Publicado desde» admitía 2027-10-26 en la
  vista de publicados → 0 libros.
- Con el JS nuevo inyectado (route de Playwright sobre la publicada): `hasta.max` = 2026-12-23 en publicados
  (desde=2026-12-23 da 6 libros); con próximos sigue 2027-10-26. Con el JS de main: 2027-10-26 en ambos.
- pytest: test nuevo + test_check_js_lint_qa + los 4 de «antes de cada push»: 63 passed.
- puerta_previa: 193 contratos (>50) → la cubre Actions. Lint JS y tests que nombran reading-catalogue.js lanzados
  en local al final (ver salida de la sesión).

## Pendiente
- Tras desplegar: `QA_SOLO=filtros node qa/recorrido-bugs-movil.mjs publicada` debe dar 0 hallazgos; entonces la
  fila pasa a [x].
- No se probó la carga «local» (la copia parcial no tiene páginas generadas).
