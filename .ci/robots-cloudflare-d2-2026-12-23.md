# Robots y Cloudflare para posicionamiento (D2, 23/12/2026)

Encargo: David delega la decisión de robots/Cloudflare («el mejor posicionamiento del mundo»).
Rama `ci/robots-cloudflare-posicionamiento`.

## Inventario (medido el 23/12, ~02:00 UTC)

- **robots.txt del repo**: `User-agent: * Allow: /` y grupos `Allow: /` para OAI-SearchBot, ChatGPT-User, GPTBot,
  PerplexityBot, Applebot-Extended, ClaudeBot, Claude-SearchBot, Claude-User y Google-Extended. Sin Disallow.
  (Las «/busquedas vetadas» del encargo son las del robots de todostuslibros, `scripts/catalogo_amazon.py`, no
  las nuestras: aquí no había nada que reabrir.)
- **Lo que sirve Cloudflare**: antepone el *managed robots.txt* (AI Crawl Control): un preámbulo legal de Content
  Signals y `User-agent: * / Content-Signal: search=yes,ai-train=no,use=reference`, más `Disallow: /` para 32
  agentes: Amazonbot, Applebot-Extended, Bytespider, CCBot, ClaudeBot, Diffbot, Google-Extended, GPTBot,
  meta-externalagent, GoogleOther, Baiduspider, PetalBot, cohere-ai, MistralAI-Training, KimiBot… Nuestro
  robots va detrás, así que GPTBot/ClaudeBot/Google-Extended/Applebot-Extended tenían a la vez `Disallow` y `Allow`.
  Copia en `tests/fixtures/robots-cloudflare-gestionado-2026-12-23.txt`.
- **Bloqueo HTTP** (user-agent falsificado desde una IP no verificada): **403 «Your request was blocked.»** para
  GPTBot, ClaudeBot y Amazonbot (es «Block AI bots»). 200 para Googlebot, bingbot, OAI-SearchBot, ChatGPT-User,
  PerplexityBot, Claude-SearchBot, Applebot, meta-externalagent, DuckDuckBot y YandexBot, en la portada, en
  /recomendaciones/ y en una ficha de libro. Sin desafíos (`cf-mitigated` vacío).
- **Redirects**: http→https 301 y www→apex 301; `/seccion` → `/seccion/` 307 (Workers static assets,
  `auto-trailing-slash`; enlaces, canónicas y sitemap ya llevan barra). `http://www…/robots.txt` da 200 con
  solo el bloque gestionado (lo intercepta Cloudflare antes de la redirección).
- **API de Cloudflare**: no hay token en `.env`/`.env.local` (solo `CLOUDFLARE_ACCOUNT_ID`). El OAuth local de
  wrangler (`zone:read`) lee la zona (plan Free) pero da *Authentication error* en `bot_management`, settings y
  rulesets. `CLOUDFLARE_API_TOKEN` existe como secreto de Actions (no se puede leer y no toco workflows).
  **No se pudo leer ni cambiar nada del panel.**
- El runbook (`docs/CLOUDFLARE-ZONE-CDN-SECURITY-RUNBOOK.md` 8.3 y 8.4) ya pedía «Bot Fight Mode OFF» y «Block AI
  Bots: no activar». En producción, «Block AI bots» y el managed robots están activos, en contra del runbook.

## GPT

**No se hizo.** El Edge de ChatGPT (puerto 9263) estaba apagado (ECONNREFUSED) y la norma prohíbe tocar ese Edge.
Decidí con los datos medidos y con la documentación que ya conocía. Verifiqué en la fuente un solo dato:
developer.amazon.com/amazonbot (14/12/2026) documenta Amazonbot (mejora de productos y entrenamiento), Amzn-SearchBot
(búsqueda y Alexa, sin entrenamiento) y Amzn-User (peticiones de usuarios). Queda pendiente la doble ronda con
GPT High (ver abajo).

## Decisión

1. **Abrir a todo buscador y a todo agente de respuesta de IA**, y también a los crawlers de entrenamiento que
   tienen producto propio: dan conocimiento del autor y de sus libros en las respuestas sin búsqueda, y además
   Google-Extended controla el grounding de Gemini, Amazonbot alimenta Alexa/Rufus (Amazon es la librería) y
   meta-externalagent, Meta AI. Google-Extended no afecta a Google Search (AI Overviews y AI Mode dependen de
   Googlebot).
