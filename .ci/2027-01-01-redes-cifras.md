# 2027-01-01 · Cifras de /redes-sociales/, Tumblr y WhatsApp

## Cambios
- Seguidores leídos hoy: Bluesky 6.049, Instagram 3.516, Mastodon 1.949, TikTok 3.086, Threads 2.039, Facebook 1.176 (Página 755 + perfil 421), X 1.024, Pinterest 9, Tumblr 6. Total 18.854.
- Facebook: `data-extra="421"` (perfil personal) se suma en `panel.js` a la cifra viva de la Página.
- Tarjetas y burbujas de Tumblr y WhatsApp; burbujas recolocadas.
- `panel.js`: «≈» solo si la cifra impresa tiene más de 15 días.

## De dónde sale cada cifra (periodo)
| Red | Visualizaciones | Interacciones | Publicaciones |
|---|---|---|---|
| Bluesky (API pública, todo) | — | 3.095 | 1.392 |
| Mastodon (API pública, todo) | — | 2.848 | 1.339 |
| TikTok (app, 365 días) | 87.900 | ~4.100 | 215 |
| Instagram (app, 90 días) | 26.859 | ~2.000 | 219 |
| Threads (web, 90 días) | 72.002 | 5.177 | 1.044 o más |
| Facebook (panel 90 días; interacciones y publicaciones solo Página, API) | 23.989 + 1.194 | 560 | 232 |
| X (perfil) | no legible sin Premium: se mantiene +13.000 | ~750 | 2.166 |
| Pinterest (hub, 30 días) | 56.040 | 1.650 | — |
| Tumblr | — | — | 17 |

## Verificado
- Navegador a 320/390/768/1280: sin scroll horizontal, sin burbujas solapadas, sin errores de consola.
- `node --test tests/test-social-*.mjs tests/test_gpt_social_reader.mjs`: 92/92.

## Fallos / pendiente
- 4 pruebas de Python no corren en el worktree (faltan páginas generadas): quedan para la CI.
- El token de la API de Threads está caducado (sesión invalidada): renovarlo.
- El refresco automático deja Threads, TikTok, Facebook y X en «pending».
- Móvil: a las 21:19 saltó «Sesión cerrada de WhatsApp: tu número ya no está registrado». Revisar.
