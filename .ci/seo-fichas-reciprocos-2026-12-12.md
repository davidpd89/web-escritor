# Relacionados reciprocos y entrantes de fichas (12/12/2026)

Base: `origin/main` fa3a4c34a30. Rama `feat/seo-medicion-fichas`. Continua `.ci/seo-fichas-medicion-2026-12-12.md`.

## Cambios
- `scripts/build-reading-catalogue.py`: `related_books` se parte en `_related_base` (el ranking de siempre) y `related_reciprocal`
  (cacheado en el pool, solo con indice). Si A relaciona B, B reserva hasta `RELATED_RECIPROCAL`=2 de sus 6 huecos para A, solo si B tiene
  <= `RELATED_WEAK`=2 entrantes. El hueco se libera quitando el relacionado con mas entrantes y solo si tras quitarlo le quedan >= 3 y
  2 mas que el reforzado: la reciprocidad no crea libros de 1 entrante ni huerfanos. Sin noindex; el carrusel sigue en 6.
- `tests/test_reading_related_books.py`: 2 tests (limite, sin duplicados, sin huerfanos, no empeora los debiles; todo reciproco nuevo cumple A->B => B->A).
- `scripts/medir-enlaces-fichas.py` (solo lectura) incluido en la PR.

## Medicion (fichas generadas de fa3a4c34a30, antes vs despues; 24.135 libros)
| | antes | despues |
|---|---|---|
| Libros con 1 entrante | 6.762 | 5.512 (-1.250, -18 %) |
| Huerfanos | 0 | 0 |
| Inalcanzables / profundidad max | 0 / 3 | 0 / 3 |
| Entrantes min/mediana/max | 1/3/1445 | 1/3/1426 |
| Salientes min/mediana/max | 34/35/57 | 34/35/58 |
| noindex | 0 | 0 |
Mejora moderada y conservadora a proposito. Margen: subir `RELATED_WEAK` o permitir mas huecos recíprocos (cada prueba cuesta ~13 min de build + medicion).

## Sitemap vs produccion (solo lectura, GET a davidportodiaz.com)
`build-sitemap.py` sobre las fichas generadas: 30 hijos (los mismos que produccion), 28.370 URLs. Produccion: 28.523. Todas las URLs generadas estan en produccion;
faltan en la copia 153: 151 de `/editoriales/` (no se generaron en la copia, otro builder) y 2 de `sitemap-paginas.xml`
(`/recomendaciones/magia-con-coste/`, `/recomendaciones/portal-fantasy-espanol/`, sin investigar si son posteriores a la base).

## Verificado / pendiente
- Verificado en local: los 2 tests nuevos pasan (6 min); medicion antes/despues hecha; sitemap comparado. Fichero completo: 7 passed (5 min).
- Pendiente: CI de Actions de la PR; decidir si se afloja el limite para bajar mas de los 5.512; origen de las 2 URLs de `sitemap-paginas.xml`.
- Nota: las portadas no estan en el sparse-checkout de los worktrees; para generar fichas hay que extraerlas con `git archive origin/main assets/reading-covers | tar -x`.
- Temporales: worktrees `%TEMP%\seo-antes` y `%TEMP%\seo-despues` (a quitar con `git worktree remove --force`).

## Para continuar
"Lee .ci/seo-fichas-reciprocos-2026-12-12.md. Comprueba que la PR de relacionados reciprocos esta fusionada; si no, arregla el rojo real. Opcional: probar RELATED_WEAK=3 y medir con scripts/medir-enlaces-fichas.py."
