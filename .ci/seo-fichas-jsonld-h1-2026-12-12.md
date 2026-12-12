# SEO de fichas: JSON-LD de saga, H1 únicos, sitemap y bucle de autores (12/12/2026)

Continúa `.ci/seo-fichas-reciprocos-2026-12-12.md`. Sin noindex, sin tocar workflows.

## Hecho
1. **#2162** (recíprocos) fusionada, 10 obligatorios en verde. Prueba `RELATED_WEAK=3` (build completo + `medir-enlaces-fichas.py`): 5.512 libros con 1 entrante, idéntico a `RELATED_WEAK=2`; huérfanos 0, profundidad 3, noindex 0. **No mejora, no se aplica.** (Lo que limita es la condición de liberar hueco, no el umbral.)
2. **#2163** fusionada: el JSON-LD de ficha ya tenía `@graph` con Book/WebPage/BreadcrumbList, Person con `@id` del autor y Offer con precio vigente. Se añade solo lo que faltaba: `@id` en Offer, `isPartOf` BookSeries y un ItemList con el orden de lectura de la saga (tomado del texto propio del autor). Validado sobre las 24.135 fichas generadas: 1 Book por ficha, ids únicos, saga con su propio item, 0 errores; 686 fichas con saga, 22.187 con Offer. `extruct` no está instalado: validación estructural propia. Test: `tests/test_book_saga_jsonld.py`.
3. **PR de H1** (esta): medido sobre las fichas generadas de main.

| duplicados (24.135 fichas) | antes | después |
|---|---|---|
| `<title>` | 0 | 0 |
| meta description | 0 | 0 |
| `<h1>` | 255 grupos / 577 fichas | 0 (618 fichas con H1 ampliado) |

   Title y meta ya eran únicos (autor incluido); no se tocan. El H1 repetía el título limpio en homónimos y ediciones; ahora, solo en esos casos, añade lo que varía en el grupo: autor, editorial, formato y, si no basta, ISBN (ej. «Coraline · Neil Gaiman»). No se usa el paréntesis de colección: arrastraba campañas de Amazon. Test: `tests/test_book_heading_unique.py`.
4. **Sitemap vs producción** (solo lectura): `build-sitemap.py` sobre fichas generadas: 30 hijos (los mismos que producción), 28.370 URLs, 0 generadas que no estén en producción. Producción 28.523: faltan 153, todas de `/editoriales/` (índice + 152 sellos); `origin/main` no tiene ficheros en `editoriales/` ni `recomendaciones/editoriales/`, así que se generan en otro paso del despliegue; no es un fallo del sitemap. Las 2 URLs de `/recomendaciones/` que faltaban en el informe anterior existen en main y en producción (base antigua).
5. **bucle_fichas de autores**: `bucle.py` (tarea «web-escritor-textos», 00:05) lanza `bucle_fichas.py` **una sola vez** con `--hours` = el 60 % del tiempo restante (14,4 h) porque `reading-publisher-texts.py` existe, pero el bucle solo ejecuta el script de autores (la tupla no incluye editoriales): termina a las 14:31 con código 0 por agotar el plazo y no se relanza hasta las 00:05. Pendientes: **2.663** autores (725 con texto publicado de 3.513); ritmo ≈105 guardados/día (más 10 «respuesta no confirmada» reintentados). Orden: Wikidata primero, más libros primero. Arreglo propuesto (no aplicado, es el worktree del usuario `wt-textos-bucle`): quitar el `left *= 0.6` o añadir editoriales a la tupla, o bucle que relance autores hasta agotar horas.

## Pendiente
- CI de la PR de H1 (en espera de auto-merge).
- Aplicar el arreglo del reparto de horas en `bucle_fichas.py` (decisión del usuario).
- Origen de los 153 `/editoriales/` en el despliegue, sin investigar.
- Hueco de recíprocos: para bajar de 5.512 habría que cambiar la regla de liberación de huecos, no `RELATED_WEAK`.

## Temporales
Worktrees `seo-weak3` y `seo-ld` (limpiar con `python scripts/worktrees.py`); build sin procesos vivos.

## Para continuar
"Lee .ci/seo-fichas-jsonld-h1-2026-12-12.md. Comprueba que la PR de H1 únicos está fusionada; si no, arregla el rojo real."