2. **Sin Disallow**: no hay rutas privadas. Los bots sin interés (Bytespider, CCBot, SEO…) quedan en el comodín,
   sin grupo propio: no se abren a propósito ni se vetan.
3. **Content-Signal propio** en todos los grupos: `search=yes, ai-input=yes, ai-train=yes`.
4. **Mientras siga el bloque gestionado**, nuestros grupos `Allow: /` para los mismos agentes lo neutralizan según
   RFC 9309 (2.2.1: se juntan los grupos del mismo agente; 2.2.2: a igual longitud gana Allow; Google lo aplica así).
   Pero el 403 de «Block AI bots» no se arregla desde robots.txt: hay que cambiar el panel.

## Aplicado en el repo

- `robots.txt`: un grupo con 21 agentes explícitos (4 buscadores, 11 de respuestas o visitas pedidas por usuarios
  de IA y 6 de entrenamiento), sin comentarios ni huecos dentro (los analizadores antiguos cortan ahí), y el
  comodín, ambos con `Content-Signal` y `Allow: /`. Sitemap y llms se mantienen.
- `scripts/robots_politica.py`: la política (agente → motivo) y un evaluador RFC 9309. `--produccion` evalúa el
  robots servido (con el bloque de Cloudflare) y el código HTTP por agente.
- `tests/test_robots_politica.py`: falla si un agente útil queda bloqueado en una ruta clave, si pierde su grupo
  explícito, si aparece cualquier Disallow, si falta el Content-Signal, si hay huecos dentro de un grupo o si el
  bloque gestionado de Cloudflare (fixture) gana a nuestros grupos.
- `docs/CLOUDFLARE-FINAL-OPTIMIZATION-ADDENDUM.md`: sustituida la línea «no añadir Content-Signal sin decisión
  humana» por la decisión.

## Verificado

- `pytest tests/test_robots_politica.py` (9 pasan), `test_robots_cloudflare.py`, `check-ai-discoverability.py`
  PASS, `robots_politica.py` 0 fallos, los 4 de la puerta rápida (54 pasan), `test_scripts_sin_salida_al_importar`,
  `test_rutas_publicas`, `test_reading_texts_aligerar`, `test_ai_discoverability_hubs`,
  `test-public-artifact-contract`, `test-sitemap-robots-attribute-permutations-zone`.
- `test-root-discovery-regression`, `test-sitemap-robots-published` y `test-machine-authority` no se pudieron
  correr en local porque falta `sitemap.xml`, que es generado y el worktree parcial no lo tiene. Su parte de
  robots la revisé a mano y es compatible. Los cubre Actions.
- `puerta_previa.py` elige más de 50 contratos: el resto lo cubre Actions.
- `robots_politica.py --produccion` antes de desplegar: 6 fallos (Amazonbot y meta-externalagent vetados por el
  bloque gestionado, `ai-train=no`, y 403 para GPTBot, ClaudeBot y Amazonbot).

## Pendiente: pasos exactos en el panel de Cloudflare (zona davidportodiaz.com, plan Free)

Hace falta alguien con acceso al panel, o un token con *Zone Settings: Edit* + *Bot Management: Edit*:

1. **AI Crawl Control → Crawlers** (o *Security → Settings → Bot traffic*): «Block AI bots» → **Do not block
   (allow crawlers)**. Quita los 403 a GPTBot, ClaudeBot y Amazonbot.
2. **AI Crawl Control → robots.txt** («Manage your robots.txt» / «Instruct AI bot traffic with robots.txt»):
   **Off**. Así se sirve solo nuestro robots.txt, sin `ai-train=no` ni los 32 vetos (incluidos Baiduspider,
   PetalBot y GoogleOther).
3. **Security → Settings → Bot Fight Mode**: **Off**, como pide el runbook 8.3. En Free no se puede exceptuar y
   desafía a clientes automatizados legítimos; no se pudo leer cómo está.
4. Opcional: **Caching → Configuration → Crawler Hints: On** (avisa a IndexNow/Bing de los cambios).
5. Comprobar: `python scripts/robots_politica.py --produccion` debe dar 0 fallos, después del despliegue y del
   cambio de panel.

La 307 de barra final se queda como está: las URL internas ya llevan barra y una Redirect Rule no aporta. Revisable.

## Otros pendientes

- Doble ronda con GPT High cuando 9263 esté levantado. Pregunta preparada (inventario y preguntas A–E) para
  validar la lista de agentes y la decisión sobre `ai-train`.
- CI de la PR: no se esperó (norma).
