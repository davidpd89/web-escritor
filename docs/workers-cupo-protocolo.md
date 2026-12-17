# Protocolo de cupo de Cloudflare Workers (plan Free)

Objetivo: que la web no vuelva a caer por el error 1027 (cupo diario de Workers agotado) y que siga en el plan gratuito.

## Por qué cayó

- En el plan Free hay **100.000 invocaciones de script al día por cuenta**. Al agotarlas, todo Worker con script responde 1027.
- Servir un **asset** (un fichero del sitio) no cuenta como invocación y no tiene límite.
- 06/12: 146.091 invocaciones. Cada ficha `/d/` ejecutaba el script de respaldo.
- 07/12: tras arreglar `/d/` en #1903, los bots que piden `/d` sin barra seguían pasando por el script. A las 07:00 UTC, ShapBot hizo 3.782 peticiones en una hora. La previsión era agotar el cupo hacia las 11:30 UTC.

## Solución (07/12): Workers sin script

`scripts/reparto_workers.py` genera Workers **solo de assets**, sin `main`. Sin script no se gastan invocaciones, así que el 1027 no puede darse. Lo que hacía el script lo hace ahora la plataforma:

| Petición | Respuesta | Quién |
|---|---|---|
| `/d/` | 200, `d/index.html` | `html_handling: auto-trailing-slash` |
| `/d` (con o sin query) | 307 a `/d/`, conserva la query | auto-trailing-slash |
| `/d/index.html` | 307 a `/d/` | auto-trailing-slash |
| `/x` (canónica desde #1936) | 200, `x.html` | auto-trailing-slash |
| `/x.html` | 301 a `/x` | `_redirects`: `/x.html /x 301` |
| `/offline.html`, `/asistente/embed.html`, `/404.html` | 200 sin redirigir (`/x` → 301 a `/x.html`) | `_redirects`, lista `rutas_publicas.CON_EXTENSION` |
| Ruta inexistente | 404 con la página 404 (noindex) | `not_found_handling: 404-page` |

- `_redirects` se genera por Worker para cada `x.html` que no es índice. Si existe `x/index.html`, `/x` se deja al directorio.
- El límite es de 2.000 reglas estáticas. Pasar de él es un error del reparto, no un recorte silencioso.
- Matriz probada con `wrangler dev` (4.164) sobre la salida real de `repartir` el 07/12.
- Cambio visible: `/d` sin barra pasa de 301 a 307. Los comprobadores (`qa/production-url-normalization.mjs` y `qa/live-security-headers.mjs`) siguen la redirección o admiten 301-308.

## Protocolo

1. **Contrato (CI).** `tests/test_reparto_workers.py::test_workers_have_no_script_so_they_cannot_spend_quota` falla si un `wrangler.jsonc` del reparto lleva `main` o el reparto deja un `.js`/`.mjs`/`.ts` junto a él. Ninguna ruta HTML puede volver a invocar un script sin que la PR se ponga roja.
2. **Presupuesto por workflow.** Los workflows que recorren producción (`postdeploy-deep-audit.yml`, comprobadores de enlaces, Lighthouse, etc.) tienen un presupuesto de **0 invocaciones**: solo piden assets. Fuera del sitio quedan los Workers aparte (asistente, que está apagado, y suscripción). El 07/12 solo los `dp-*` pasaban de 200 invocaciones por hora.
3. **Aviso.** `scripts/pulso.py` (tarea `cupo workers`, #1904) consulta `workersInvocationsAdaptive` y avisa por ntfy al pasar del umbral (80 %). El mensaje nombra el script que más gasta.
   - Medición manual por hora y script: consulta GraphQL `workersInvocationsAdaptive` agrupada por `scriptName` y `datetimeHour`. La cuenta sale de `CLOUDFLARE_ACCOUNT_ID` y el token, de la sesión de wrangler.
4. **Plan B.** Con el sitio sin script, agotar el cupo solo afecta a los Workers con script (asistente y suscripción), nunca a las páginas. Si el aviso salta, el script señalado es la causa:
   - si es un `dp-*`, alguien ha vuelto a meter un script en el reparto: revertir esa PR;
   - si es otro Worker, desactivar su ruta hasta las 00:00 UTC.

## Alternativas descartadas

- **Pasar al plan de pago** (5 $/mes): David no quiere pagar por ahora.
- ~~Reescribir los enlaces a la forma sin extensión~~: se hizo en #1936 (Search Console). El 08/12 las reglas seguían mandando `/x` a `/x.html`, así que la canónica redirigía. Ahora las genera `reglas_redirects` a partir de `scripts/rutas_publicas.py`.
- **Reglas de zona o WAF para los bots:** el token local no tiene permisos de rulesets. Además, bloquear bots no elimina la clase de fallo: cualquier tráfico a un script consume cupo.
- **`run_worker_first`:** sería lo contrario de lo que se busca, porque cada petición gastaría cupo.
