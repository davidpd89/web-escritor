# Ronda 90 (samuel90): PWA, consentimiento y formularios — 2026-12-16

Script: `qa/pwa-formularios-recorrido.mjs [local|publicada]` (informe en `qa-artifacts/`). Chromium sin opciones, `deviceScaleFactor` 1.

## Comprobado
- Service worker: se registra y queda listo en local y en la publicada (caché `david-porto-pwa-v18-static`, scope `/`), sin errores de consola ni 4xx/5xx.
- Sin red, `/cuaderno/` ya visitado muestra la página offline (local y publicada).
- Manifest: iconos y 4 atajos responden 200; `start_url` dentro de `scope`.
- Consentimiento: no hay banner de cookies por diseño (analítica sin cookies solo en el dominio publicado). En local cero peticiones a terceros. Lo que casaba con «cookie/consent» era la nota «Al enviar tu email, aceptas la política de privacidad».
- Formularios (todas las páginas con index.html locales + 6 de la publicada): campos con nombre accesible (salvo el honeypot, oculto a propósito), botones con `type`, ningún formulario de email por GET salvo el de abajo.
- Newsletter (`/`, `/cuaderno/`): email inválido por Enter → «Introduce un email válido.»; Enter+Enter+clic → un solo POST.
- 60 fichas de la publicada repartidas por `sitemap-libros-a.xml`: sin errores de consola, sin 4xx/5xx, sin desbordamiento horizontal.

## Fallos
| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| La franja «Novedades» de la home (`#newsletter-form-home-yale`) se envía por GET | `document.getElementById('newsletter-form-home-yale').method` → `get` | `assets/v1-home-editorial-v3.js` crea el `<form>` sin `method`; si el JS de envío no se ata, el email acaba en la URL, el historial y el Referer. El test existente solo miraba HTML estático | `form.method = 'post'`; bump `v1-home-editorial-v3.js` 14→15 y `v1-shell.js` 50→51 (lo referencia) | `tests/test-newsletter-js-forms-no-get.py` (falla sin la línea, pasa con ella; cubre cualquier form de newsletter creado por JS) |

## Sin arreglar / notas
- Home: la intro (`data-intro`) deja `main` en `inert` hasta pulsar «Entrar» (o 9,6 s): es diseño aprobado, no se toca.
- `script.js` (home/cuaderno/explore) no marca `aria-invalid` ni mueve el foco al email inválido, a diferencia de `newsletter-general.js`; el mensaje sí se anuncia (`role=status`). Pendiente, mejora menor, no probada con lector de pantalla.
- No se probó contacto/filtros de catálogo con envío real: las fichas/catálogo las cubren las rondas 70/71/76 (PR abiertas #2336 etc.).
- `scripts/check-asset-versions.py` no corre entero en el worktree ligero (faltan páginas generadas); lo valida CI.
