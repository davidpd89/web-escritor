# QA en producción: reclasificación con la taxonomía de Amazon (24/12/2026)

Fila: `.ci/pendientes/formatos-precios/2026-12-22-reclasificar-con-taxonomia-amazon.md` (se queda, con nota: falta una decisión de David).
Producción: https://davidportodiaz.com/recomendaciones/ (índice `ea810ad5e80e5607`, 26.039 libros; 24.163 visibles por defecto: los 1.876 restantes tienen fecha de publicación futura).

## Comprobado
1. **Desplegado.** 10 libros al azar (semilla 2412) de `data/reading-amazon-rutas.json` (origin/main `3297b7109ed`):
   10/10 con las mismas rutas (tipo de libro + subgénero) en el índice de producción y 10/10 fichas con las etiquetas
   de Amazon esperadas (`data-amazon-tags`). En producción 21.925 libros con ruta.
2. **Filtros de primer nivel (Tipo de libro), Playwright, escritorio 1366 px y móvil 390 px**, carga nueva por categoría
   (clic en las 8 casillas visibles; Poesía y Teatro, hermanas de Novela, por `#grande=`): **0 fallos**.
   - Las 10 devuelven libros; el recuento anunciado = libros del índice con esa ruta (publicados):
     Novela 5.519, Cómic y manga 1.653, Infantil y juvenil 3.850, Historia y ensayo 5.656, Salud y crecimiento 143,
     Cocina 219, Ocio y viajes 720, Estudio y trabajo 3.643, Poesía 1.052, Teatro 202.
   - Dentro de cada tipo, cada casilla de «Género» anuncia exactamente los libros del índice con esa ruta; ninguna a 0.
   - Muestra de 30 fichas por categoría: 30/30 pertenecen a la categoría. Sin errores de página.
   - Nombres: los 10 tipos, 74 géneros y 366 subgéneros salen de la taxonomía (`nombres`/`migas_nombres` + tramos de
     edad). Ninguno viejo. 4 subgéneros (Artesanía…, Forense, Hora del té, Ruso y soviético) solo tienen libros futuros:
     no aparecen en la vista por defecto (sin casillas a 0).

## Infantil frente a adultos (muestra de 30)
Todos los casos vienen de las rutas **de Amazon** (ninguno heredado): Amazon pone el mismo libro en nodos infantiles y
de adultos, y el catálogo los muestra en los dos. Casos más dudosos: libros infantiles que Amazon pone **solo** en
nodos de adultos (colección Triceratops en Hogar > Mascotas, «Enganchados al fútbol» en Deportes > Fútbol,
«Expediente alien» en Mente, cuerpo y espiritualidad). En todo el catálogo: **227** libros con grupo antiguo
infantil/juvenil sin ninguna ruta infantil (0 heredadas) y 554 de grupo antiguo de adultos solo en Infantil (158 heredadas).
No es fallo del generador ni del builder (traducen bien lo que dice Amazon), así que **no se cambia código**.

**Para David (decisión, no visual):** ¿se fuerza «Infantil y juvenil» en esos 227 (p. ej. si tienen edad recomendada
o colección infantil) o se respeta Amazon tal cual? Con la respuesta, regla en `amazon_rutas_catalogo.py` + test.

## Fallos / incidencias
- `qa/lib/catalogo-listo.mjs` (#2872) espera `data-catalogue-ready`, que la producción actual aún no marca
  (JS sin desplegar): el QA de hoy usa una espera propia (recuento y primeras fichas quietos 1,5 s).
- `git grep` en el worktree parcial supera 120 s: las URL de las fichas se sacaron de los sitemaps de producción.

## Pendiente
- Decisión de David sobre los 227 (arriba). La fila sigue abierta solo por eso.

## Repetir
Script en `.ci/qa-reclasificacion-amazon-2026-12-24-filtros.mjs` (copiar a `.local/qa/`, descargar
`/recomendaciones/` a `.local/qa/rec.html` e `indice-catalogo.json` a `.local/qa/idx.json`, y `node .local/qa/filtros.mjs`).
