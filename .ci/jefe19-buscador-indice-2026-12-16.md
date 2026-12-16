# jefe19 · buscador, índice del catálogo (16/12/2026)

## Medido en producción (móvil 390x844, 4G emulada 9 Mbps/170 ms, CPU x4, `scripts/medir-buscador-indice.mjs`, mediana de 3)
- `indice-catalogo.json`: 1.784.944 B sin comprimir (26.125 libros; título 1,58 MB, categorías 0,84 MB, autor 0,63 MB); se sirve en brotli.
- Carga en frío de `/recomendaciones/`: LCP 3,6 s, TBT 0,6 s, 689 KB, **el índice no se pide en frío**. El «LCP 16 s» de samuel56 ya no se reproduce.
- Primera búsqueda («quijote» → 21 libros): ~12 s con CPU x4 (TBT 7,8–12,2 s según pasada); `JSON.parse` solo 0,76 s.

## Causa raíz
Perfil de CPU (primera búsqueda): `program`(estilo/DOM) 4,7 s, `setAttribute` 1,6 s, `normalize` 0,9 s, resto del filtrado ~1 s. Es el diseño: `hydrate` crea una `<li>` DOM por cada uno de los 26.125 libros y `indexCards` normaliza el texto de todos. El tamaño del JSON no es el cuello de botella.

## Intento descartado
Crear las tarjetas con una sola lectura de HTML en vez de 15 `setAttribute` por tarjeta: mismas 21 fichas y mismo orden, pero el TBT medido A/B (2 pasadas) no mejora (8,8/7,8 s antes, 8,3/10,6 s después; ruido mayor que el efecto). Sin ganancia demostrada, **no se fusiona** (test de igualdad escrito y comprobado que fallaba antes y pasaba después, pero se retira con el cambio).

## Pendiente (no resuelto)
Arreglo real: no materializar DOM de las tarjetas ocultas (mantener filas del índice + `searchIndex` precalculado y crear solo las 24 visibles). Toca ~40 usos de `card.dataset` en `assets/reading-catalogue.js`; necesita su propia PR con A/B de TBT. Alternativa: precalcular el texto normalizado en el índice y trocear por letra/ISBN (cambia el veredicto de búsqueda, más riesgo).

## Comprobado vs pendiente
- Comprobado: medidas anteriores; equivalencia de resultados con el cambio descartado; test falla/pasa (sobre cambio retirado).
- No hecho: arreglo del coste de primera búsqueda; Lighthouse completo (se usó medición Playwright equivalente).
- Añadido: `scripts/medir-buscador-indice.mjs` (de samuel65) y `scripts/perfilar-buscador-primera-busqueda.mjs`.
