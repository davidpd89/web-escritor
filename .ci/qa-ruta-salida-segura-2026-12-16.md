# QA: salida por argumento sin path traversal (16/12/2026)

Encargo del jefe: «CLASE REPETIDA: Sonar path traversal en scripts qa/» (.ci/PENDIENTES.md, línea 20). Rama
`fix/qa-ruta-salida-segura`, worktree `.worktrees/qa-ruta-salida` desde origin/main `77e5abbb4df`.

## Cambios
- `qa/lib/salida-qa.mjs` (gemelo JS de `qa/salida_qa.py`): `rutaSalidaSegura(arg, base = RAIZ, permitidas = [])`
  resuelve y lanza si sale del repo o de la carpeta permitida; `rutaInforme` / `directorioInforme` /
  `nombreInforme` mandan los informes a `qa-artifacts/` usando solo el nombre.
- Migrados 13 scripts: accesibilidad-recorrido, buscador-lector, catalogo-filtros-orden-recorrido,
  consola-red-recorrido, ediciones-formatos-lector, formato-es-recorrido, herramientas-recorrido,
  imagenes-portadas-recorrido, jsonld-fichas-consola, novedades-fechas-recorrido, sagas-series-lector,
  urls-redirecciones-404 (informe por nombre) y text-resilience-report-gate (ruta completa por argv/entorno →
  `rutaSalidaSegura`). Un nombre no válido ahora lanza (exit 1) en vez de `exit(2)` con mensaje.
- Exentos (el argumento no decide la ruta): enlaces-compra-lector (escribe en `.ci/` fijo) y
  visual-regression-browser (solo `--update-baseline`).
- Test offline `qa/lib/salida-qa.test.mjs` (`../`, absolutas fuera, otra unidad en Windows, normales, carpeta
  permitida extra) y `tests/test_salida_qa_js.py`: lo lanza, exige el helper en todo qa/*.mjs que lea argumentos
  y escriba, y prohíbe la lista `['', '.', '..']` a mano.
- Lección `qa-salida-por-argumento` (automática) en `config/lecciones.json`.

## Verificado
- Puerta local: test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_salida_qa_js,
  test_salida_qa, test_lecciones, test_qa_servidores_rutas_publicas → 50 pasados.
- `node --check` de los 13 scripts; `text-resilience-report-gate.test.mjs` OK.
- Humo: `TEXT_RESILIENCE_GATE_OUT=../fuera.json` y `urls-redirecciones-404.mjs publicada ../..` lanzan sin escribir.

## Pendiente
- No se han ejecutado los recorridos de navegador migrados (solo sintaxis + helper); los verá la CI que los lance.
- Confirmar en SonarCloud de la PR que no quedan avisos de path traversal en qa/.
- La PR #2394 mueve las lecciones a `config/lecciones/` (un fichero por lección): si fusiona antes, esta lección
  habrá que pasarla a su fichero al rebasar.
- Marcar la línea de PENDIENTES.md cuando fusione (no se toca aquí: #2393 la está conciliando).
