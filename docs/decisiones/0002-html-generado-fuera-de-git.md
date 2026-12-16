# 0002 — HTML generado fuera de git: corte por fases sobre la cadena que ya existe

Estado: Aceptada
Fecha: 2026-12-07

## Contexto

- **Tamaño.** El repo pesa unos 3,5 GB. Casi todo es HTML generado y versionado: unas 18 000 fichas en
  `recomendaciones/libros/`, editoriales, sitemaps, `mapa-del-sitio`, `assets/page-order.generated.js` y
  `data/content-registry.json`.
- **Coste de cada carga.** La carga nocturna sube miles de ficheros en su PR de datos, y cada avance de main repite
  unos 75 min de CI. Los checkouts lentos, como el de amazon-audit (más de 1 h), y la presión sobre el espacio
  vienen de ahí.
- **Plan previo.** Era la fase 5 de `docs/arquitectura-catalogo/02-rediseno.md`, con sus riesgos en la sección 8.
  Ese documento está en la PR de informes #1714, aún sin fusionar.
- **Lo que ya existe** (inventario del 07/12):
  - **Cadena única de builders:** `scripts/materializar_generados.py`, con `GENERADOS`, `FUENTES` y el cierre de
    imports vigilado por `tests/test_materializar_generados.py`.
  - **Interruptor del corte:** `TESTIGO = assets/page-order.generated.js`. Si el testigo está versionado, el
    checkout trae lo generado. Si no, `--asegurar`, la acción `materializar` y `arbol_publicado.py` lo construyen
    (con caché por huella de las fuentes).
  - **Despliegue:** `deploy-pages.yml` ya construye todo desde las fuentes con `construir-como-despliegue`, es decir
    con `materializar_generados.py --solo-construir`. No empaqueta el checkout.
  - **Pagefind:** ya salió de git (primer paso del corte).
  - **Paridad:** cada builder tiene `--check`, que compara lo versionado con lo que construiría, y corre en la CI de
    cada PR. Por tanto, cada PR verde ya demuestra que lo reconstruido coincide con lo versionado.
  - **QA:** los 39 workflows que arrancan `scripts/qa_static_server.py` o empaquetan el sitio materializan antes.
    Lo comprueba ahora `tests/test_corte_generados.py`.
  - **La carga:** sube con `git add --all`. Con lo generado en `.gitignore`, su PR llevará solo datos sin cambiar
    código.
- **Ronda GPT B** (07/12, High y búsqueda web). Recomienda:
  - construir en CI y desplegar un artefacto inmutable;
  - cuarentena con paridad byte a byte;
  - 5–10 cargas buenas seguidas;
  - `git rm --cached` y `.gitignore`;
  - `filter-repo` más tarde y sobre una copia.

  Su aviso de que `filter: blob:none` anula `sparse-checkout` en `actions/checkout` se comprobó falso en el log
  del run 47800769947: el sparse se aplica después del fetch.

## Alternativas

1. **No hacer nada.**
   - Coste: 0.
   - Riesgo: el repo crece con el catálogo, cada carga pesa más y el checkout y el espacio siguen siendo el cuello.
   - Se descarta.
2. **Git LFS o un repo aparte para el HTML.**
   - LFS tiene un cupo gratuito de 1 GB, que no alcanza.
   - Un repo aparte duplica escritores y despliegues y mantiene el mismo crecimiento.
   - Se descarta.
3. **Generador estático completo** (Eleventy, Hugo, Astro).
   - Obliga a rehacer las plantillas y los builders, que ya funcionan y tienen tests.
   - Contradice «estabilizar, no rehacer».
   - Se descarta.
4. **Corte sobre la cadena actual.** Lo generado deja de versionarse; CI y despliegue lo materializan con la cadena
   que ya existe, como hace cualquier sitio estático con «build en deploy»: GitHub Pages con
   `upload-pages-artifact` y Cloudflare Workers Static Assets.
   - Coste: bajo, porque casi todo está hecho.
   - Riesgo: algún consumidor que lea el checkout sin materializar. Lo cubre el test nuevo, y si se escapa alguno,
     la cadena tiene el testigo para volver atrás.

## Decisión

Alternativa 4, por fases. Cada fase es una PR reversible:

