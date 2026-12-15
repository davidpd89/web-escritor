# samuel51 - pagefind 404 en /recomendaciones/pagefind/ (2026-12-15)

## Conclusión: (c) no es un fallo. Nada pide esa ruta.

## Comprobado
- curl en producción:
  - `/pagefind/pagefind.js` 200 (text/javascript), `/pagefind/pagefind-entry.json` 200, `/pagefind/pagefind-ui.js` 200.
  - `/recomendaciones/pagefind/pagefind.js`, `pagefind-entry.json` y `pagefind-ui.js`: 404.
- Las únicas referencias a `pagefind.js` en HTML/JS/MJS del repo son `import("/pagefind/pagefind.js")` / `import('/pagefind/pagefind.js')` (ruta absoluta en la raíz, que da 200). `assets/assistant.js:240` es una de ellas. Ninguna usa `recomendaciones/pagefind`.
- `https://davidportodiaz.com/recomendaciones/` no contiene ninguna referencia a pagefind. Su buscador carga `indice-catalogo.json?v=...`.
- Pagefind lo genera `scripts/build-pagefind-index.py` y se publica en la raíz `/pagefind/`.

## Causa del 404
La sondeó la QA de samuel50 como ruta relativa a `/recomendaciones/`. No es una dependencia real de ninguna página. No se cambia código.

## Pendiente
- No pude leer `.ci/samuel50-qa-vivo-2026-12-15.md`: no está en origin/main, así que no sé si la QA lo marcó como fallo. Si ese chequeo está en un script de QA, debería sondear `/pagefind/` en vez de `/recomendaciones/pagefind/`. Ese script no está en main.
- No toqué workflows ni Cloudflare.
