# samuel77 — SEO técnico de la web publicada (2026-12-15/16)

**Resultado: 0 fallos en 1500 URLs.** No hay nada que arreglar; la PR aporta el recorrido como regresión.

## Qué se recorrió
`python qa/seo_tecnico_recorrido.py --n 1500 --seed 7` sobre https://davidportodiaz.com (sitemap: 31 513 URLs, 36 sub-sitemaps, muestra proporcional por sub-sitemap, mín. 5 cada uno). Respeta 429/Retry-After. ~6 min, 8 hilos. Solo GET/HEAD.

| Clase | Resultado |
|---|---|
| canonical a otra URL / a 404 / ausente | 0 |
| título vacío / duplicado | 0 / 0 |
| meta description vacía / duplicada | 0 / 0 |
| JSON-LD inválido; Book/Person sin name; BreadcrumbList vacío o con posiciones mal | 0 |
| og:image ausente / rota | 0 / 0 |
| URL del sitemap con noindex (meta o X-Robots-Tag) | 0 |
| indexable enlazada y fuera del sitemap (1507 enlaces internos distintos, 4 fuera, todos noindex/no-HTML) | 0 |
| cadenas de redirección / redirección dentro del sitemap | 0 |
| soft-404 (3 sondas inexistentes) | 0 |
| mismo enlace con y sin barra final | 0 |

Comprobaciones sobre el sitemap completo: sin duplicados, todo https y host canónico, sin query/mayúsculas. 5 URLs sin barra (`/autor /eventos /ferias /premios /prensa`) son coherentes: su canonical es sin barra, `/x/` hace 307 a `/x`, `/x.html` 301 a `/x`, y ningún enlace del repo usa la forma con barra ni `.html`.

Un resultado vacío podía ser un falso limpio: el recorrido imprime contadores (1507 enlaces, 4 fuera, 1505 rutas) y `tests/test_qa_seo_tecnico.py` prueba que el validador JSON-LD y el parser detectan cada clase rota.

## Cambios
- `qa/seo_tecnico_recorrido.py` (script de regresión), `tests/test_qa_seo_tecnico.py`.

## Verificado / pendiente
- Verificado: pytest (los 3 de siempre + el nuevo) 44 passed.
- Sin arreglar: nada. Límite: solo 1500 de 31 513 URLs (4,8 %); un fallo raro en las otras no se habría visto. `--n 31513` lo cubriría (~2 h).
- Sin PR de otros duplicada; no se tocó robots.txt, workflows ni Cloudflare.