1. **Hecho:**
   - Pagefind fuera de git.
   - Despliegue desde las fuentes.
   - Interruptor `TESTIGO`.
   - QA materializa (control: `tests/test_corte_generados.py`).
2. **Sin condición previa** (revisado el 07/12). La espera a «5 cargas verdes» era una regla propia que bloqueaba
   lo mismo que el corte arregla: congelar main durante la carga, «Espera a la carga» y los StaleMerge existen solo
   porque la PR de datos lleva HTML. Repos de referencia con el mismo patrón (build en deploy) no versionan lo
   generado ni congelan main. Se corta ya; la vuelta atrás es revertir una PR.
3. **Corte**, en una sola PR fusionada fuera de una carga:
   - `git rm -r --cached` de `GENERADOS` (unos 23 000 ficheros, testigo incluido) y esas rutas a `.gitignore`. Las
     tres páginas de `recomendaciones/` escritas a mano (`A_MANO`) siguen en git; `data/content-registry.json` y
     `mapa-del-sitio/index.html` también (contenido a mano que un builder reescribe: `REGENERADOS_VERSIONADOS`);
   - fuera la congelación de main (`congelar_main.py`, sus pasos en la carga y en el reaper) y el job «Espera a la
     carga» de la puerta: tras el corte no protegen nada;
   - la caché de la acción `materializar` lleva el día de Madrid en la clave (los builders lo leen), y los jobs que
     materializan tienen +10 min de margen para la caché fría;
   - la CI de esa PR ya corre en modo «tras el corte»;
   - `asegurar`, `materializar` y `arbol_publicado` construyen lo generado.
4. **Observación**, 7 noches:
   - la carga sube solo datos;
   - el despliegue publica el mismo árbol; se compara el número de rutas y el sitemap con el último despliegue
     anterior al corte;
   - la QA no pasa en vacío.
5. **Opcional:** reescribir la historia (`git filter-repo`) sobre una copia y solo si el tamaño del clon sigue
   siendo un problema. Rompe los clones y worktrees existentes, así que exige decisión aparte.

**Vuelta atrás** en las fases 3 y 4: revertir la PR del corte. El testigo vuelve a estar versionado y todo se
comporta como antes.

## Motivo

Es la única alternativa que no rehace nada. La cadena del corte ya está escrita, probada y usada por el despliegue
y la QA. Lo que queda es dejar de versionar y vigilar.

## Consecuencias

- Las PR de datos de la carga pasan de miles de ficheros a solo `data/`. Menos CI por avance de main y checkouts más
  rápidos.
- Ningún job puede leer HTML del checkout sin materializar. El test lo exige para los que sirven el sitio.
- **Tests de contratos.** 65 de los 69 tests que nombran rutas de `recomendaciones/` no materializan por su cuenta
  (recuento del 07/12). En CI no importa: `required-merge-gate.yml` y `main-contratos.yml` pasan por la acción
  `materializar` antes de la suite. En local, tras el corte, hay que lanzar antes
  `python scripts/materializar_generados.py --asegurar`, que construye solo si cambiaron las fuentes.
- **Consumidores que hay que vigilar en la fase 4** (sección 8 del rediseño):
  - el RSS de Pinterest, que lee HTML renderizado;
  - Telegram, que lee el catálogo de main, no el SHA desplegado;
  - `radar-clock-refresh`, otro escritor de main.
- El histórico de git conserva el HTML antiguo hasta la fase 5. El clon no adelgaza, pero deja de crecer.

## Control automático

- `tests/test_corte_generados.py`: todo workflow que sirve o empaqueta el sitio materializa antes.
- `tests/test_materializar_generados.py`: las fuentes son el cierre de los builders.
- Los `--check` de los builders en la CI: paridad de lo versionado mientras siga en git.
- Lección `generado-sin-materializar` en `config/lecciones/<id>.json`.

## Fuentes

- `docs/arquitectura-catalogo/02-rediseno.md`, fase 5 y sección 8 (riesgos de migración).
- Ronda GPT B del 07/12/2026 (High y búsqueda web), resumida en el informe `.ci/` del día.
- Workflows de GitHub Pages personalizados: https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages
- Cloudflare Workers Static Assets: https://developers.cloudflare.com/workers/static-assets/
- git filter-repo: https://github.com/newren/git-filter-repo
