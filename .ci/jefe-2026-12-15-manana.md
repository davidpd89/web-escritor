# Jefe 15/12 mañana

## Comprobado
- #2286 fusionada (06:44 UTC, 4956d06). Samuel42 terminado; worktree C:/GIT/web-escritor-samuel42 borrado. Contratos en main verdes; #2287 fusionada.
- Cuarentena del lote 1: los dos «título repetido» vienen de una carga generada antes de #2269; con main dan 0 repetidos y se liberan en la próxima carga. isbn-9781329655430 (título «A», Lulu) se queda en cuarentena a propósito.
- Capturas de David (tarjeta): PR #2291 (fix/tarjeta-precio-formatos, auto-merge, rebasada sobre main tras chocar en PENDIENTES). Contenido:
  - fila de papel sin «—», con solo los formatos que existen;
  - Kindle y Audible siempre, con «Prueba gratis» de afiliado cuando no hay libro;
  - caja azul;
  - editorial y páginas en líneas separadas;
  - cinta «Próximamente» legible.
  - Comprobado: 15 tests de formatos y Playwright a 1440 y 390 con el CSS inyectado sobre producción. CSS v102, presupuesto 162 871 / 163 840 B.
- Samuel43 → #2288. Su informe no confirma la hipótesis de facetValues y su A/B no mide mejora: el coste real está en hidratar 25k tarjetas. La PR está roja por presupuesto (catalogue-runtime 164 432 > 163 840).
- Prueba en vivo con GPT Instant: triaje en .ci/gpt-prueba-vivo-2026-12-15.md.
- Prueba en vivo con Playwright de ordenar y filtrar a 390×844 y 320×568 (script .worktrees/pw/interacciones.js):
  - sin errores JS ni desbordamiento horizontal;
  - Filtrar sí lleva a los resultados;
  - fallos:
    - el modal Ordenar no se cierra y no hace scroll;
    - el select del modal no se sincroniza;
    - ordenar por páginas quita 1 877 libros sin dato;
    - los recuentos salen sin separador de miles;
    - Filtrar tarda ~3,3 s y Ordenar ~2,8 s.
  - Todo esto va a tarea-samuel45.

## En marcha
- samuel44 (lanzado): libera ≥6 KB de reglas CSS pisadas, comparando getComputedStyle sin diferencias y sin subir el límite. Después hace update-branch de #2288.
- samuel45 (redactado, sin lanzar; solo un samuel a la vez): chips de un solo color, desplegable de género con 2 líneas de populares, modal Ordenar, valores sin libros y los 4 fallos medidos.

## Pendiente
- Carga 15→16/12: comprobar:
  - que no hay 422 de despacho (lote 2);
  - que no fallan las fotos de autor (lote 3);
  - que se liberan las dos fichas;
  - que #2285 se cierra o se sustituye.
- Hallazgos de GPT sin asignar: enlaces y tag de la ficha, editoriales sin enlace y recuento, autores sin página, textos de autor, títulos sucios con el autor o el sello dentro (Aguilar, «Eduardo García de Enterría. Obra jurídica completa»), fecha 2029, sr-only duplicado y H1 genérico.
- Fuente 2 de la carga (completar la bibliografía de autores ya en el catálogo); editoriales sin página; ficha del libro; SEO.
- 17/12: python .ci/medir-ci.py. 18/12: descongelar CI, un cambio cada vez con cifra.
