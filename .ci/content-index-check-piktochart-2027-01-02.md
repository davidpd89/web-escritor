# Check content indexes en rojo por la guía de Piktochart (02/01/2027)

## Problema
- Workflow `content-index-check.yml`, job `content-indexes (general)`, paso «Check manuscript tools keep their local-only privacy contract».
- Último rojo: run 53209731939 (3f382f6f1). Primer rojo avisado: run 53205031117 (8cb91b6c4).
- Fallo: `scripts/audit-private-tools.py herramientas/*/index.html ...` → 4 hallazgos en `herramientas/piktochart/index.html` (CSP sin `connect-src 'none'` ni `form-action 'none'`, carga `/script.js`, iframes de YouTube).

## Causa
- #3641 (88498c344) publicó la guía editorial de Piktochart en `herramientas/piktochart/`. No es una herramienta de manuscrito (no recibe texto del usuario), pero el glob del workflow la trata como tal. Los commits marcados como «primer rojo» (reseñas #3667, etc.) no la tocaron: fueron los primeros runs de este workflow después de que la guía entrara en main.

## Arreglo (en origen, sin silenciar el check)
- `scripts/audit-private-tools.py`: lista explícita `EDITORIAL_GUIDES` (ruta → motivo) para las guías que viven bajo `herramientas/`. Se saltan el contrato de herramienta privada **solo mientras no acepten texto del usuario** (`<textarea>`, `input type=file`, `contenteditable`); si lo aceptan, vuelven a fallar. Ninguna página puede salirse del contrato con una marca propia.
- `tests/test_audit_private_tools.py` (unittest): guía sin entrada → sin hallazgos; guía con textarea → falla; herramienta no listada → sigue auditada; las guías de la lista existen y no aceptan texto.
- Fila en `.ci/pendientes/actions/2027-01-02-check-content-indexes-rojo-en-main-desde.md`.

## Verificado en local
- `python scripts/audit-private-tools.py herramientas/*/index.html clubes-de-lectura/preparar-sesion/index.html recursos/ficha-historia-objeto-heredado/index.html` → PASS, 24 ficheros (antes FAIL, 4 hallazgos).
- `python -m unittest tests.test_audit_private_tools` → 4 OK.
- Contratos «antes de cada push» (test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_git_rutas_nul) → pasan (3 ERROR eran solo del temporal de pytest de esta máquina, sin permiso en `pytest-of-DP`).
- `puerta_previa.py`: 16 contratos; superó los 600 s y pide páginas materializadas (4 GB) → lo cubre Actions.

## Pendiente
- Veredicto del workflow despachado sobre la rama y fusión por auto-merge: los sigue el jefe.
- Si se publica otra guía bajo `herramientas/`, hay que añadirla a `EDITORIAL_GUIDES` (o publicarla fuera de `herramientas/`).
