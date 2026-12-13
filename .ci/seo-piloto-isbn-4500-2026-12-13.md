# SEO: piloto por ISBN ampliado a 4.500 (13/12/2026)

Sin workflows, sin noindex, sin secretos, sin ChatGPT.

## Hecho
- `PILOT_LIMIT` 1.500 -> 4.500 en `scripts/build-reading-catalogue.py`.
- Nuevo `pilot_blocks()`: elige fichas por sinopsis más corta y **salta los bloques «Esta edición en datos» casi idénticos
  (Jaccard de shingles de 5 palabras >= 0,5) a uno ya elegido** (tomos de serie, registros repetidos). Sin esto, ampliar
  a 4.500 multiplicaba los duplicados. Requiere índice activo (build real); sin él no hay bloque (antes: bloque sin «compara con»).

## Medición (catálogo completo en datos, 25.127 libros; mismo criterio que `scripts/textos_casi_duplicados.py`, umbral 0,5, k=5)
| | 1.500 (antes) | 4.500 sin filtro | 4.500 con filtro (esta PR) |
|---|---|---|---|
| parejas ≥ 0,5 entre bloques | 62 | 962 | 0 |
| parejas ≥ 0,5 sinopsis + bloque | 71 | 1.261 | 111 |
| parejas ≥ 0,5 solo sinopsis (esas fichas) | 181 | 1.010 | 507 |
| peso del bloque, total / medio (sin comprimir) | 861 KB / 574 B | 2,67 MB / 594 B | 2,66 MB / 591 B |
Peso añadido por esta PR: +1,80 MB sin comprimir repartido en 3.000 fichas (~0,6 KB cada una).

## Comprobado
- `py_compile` OK; medición ejecutada con el builder real (script de medición en temporal, no incluido).
## No comprobado
- Build completo y tests de catálogo (los hace la CI); efecto en indexación/tráfico.

## Pendiente
- Siguientes tandas (4.500 -> ~9.000 -> ... hasta 25.127), una PR cada una tras fusionar la anterior y medir igual.
- Reciprocidad (5.712 libros con 1 entrante): `RELATED_WEAK` 2 -> 3 no cambia nada (ver `.ci/seo-sitemaps-enlazado-2026-12-13.md`); hay que cambiar el algoritmo.

## Prompt para continuar
«Lee `.ci/seo-piloto-isbn-4500-2026-12-13.md`. Si la PR del piloto 4.500 está fusionada, sube `PILOT_LIMIT` a 9.000 midiendo duplicados y peso igual; una PR.»
