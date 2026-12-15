# QA en vivo de /recomendaciones/ (samuel50, 15/12/2026)

Playwright (Chromium headless propio, sin extensiones, cerrado al acabar). Scripts: `.ci/samuel50/qa_vivo.py` y `qa_conteo.py`. Sin secretos.

## Recorrido (escritorio 1366x900 y móvil 390x844)
Portada del catálogo; géneros terror e historia; 3 fichas de libro (varios formatos 9786287874299, próxima 9786073878951 con fecha 2027-11-16, sin portada 9791399269451); sellos debate, editorial-trotta (grande) y visor-libros (pequeño); índice de editoriales; búsqueda `quijote`, un ISBN y `zzzxqwv`; filtros de precio, fecha, orden y género. Hasta 40 enlaces internos por página con HEAD.

## Comprobado
- Sin errores de consola, sin 4xx/5xx propios, sin imágenes rotas, sin desbordamiento horizontal y sin enlaces internos rotos (≈330 enlaces comprobados) en todas las páginas recorridas, en ambos tamaños.
- Búsqueda: ISBN exacto da 1 libro; `quijote` da 21; texto absurdo da 0 con mensaje «No hay libros con estos filtros» y botón de quitar el filtro. Precio imposible + género terror: 0 con mensaje. Fecha futura 2050: 0 con mensaje.
- Recuentos coherentes con lo listado: 26.125 total, 1.877 próximos (= 26.125 − 24.248), búsqueda `terror` 68.

## Fallos
1. **Recuentos sin separador de miles tras filtrar** (`26039 libros`, `16850`, `5068`, «Quitar … · 24248 libros»), mientras el HTML estático dice «26.125 libros». Causa: `noun` en `assets/reading-catalogue.js:131` no formatea. **Ya lo arregla la PR #2302** (auto-merge activado): no abro otra.
2. **Datos**: 12 libros con fecha de publicación absurda (p. ej. 9788494657221 → 2107-12-15, 9788499269986 → 2107-10-10, 9788416534128 → 2105-07-17) y 9 sin fecha. Se cuelan como «próximos». Solo anotado (dato de origen).
3. `/recomendaciones/generos/ficcion/` da 404: slug que probé yo, no existe en el índice (no es fallo).

## No comprobado (pendiente)
- Filtros de escritorio por interacción real: mi script forzó controles ocultos/deshabilitados y no es concluyente; solo se comprobaron por URL (`#q=`, `#precio_min=`, `#genero=`, `#estado=`). Género por casillas y «Ordenar» en escritorio quedan sin probar en vivo (la #2302 los cambia).
- Pagefind: `/recomendaciones/pagefind/pagefind.js` devuelve 404; el buscador usa el índice propio `indice-catalogo.json`, así que no parece aplicable. Sin confirmar si debería existir.
- Visual: nada anotado para David.

## Cambios en código
Ninguno (el único fallo de código ya está cubierto por #2302). Este informe va en PR propia solo con informe.
