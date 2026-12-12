# SEO sin ver: comprobación de descubrimiento e indexación (12/12/2026)

## Comprobado (árbol materializado en worktree ia-seo, desde origin/main)
- `check-global-discoverability.py`: PASS (28 569 HTML, 28 523 indexables, 885 destinos en el mapa).
- `check-seo-meta-quality.py`: OK (calidad, unicidad, canónica y paridad OG en todo el sitio).
- `check-ai-discoverability.py`: PASS, 0 fallos (robots, sitemap, bots de búsqueda y de usuario).
- Fallos por clase: ninguno. No hay nada que arreglar en PR pequeña desde los checks.

## Estado ya conocido (ver `.ci/seo-descubrimiento-2026-12-11.md`)
- Meta de las 18 278 fichas sin sinopsis arreglada en #2108; medir efecto a 28 días en GSC (CTR por grupo).
- Sin GSC nuevo en el repo desde el 05/12 (clics 7 149, CTR 2 %, posición 8,5).

## Pendiente (decisión de David o fuera del repo)
- Enlaces «Más del autor» hacia autores de una sola ficha (visible).
- noindex por puntos para fichas pobres (contenido fino).
- og:image desde otro dominio; sin ETag/Last-Modified (Cloudflare).

## Notas de entorno
- `materializar_generados.py --asegurar` falla en un worktree ligero con sparse-checkout (excluye `assets/reading-covers/` y `recomendaciones/`, que tienen fuentes versionadas): hay que hacer `git sparse-checkout disable`. La fase Pagefind tarda más de 10 min.
- No se usó navegador ni GPT: no hizo falta criterio externo.
