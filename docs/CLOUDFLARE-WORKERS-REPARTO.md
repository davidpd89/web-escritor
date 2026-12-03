# Reparto del sitio en Cloudflare Workers Static Assets

GitHub Pages admite como máximo 1 GB por sitio. El catálogo de lecturas crece, así que `deploy-pages.yml`
publica además el mismo artefacto repartido entre varios Workers que solo sirven assets. Las URL son
idénticas, el coste es cero (un Worker que solo sirve assets no consume invocaciones) y todo se despliega
desde Actions.

## Cómo funciona

- El plan está en `config/workers-reparto.json`: host, zona, Worker núcleo, prefijo de los fragmentos y
  umbrales de ficheros. Workers Free admite 20.000 ficheros por versión; el máximo del plan es 19.500.
- `python scripts/reparto_workers.py planificar --dist dist --escribir` vuelve a calcular los fragmentos
  cuando el núcleo supera `objetivo_ficheros`. Divide la carpeta que tiene más hijos directos en lotes
  consecutivos.
- `repartir` genera un proyecto wrangler por Worker en `$RUNNER_TEMP/workers`. Cada fichero va a todos los
  Workers que sirven alguna de sus URL. El núcleo lleva el dominio personalizado (`plan.host`); cada
  fragmento recibe rutas de zona `host/prefijo*`, y la ruta más específica gana a la del dominio
  personalizado.
- `desplegar` sube primero los fragmentos y después el núcleo. Luego sincroniza las rutas por API con un
  `PUT` que cambia de dueño sin dejar hueco, y por último borra los fragmentos huérfanos: scripts con el
  prefijo que no están en el plan y no tienen ruta.
- Los nombres de los fragmentos salen de un hash de sus prefijos. Cuando se vuelve a planificar se crean
  Workers nuevos, y los viejos siguen sirviendo hasta que se mueven las rutas.
- Si faltan `CLOUDFLARE_API_TOKEN` o `CLOUDFLARE_ACCOUNT_ID`, los pasos se saltan y terminan con código 0.
  Mientras `bloqueante` sea `false`, los errores salen como `::error::` y no tumban el despliegue de Pages.

## Token de CI

Es un token de usuario llamado «web-escritor CI: Workers reparto (deploy-pages)» y está guardado en el
secreto del repositorio `CLOUDFLARE_API_TOKEN`. El ID de cuenta está en `CLOUDFLARE_ACCOUNT_ID`.

| Ámbito | Permisos |
| --- | --- |
| Cuenta | Workers Scripts: Edit; Account Settings: Read |
| Zona davidportodiaz.com | Workers Routes: Edit; Zone: Read; DNS: Edit |
| Usuario | Memberships: Read; User Details: Read |

Para rotarlo, crea uno nuevo con los mismos permisos (dash → My Profile → API Tokens), ejecuta
`gh secret set CLOUDFLARE_API_TOKEN` y borra el anterior.

## Estado actual (27/11/2026): espejo en staging

- `piloto.davidportodiaz.com` tiene `noindex` y `bloqueante: false`. El humo del repo
  (`tests/test-staging-smoke.mjs`) pasa con la release exacta, y 55 muestras aleatorias son idénticas byte
  a byte a producción.
- Hay 4 Workers (núcleo y 3 fragmentos) con 50 rutas.

## Corte del apex (cuando Pages se acerque al límite)

El humo de Workers toma el host y el bloqueo del plan, y con `bloqueante: true` la falta de credenciales hace
fallar el despliegue y el humo. Así, el corte se hace cambiando el plan.

1. `www` (se puede hacer antes del corte; hecho el 02/12): sin CNAME a `davidpd89.github.io`, un registro proxied
   `AAAA 100::` y una Redirect Rule «www → apex» 301 que conserva la ruta y la query.
2. En `config/workers-reparto.json` pon `host: "davidportodiaz.com"`, `noindex: false` y `bloqueante: true`.
   Fusiona. El despliegue sube primero los fragmentos; justo antes del núcleo, `liberar_host` borra los registros
   A/AAAA/CNAME del host que no son de un Worker (los A del apex hacia GitHub), y el dominio personalizado del núcleo
   crea el suyo. Hueco de segundos, sin tocar DNS a mano. Si el núcleo no llega a desplegarse, `reponer_host`
   vuelve a crear los registros borrados y el sitio sigue en Pages (02/12; antes era un paso manual que dejaba el
   sitio caído hasta el despliegue).
3. Nada más que tocar: con `host` igual a `zona` y `bloqueante: true`, `deploy-pages.yml` (paso «Hosting
   primario») hace que Workers bloquee y Pages pase a respaldo sin freno, y `presupuesto_sitio.py` deja de fallar
   por 900 MB y quita el freno de espacio de la carga (02/12). Si un Worker pasa de `maximo_ficheros`, `repartir`
   replanifica ese despliegue y avisa para versionar el plan.
4. Comprueba el humo con `SITE_BASE_URL=https://davidportodiaz.com`, mira las cabeceras sin `noindex` y
   revisa Search Console.

## Vuelta atrás

- Para quitar el espejo, deja el host en el piloto, o borra los secretos y los pasos se saltan solos.
- Tras el corte: repón los registros A del apex a GitHub Pages (185.199.108-111.153) y el CNAME de `www`,
  quita el dominio personalizado del Worker núcleo y **borra las rutas `davidportodiaz.com/*` de los
  fragmentos** (dash → Workers Routes); si el apex queda proxied, esos prefijos seguirían sirviéndose desde
  los Workers. Devuelve el plan al piloto (`host`, `noindex: true`, `bloqueante: false`): el workflow vuelve solo a Pages
  primario y Workers espejo. Con el apex otra vez en Pages vuelve a aplicar el límite de
  1 GB.
