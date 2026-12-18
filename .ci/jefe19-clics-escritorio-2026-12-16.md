# jefe19: QA con clics reales de filtros de escritorio (16/12/2026)

## Cambios
- `qa/recorrido-clics-escritorio.mjs [local|publicada] [informe.json]`: Playwright 1280x800, clics reales en casillas de género (marcar, desmarcar, dos a la vez = OR), precio máximo y fecha «desde» tecleados, «Ordenar» con ratón y «Borrar filtros». Informe `{hallazgos:[{tipo,detalle,ruta}]}` (formato de `scripts/bugs_web.py`), exit 1 si hay hallazgos.
- Invariantes: casilla marcada ⇔ tarjetas visibles del género y en la URL; contador revierte al desmarcar; OR no baja del mayor; opciones sin libros y sin marcar desactivadas (tras género y tras precio); Ordenar deja la primera tarjeta a la vista y el orden pedido; borrar filtros restaura contador y casillas; sin errores JS.
- Autocomprobación: `QA_MUTAR=sin-desactivar|casilla-sin-filtrar` rompe a propósito `reading-catalogue.js` en el navegador (route) y el recorrido debe salir rojo.
- `tests/test_qa_clics_escritorio.py` (offline): las mutaciones siguen encajando en `assets/reading-catalogue.js`, formato del informe, invariantes declarados.
- Lección `qa-filtros-escritorio-solo-por-url` en `config/lecciones.json`.
- No reutiliza jefe12 (móvil). Reaprovecha selectores de `catalogue-filter-interaction-matrix` (que aplica por URL).

## Comprobado
- Contra la publicada (davidportodiaz.com): **verde, 0 hallazgos** → no hay bug de escritorio hoy; «falla antes» se demuestra con mutaciones, no con un bug real.
- Mutación `sin-desactivar`: rojo (`valor-sin-libros-activo`: grupo=novela… con «infantil» marcado). Mutación `casilla-sin-filtrar`: rojo (`casilla-sin-filtrar` + interrupción).
- Pytest: test nuevo + `test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`: 44 passed.
- Primer intento de la mutación `sin-desactivar` pasaba en verde: se amplió el invariante a todos los grupos tras filtrar (antes solo miraba el estado inicial, donde nada está a 0).

## Pendiente (no comprobado)
- Modo `local` no probado (el worktree ligero no tiene `recomendaciones/index.html`; usar el servidor de QA con el árbol completo).
- Enganche al flujo automático de jefe16 (#2365 sin fusionar; workflows ajenos): ver línea en PENDIENTES. Hasta entonces no corre solo.
- Tarea codex móvil: huecos (recargas al Aplicar, desactivados en precio/páginas/fechas) anotados en PENDIENTES; no ejecutada.
- «Ordenar lleva al inicio» en escritorio: solo verifica que la primera tarjeta queda a la vista; en escritorio el selector ya está en la cabecera, no hay salto que medir.
- CI de la PR: pendiente de lanzar.

## Seguir en chat nuevo
«Repo web-escritor. Lee .ci/jefe19-clics-escritorio-2026-12-16.md. Tras fusionar #2365, añade la fuente `escritorio` a bugs-web-nocturno.yml y bugs_web.py.»
