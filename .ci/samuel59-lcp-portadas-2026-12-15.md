# LCP de las portadas en vivo — samuel59 (15/12/2026)

Contexto: `.ci/samuel56-rendimiento-vivo-2026-12-15.md` (PR #2312). Las portadas se sirven desde `davidpd89.github.io` y la cabecera no hacía preconnect.

## Medición (comprobado)
Script: `MSYS_NO_PATHCONV=1 node .ci/samuel59-lcp-desglose.mjs base,preconnect [rutas]` (variantes `base|preconnect|preload|ambas`, inyectadas interceptando el HTML).
Playwright + Chromium preinstalado, UA de Chrome móvil real, 4G emulada (9 Mbps, 170 ms), CPU ×4, caché desactivada, 3 pasadas, mediana. Medidas en ms (sobre la web en vivo; el "después" es el HTML en vivo con el `<link>` inyectado, no la web ya desplegada).

| Página | Variante | LCP | TTFB | Retraso de carga | Duración de carga | Retraso de render |
|---|---|---|---|---|---|---|
| `/recomendaciones/` | antes | 1604 | 79 | 299 | 252 | 999 |
| | preconnect | 1372 | 87 | 158 | 254 | 837 |
| ficha *Pintamos* | antes | 2744 | 81 | 231 | 303 | 2128 |
| | preconnect | 1192 | 37 | 94 | 324 | 771 |
| ficha *Andrea, memorias…* | antes | 2604 | 83 | 235 | 316 | 1968 |
| | preconnect | 1212 | 27 | 93 | 340 | 751 |

Otra tanda (primera pasada, preconnect con `crossorigin`, luego descartado): base→ambas bajó la ficha *Amanecer en Bilbao* de 1952 a 1100, *Adivinanza* de 1860 a 1636 y la portada `/` de 788 a 656 (en `/` el LCP es el vídeo, no una portada: no se beneficia). `preload` de la imagen dio ~0,1–0,2 s más que `preconnect` solo en fichas (1076 vs 1244 en *Pintamos*).

- Sin redirecciones en las URL de portada (`redirect`=0; `curl -I` → 200 directo, `Cache-Control: max-age=600`).
- Tamaño: la ficha ya lleva `srcset` 320w/497w y `sizes`; la imagen es de ~21 KB (webp), no hay exceso. La duración de carga (~300 ms) no es el problema.
- El retraso de carga cae ~60 % con preconnect; el resto del LCP es retraso de render (CSS/JS con CPU ×4), fuera de este alcance.
- Los valores son de laboratorio con red emulada: el 3–13 s de Lighthouse simulado de #2312 no se reproduce en traza real (1,2–2,7 s); la mejora real es ~0,2–1,5 s, mayor en fichas.

## Cambio (comprobado)
- `scripts/templates/reading-catalogue.html.tmpl`: `<link rel="preconnect" href="https://davidpd89.github.io">` justo tras `<meta charset>`, **sin `crossorigin`** (las `<img>` sin ese atributo usan el grupo de conexiones con credenciales; con `crossorigin` abre un grupo que la imagen no reutiliza). La plantilla genera fichas, listados, autores, sellos y géneros.
- `tests/test-portadas-preconnect.py`: la plantilla lleva un único preconnect sin crossorigin y antes de las hojas de estilo; `render_book` y `render_hub` lo emiten. Pasa en local.
- No toca CSS/JS (sin bump de versión), `page-order.generated.js`, buscador, workflows ni Cloudflare.
- Se eligió preconnect y no preload de la imagen: el preload exige el `<img>` renderizado en el `<head>` (más código y riesgo en cada plantilla) por ~0,1–0,2 s extra.

## Verificaciones
- `python tests/test-portadas-preconnect.py` → ok.
- `pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py` → 34 passed.

## Pendiente (no comprobado)
- Medición tras el despliegue real (la "después" es con inyección en el HTML en vivo). Repetir el script sobre las mismas rutas cuando la PR esté en producción.
- `tests/test-reading-catalogue.py` no se pudo ejecutar en el worktree (falta `recomendaciones/index.html` generado); lo cubre la CI.
- CI no esperada (instrucción). `Cache-Control: max-age=600` de las portadas: solo anotado (hosting, GitHub Pages); preload de la imagen LCP en fichas queda como opción futura.
- Chromium: todos cerrados (`tasklist` sin chrome propio).
