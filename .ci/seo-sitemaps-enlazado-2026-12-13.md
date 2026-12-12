# SEO: sitemaps en lotes, enlazado interno y piloto (13/12/2026)

Sin workflows tocados, sin secretos, sin ChatGPT.

## Hecho
- Paso 1, PR #2180 (`seo/sitemaps-lotes`): `MAX_URLS` 40.000 -> 2.000 en `scripts/build-sitemap.py`. Los 4 hijos grandes
  (libros-l, libros-e, autores, libros-c) pasan a `-2`, `-3`... El índice ya llevaba el lastmod más reciente de cada hijo
  (omitido si no hay fecha real). Prueba nueva en `tests/test_sitemap_lector_unico.py` (pasa en local).
- Paso 2, medición: build completo de `origin/main` (25.127 libros) frente a lo mismo con `RELATED_WEAK` 2 -> 3,
  medido con `scripts/medir-enlaces-fichas.py`. Resultado idéntico en ambos: 0 huérfanas, 0 inalcanzables, profundidad
  máx. 3, 5.712 libros con 1 entrante, entrantes 1/3/1593, 0 noindex. Subir `RELATED_WEAK` no cambia nada, así que
  no se abre PR (sería un cambio sin efecto). La condición «0 huérfanas» ya se cumple en main.

## Comprobado
- Test nuevo del sitemap: pasa. `test_el_sitemap_publicado_es_un_indice_completo` falla en local porque necesita el
  sitemap generado por el build de CI (ya fallaba antes).
- Medición antes/después de enlazado: hecha (arriba).

## No comprobado / pendiente
- #2180: CI obligatoria aún pendiente al cerrar; hay un `esperar_requeridos.py 2180 --fusionar` en segundo plano
  (plazo 120 min) que la fusionará en verde. Nadie ha verificado que haya fusionado.
- Paso 3 (ampliar el piloto por ISBN por tandas de ~3.000, con duplicados y peso antes/después): NO empezado; va
  encadenado a #2180 fusionada. Una tanda por PR, en sesión nueva.
- Subir de verdad los 5.712 libros con 1 entrante exige cambiar el algoritmo (la reciprocidad actual está limitada a
  libros con >= 3 entrantes que puedan ceder hueco); no se ha probado.
- Paso 4: no existe worktree `seo-piloto` (la rama `feat/seo-piloto-isbn` sigue en local y en origin; no se ha borrado).

## Procesos
- Cerrados: builds y worktrees temporales de medición. Sigue activo: el vigía de #2180 (mío) y el vigía de #2179 (ajeno).

## Prompt para continuar
«Lee `.ci/seo-sitemaps-enlazado-2026-12-13.md`. Comprueba si #2180 está fusionada. Si sí, amplía el piloto ISBN
(`PILOT_LIMIT` 1.500 -> 4.500) midiendo duplicados con `scripts/textos_casi_duplicados.py` y peso antes/después; una PR.»
