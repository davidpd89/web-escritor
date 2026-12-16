# «hash de página ≠ página mostrada» (fuzz del catálogo) — 16/12/2026

**Resultado: NO reproducido; sin arreglo ni test fijo. Causa raíz sin determinar.**

## Comprobado
- El fallo sale de `qa/catalogue-sequence-fuzz.mjs:29` (`hashPage === page`).
- Servidor estático propio (puerto 4391) sobre `recomendaciones/` materializado desde origin/main (29c4d930e26).
- Fuzz con la semilla por defecto (12×14): PASS.
- Fuzz con 6 semillas (11,22,33,44,55,66) en paralelo (carga de CPU), 10 secuencias × 20 pasos cada una: 6/6 PASS.
- Hipótesis de carrera (clic en última página y, antes de que termine la carga de `/recomendaciones/pagina/**` con latencia inyectada 0,3–2,5 s, marcar una faceta): 8/8 coherentes (hash = página mostrada).
- Los 3 fallos históricos son del 12/12 y 14/12 (08:42–09:50), «no vigente» según `.ci/samuel66-fallos-ci-resto-2026-12-15.md`; 0 apariciones desde entonces.

## Pendiente
- No se sabe si el defecto estaba en la web o en el test. Sin reproducción no hay test que falle antes y pase después; no se inventa un arreglo.
- Si vuelve a aparecer en CI: guardar el mensaje completo (lleva la traza de acciones y el estado `{hash, página, total}`) y reproducir con esa traza.
- Sin PR: no hay cambio de código. Procesos temporales cerrados (servidor 4391, fuzz). Generados revertidos.
