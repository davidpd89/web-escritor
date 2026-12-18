# r1: presupuesto catalogue-runtime (18/12/2026)
- Fallo: run 50186724494, catalogue-runtime 164003 > 163840 (+163 B).
- Arreglo: recorte en assets/reading-catalogue.js (un comentario en vez de dos, outOfRange sin Number() repetido). Mismo comportamiento. Límite NO tocado.
- Medido en local: check-performance-budgets.py -> 163805 B (35 B de margen; presupuesto al límite).
- Comprobado: tests/test_catalogo_filtros_foco_rango.py (3 ok), 4 tests previos del push (54 ok).
- No comprobado en local: qa/reading-failure-resilience-browser.mjs (Playwright sin navegador instalado; lo cubre CI); puerta_previa.py excedió 600 s y se paró (la cubre Actions); versión/hash del asset (el commit anterior no la tocó; que lo diga CI).
- Pendiente: veredicto de CI de la PR #2453.
