# SEO: piloto por ISBN ampliado a 9.000 (13/12/2026)

Sin workflows, sin noindex, sin secretos, sin ChatGPT. #2185 (reciprocidad) ya estaba fusionada.

## Hecho
- `PILOT_LIMIT` 4.500 -> 9.000 en `scripts/build-reading-catalogue.py` (el filtro de bloques casi idénticos de la tanda anterior se mantiene).

## Medición (catálogo completo en datos, mismo criterio que `scripts/textos_casi_duplicados.py`, umbral 0,5, k=5; texto del bloque sin HTML)
| | 4.500 | 9.000 (esta PR) |
|---|---|---|
| parejas ≥ 0,5 entre bloques | 0 | 0 |
| parejas ≥ 0,5 sinopsis + bloque | 104 | 223 |
| parejas ≥ 0,5 solo sinopsis (esas fichas) | 600 | 1.038 |
| peso del bloque, total / medio (sin comprimir) | 2,65 MB / 588 B | 5,56 MB / 617 B |
Peso añadido: +2,91 MB sin comprimir en 4.500 fichas (~0,65 KB cada una). Las parejas de sinopsis son de la sinopsis original (ya existían), no del bloque.
(La cifra de 4.500 difiere algo del informe anterior —111/507— por cómo se compone el texto en el script de medición; ambas pasadas usan el mismo script, comparables entre sí.)

## Comprobado
- Medición con el builder real (script en temporal, no incluido). Duplicados entre bloques: 0.
## No comprobado
- Build completo y tests (CI de la PR); efecto en indexación.

## Pendiente
- Tandas 15.000 y 25.127, una PR cada una tras fusionar esta.

## Prompt para continuar
«Lee `.ci/seo-piloto-isbn-9000-2026-12-13.md`. Si su PR está fusionada, sube `PILOT_LIMIT` a 15.000 midiendo igual; una PR.»
