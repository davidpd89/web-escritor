# Fase 0b — Inventario de compatibilidad (medido 2026-11-09)

Objetivo de la fase: poder sacar de git el HTML generado (fase 5) sin romper consumidores, y que ningún escritor
automático de `main` pise a otro. Este documento lo **mide**; no da nada por hecho.

## 1. Cuánto pesa lo generado en git

| Ruta | Ficheros | Tamaño |
|---|---:|---:|
| `recomendaciones/**` | 3 206 | 139,4 MB |
| `pagefind/*` | 3 503 | 8,3 MB |
| `editoriales/**` | 152 | 5,3 MB |
| `sitemap*.xml`, `mapa-del-sitio/`, `assets/page-order.generated.js` | 3 | 1,4 MB |
| **Total** | **6 864 de 15 224 (45 %)** | **~154 MB** |

Esto explica la mayor parte del coste de cada cambio. Dos ramas que regeneran chocan en estos ficheros aunque el
código no choque (de ahí `scripts/rebase-regenerando.py`). Además, cada checkout de CI y cada worktree local copia
~154 MB, y cada avance de `main` invalida las PR abiertas.

## 2. Escritores automáticos de `main`

| Escritor | Cómo fusiona | Grupo de concurrencia | Horario |
|---|---|---|---|
| Carga nocturna `reading-catalogue-sync.yml` | `publish-reading-refresh.py` → `publish_generated` | `reading-catalogue-intake` | 00:17 UTC + encadenadas |
| Radar `radar-clock-refresh.yml` | `publish-radar-refresh.py` → `publish_generated` | `refresh-radar-clock` | 22:20/23:20 + 01:50 y 04:20 UTC |
| Atlas `refresh-atlas-directory.py` | `publish_generated` | — | — |
| Seguidores RRSS (`chore(social)`) | push directo | — | ~05:14 y ~23:14 Madrid |

**Hallazgo:** grupos distintos, así que nada los serializa. El 2026-11-09 el radar fusionó #1239 a las 02:12 UTC en
mitad de la carga, y cada avance de `main` le repite unos 75 min de CI.

**Arreglo por método (rama `fix/escritores-ceden-a-la-carga`):** `publish_generated(…, ceder_a=CARGA)`. Radar y
atlas esperan a que no haya ninguna `reading-catalogue-sync` en curso antes de fusionar, sin contar su propia
ejecución. Si vence el plazo, la PR queda abierta y la fusiona el siguiente cron de respaldo. La carga no cede ante
nadie. Pendiente: el push de seguidores RRSS también avanza `main`, así que debe ceder igual o salir de `main`.

## 3. Consumidores del HTML versionado

Ficheros que mencionan cada ruta (`git grep -l -F`):

| Ruta | Workflows | Scripts | Tests |
|---|---:|---:|---:|
| `recomendaciones/` | 11 | 27 | 61 |
| `pagefind` | 12 | 18 | 33 |
| `editoriales/` | 10 | 15 | 22 |
| `sitemap` | 18 | 29 | 52 (+ `service-worker.js`) |
| `mapa-del-sitio` | 10 | 11 | 17 |
| `page-order.generated` | 8 | 5 | 4 |

- **37 workflows** sirven el checkout con `python -m http.server`: dan por hecho que el HTML está en el árbol.
- **Deploy** (`deploy-pages.yml`) ya empaqueta `.preview-dist` con `build-public-dist.py`. También sella la
  identidad exacta (`_release/<sha>.json`, `stamp-release-identity.py`), lo que ya sirve como manifiesto de
  publicación.
- **Telegram** (`reading_telegram_worker.py`) lee `data/` de `main`, no el HTML. Puede anunciar antes del deploy.
  Para evitarlo, comprobar `_release/<sha>.json` en producción antes de anunciar.

## 4. Plan concreto para sacar lo generado de git (orden de PR)

**Medición (2026-11-09, local, worktree limpio de `f5b3afd699`):**

| Builder | Tiempo |
|---|---:|
| `build-reading-catalogue.py` | 91 s en reposo (392 s con la puerta corriendo a la vez) |
| `build-editoriales.py` | 23 s |
| `build-page-order.py` | 24 s |
| `build-site-shell.py` | 31 s |
| `build-sitemap.py` | 6 s |

Pagefind no está medido. Lo más importante: **la diferencia con lo versionado es 0 ficheros**, así que los
builders son deterministas y lo versionado se puede reconstruir exactamente. Pero ~8 min por workflow multiplicado
por 37 no es viable. Hay que construir una vez y reutilizar:

1. **`scripts/materializar_generados.py`** (hecho en `fix/escritores-ceden-a-la-carga`, `d4821f8932`): la cadena de
   builders como única fuente, ya usada por `rebase-regenerando` y `merge-main`. Arregla dos fallos de método: las
   fichas nuevas no se registraban antes de site-shell y Pagefind (leen `git ls-files`), y `merge-main` daba por
   generado todo `recomendaciones/`. La carga (`refresh-reading-catalogue.assemble`) también lo usa (`37ef8dd357`),
   con su `git add` intermedio como gancho `antes_de_indexar`.
2. **Acción compuesta `.github/actions/materializar`** (hecha en #1254, con el trinquete): usa `actions/cache` con la clave
   `hashFiles(data/**, scripts/build-*.py, plantillas)`. En el caso normal es un acierto de caché de segundos; si
   falla, construye y guarda. Se añade antes del `http.server` en los 37 workflows, con un test que impida un
   workflow con `http.server` sin la acción.
   Perfil de `build-reading-catalogue.py` hecho: en reposo tarda 91 s y el tiempo se va en E/S (~25 000 aperturas de
   fichero en Windows). Cachear el trabajo repetido por ficha (categorías, próximos) no cambió el tiempo real (91→90 s)
   y se descartó. Lo que ahorra es no reconstruir (caché) y, en CI, Linux.
3. **Tests que leen el HTML generado** (hecho en `feat/materializar-antes-de-la-suite`, `91f6b6300d`): en lugar de
   reescribir ~75 tests para que construyan cada uno en un directorio temporal, la suite materializa **una vez**
   antes de correr. `materializar_generados.asegurar()` no hace nada mientras lo generado esté versionado. Tras el
   corte, construye solo si cambió la huella de las fuentes (`FUENTES`, la misma lista que la clave de caché de la
   acción, comprobado por un test). La puerta local lo llama antes de la suite y en el árbol de `origin/main` del
   `--baseline`. En CI lo hará la acción `materializar` al adoptarla en los workflows.
4. **Deploy y adopción** (hecho en `feat/deploy-materializa`, `a419f051e2`, sobre #1255): `scripts/adoptar_materializar.py`
   pone la acción antes del primer paso que sirve el árbol o construye la distribución (40 workflows, deploy incluido,
   y el árbol «antes» de IndexNow). La acción usa `--asegurar`: no construye mientras lo generado esté versionado y
   solo guarda caché si construyó. El trinquete pasa a «ninguno sin ella».
5. **Corte**: `git rm -r --cached` de las rutas de la sección 1 + `.gitignore`. La carga deja de commitear HTML: solo
   `data/`. Desaparecen los conflictos de generados y el repetido de CI por avances de `main` con generados.
6. Radar y atlas dejan de commitear Pagefind (paso 5) y su PR queda en solo datos.

Requisito antes del corte (paso 5): 7 noches con los pasos 1–4 en verde.
