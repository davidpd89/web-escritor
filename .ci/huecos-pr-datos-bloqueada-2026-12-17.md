# d3 · Huecos de una PR de datos bloqueada (17/12/2026)

Origen: `.ci/cargas-2407-2399-2026-12-17.md`, sección «Hueco del método». Comprobé los dos huecos en origin/main
(88b6092a7ff) y los dos eran ciertos:
- Hueco 1: ningún workflow escucha a «Contratos en main tras fusionar»; `resume_pending` solo corre dentro de la carga,
  y además `noche.py abrir` rechazaba de día cualquier `reintento` y también uno sin `pendiente` anotado (así que despachar
  sin más no habría cargado nada).
- Hueco 2: `publish_generated` marcaba `pending` (:769) sin `finally`; con PrAbierta, StaleMerge, rama desaparecida o un
  proceso matado, nadie los cerraba.

## Cambios (PR #2443)
- `main-contratos.yml`: job nuevo `reintentar-carga` (needs contratos, solo con success y main) → `scripts/reintento_main_verde.py`.
  No hay workflow nuevo y no se lanza ningún run aparte: sale en segundos si el verde no sigue a un rojo.
  - Rojo previo: el intento anterior de la misma ejecución (reruns de la autorreparación) o la última ejecución anterior
    terminada en main (sin contar canceladas ni omitidas).
  - Exige una PR OWN_BATCH abierta con un obligatorio (REQUIRED_JOBS) en failure/error (sin contar las interrupciones) y
    ninguna carga de reading-catalogue-sync en cola o en curso. Ante errores de gh no despacha.
  - `noche.py main-verde --cabeza --main` anota un pendiente `reintento` con la marca `main_verde`; `abrir` lo deja cargar
    también de día (los demás reintentos siguen sin cargar de día) y el apunte en curso hereda la marca: como mucho uno
    por cabeza de PR y verde de main. Después hace `despachar_carga.sh reintento`.
- `publish-radar-refresh.py`: `publish_generated` envuelve a `_publish_generated`; los pending que deja abiertos se
  cierran con `error` «publicación interrumpida» en el `finally` (SIGTERM pasa a SystemExit para que corra).
  `cerrar_pendientes_viejos(repo, sha, plazo)` cierra igual los pending propios más viejos que el plazo (SIGKILL). Nunca success.
- `publish-reading-refresh.failed_checks` no cuenta «publicación interrumpida» como rojo: la PR se reanuda y no se regenera.
- `reading-texts.py`: `recuperar_interrumpida` antes de cada publicación; si no hay textos nuevos, retoma esa PR con
  `regenerar_en_actions` + `publisher.run` (camino de regenerar-pr.yml). Si hay textos nuevos, se sustituye como siempre.

## Verificado (local)
- `tests/test_huecos_pr_datos_bloqueada.py` (14, nuevo): ok.
- noche*, main_verde, publish*, reading_pending/pr_abierta/publish_paths/text_publication_retry/traslado_tiempo y los 4 de
  antes del push: 201 ok. Política de workflows, checkout disperso, concurrencia y textos: 46 ok.
- `puerta_previa.py` lista 410 contratos (>50): según la norma no se corre en local; la cubre Actions.

## Pendiente
- Verificación real: el primer rojo→verde de main-contratos con una PR de lote roja (mirar el resumen del job
  `reintentar-carga` y el libro de la noche). Fila: `.ci/pendientes/actions/` (tarea d3).
- No he tocado #2407, #2399 ni he lanzado cargas.

## Procesos
Worktree `C:/GIT/wt-d3-huecos` (parcial). No quedan navegadores ni procesos locales en marcha.
