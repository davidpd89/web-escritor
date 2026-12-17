# 0006 — Huella de contenido de los assets en el artefacto publicado

Estado: Aceptada
Fecha: 2026-12-10

## Contexto

Cada CSS/JS citado por la web lleva un `?v=N` que se sube a mano. Ese número aparece en 93 HTML versionados, en 24
generadores (`scripts/*.py`), en varios JS que cargan otros assets, en `TRACKED_ASSETS` de
`scripts/check-asset-versions.py` y en `scripts/asset-version-hashes.json` (el candado que obliga a subirlo cuando
cambian los bytes). Dos PR que tocan el mismo asset chocan siempre en todos esos sitios aunque su código no se
pise: #2075 tuvo 20 ficheros en conflicto solo por versiones el 10/12/2026, y cada conflicto supone un
update-branch, otra CI completa y, si se resuelve mal, el check de versiones en rojo.

La versión solo tiene que cambiar cuando cambia el contenido que recibe el visitante. Eso es justo lo que una huella
del contenido calcula sola.

Restricciones: gratis, un solo desarrollador, cupo de Actions limitado y el despliegue construido en un único punto,
`scripts/build-public-dist.py` → `build()`, que ya reescribe el dist (`reading_cover_store.apply_to_dist`).

## Alternativas

1. **No hacer nada.** Coste cero; el conflicto se repite en cada par de PR con assets y cuesta una CI por choque.
2. **Merge driver de git o script de «la versión mayor gana».** Resuelve el síntoma en local, pero GitHub no ejecuta
   merge drivers (la cola de fusión y update-branch siguen chocando) y sigue habiendo un número a mano que olvidar.
3. **Bundler con fingerprinting (Vite, esbuild, webpack `[contenthash]`).** Es la práctica estándar, pero obliga a
   renombrar ficheros (`site.3f2a.css`), a meter Node en el build de Python y a reescribir todos los generadores. El
   coste de adaptarlo es alto para un sitio estático sin bundler.
4. **Huella en el dist con el mismo nombre de fichero (elegida).** Es el patrón de Rails/Sprockets, Hugo
   `fingerprint` y Eleventy: query `?v=<hash>`. Un paso de ~150 líneas al final de `build()` reescribe cada
   `?v=<lo que sea>` que apunta a un fichero del dist por `sha256(contenido)[:10]`. Las URLs no cambian de forma y el
   service worker ya separa la caché por query.

## Decisión

`scripts/huella_assets.py` reescribe en el dist cada `?v=` local con la huella del contenido; un asset que cita
otro (JS → CSS, `@import`) se calcula con la huella del citado ya puesta, y un ciclo es un error.

## Motivo

Quita la causa del conflicto (un número decidido a mano) sin tocar el repo ni los generadores, entra en el único
punto de build que alimenta Pages y Workers, y se apaga con una variable de entorno. Las otras opciones dejan el
número manual (2) o cuestan una migración de herramientas (3).

## Consecuencias

- **Fase 1 (esta PR, cuarentena):** el dist publicado lleva huellas; el repo sigue con `?v=N` y el candado de
  hashes sigue exigiendo el bump. `HUELLA_ASSETS=0` lo apaga, y un fallo deja los `?v=N` de siempre con un
  `::warning::` sin tumbar el despliegue. Medido sobre lo versionado: 1731 referencias en 99 ficheros, 0 sin
  resolver, 1,4 s, segunda pasada sin cambios.
- **Vigilar:** que el warning no salga en `deploy-pages.yml` y que la web desplegada sirva `?v=` de 10 hex.
- **Fase 2 (PR aparte, tras unos días de despliegues sin aviso):** retirar el bump manual, el candado
  `asset-version-hashes.json` y los checks que exigen subir `?v=N` (`check-asset-versions.py`,
  `test-v1-shell-preload-parity.py`, `regenerar_pr.py`, `rebase-regenerando.py`); el repo queda con un `?v=1` fijo.
  Revisión crítica (GPT High, 10/12) para esa fase: el fallo pasa a error en vez de dejar `?v=N`; extracción
  por contexto (`html.parser`, `tinycss2`) en lugar de una regex global; inventario de lo que se carga sin
  `?v=` (imports ES de `assets/assistant*` y `analizador-capitulos*`, `modulepreload`, workers); contrato
  independiente sobre el dist dentro del job ya existente; y que el service worker revalide los assets cuya
  huella va solo en la query. Más adelante, nombres con hash (esbuild) si hiciera falta.
- Se pierde la lectura humana del número de versión en el HTML publicado; el historial está en git.

## Control automático

`tests/test_huella_assets.py`: rutas absolutas y relativas, idempotencia, transitividad JS → CSS, ciclo sin dist a
medias, externas y plantillas intactas, sin capturas parciales (`niño.js`, `%20`, `${x}`, `+2`), un nombre suelto
solo se resuelve junto al fichero que lo cita (nunca por adivinar en el dist), finales de línea conservados y que no salga
del dist. La fase 2 añadirá un check sobre el dist que falle si queda algún `?v=` local que no sea una huella.

## Fuentes

- Respuesta GPT High (Edge 9263), 10/12/2026: P0.1 «content-hash fingerprinting, quitar `?v=` manual; no merge
  driver ni script de versión mayor como solución permanente».
- Hugo, `resources.Fingerprint`: https://gohugo.io/functions/resources/fingerprint/
- Rails asset pipeline, fingerprinting: https://guides.rubyonrails.org/asset_pipeline.html
- Git, merge drivers no ejecutados por GitHub: https://docs.github.com/en/repositories/working-with-files/managing-files/customizing-how-changed-files-appear-on-github

## Fase 2 (16/12/2026): contador congelado

Hecha en parte: el `?v=` del repo ya no se sube. `check-asset-versions.py` deja de exigir hash/versión (solo vigila que
todas las referencias coincidan con TRACKED_ASSETS), `regenerar_pr.py` (que ejecuta regenerar-pr.yml) ya no sube
versiones y `build-public-dist.py` convierte un fallo de la huella en error, porque sin ella el visitante vería la
caché vieja. Efecto: editar un asset toca solo el asset, así que dos PR sobre el mismo asset se fusionan sin conflicto
de versiones (test: `tests/test_versiones_sin_choque.py`). Alternativa descartada: hash en el repo (cada edición
reescribiría igualmente todas las referencias y dos PR darían hashes distintos) y merge driver (GitHub no lo ejecuta).
Pendiente: borrar `asset-version-hashes.json`, el bump manual y `test-v1-shell-preload-parity` si lo exige; contrato
sobre el dist (ningún `?v=` local que no sea huella) y revalidación del service worker.
