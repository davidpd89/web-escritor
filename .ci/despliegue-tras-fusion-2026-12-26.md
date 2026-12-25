# Despliegue tras fusión automático (26/12/2026)

## Problema medido
Fusión en main (commit en primer padre que cambia lo publicado) → fin del primer Deploy Pages con éxito que lo
contiene, 7 días hasta el 25/12 23:15 UTC (`python scripts/despliegue_pendiente.py medir --dias 7`, git local + una
lista paginada de runs, sin llamada por run; el fin es `updated_at` del run, que incluye `indexnow`):

| commits main | publican | despliegues OK | mediana | p90 | máximo | > 60 min |
|---|---|---|---|---|---|---|
| 584 | 528 | 256 | 49,7 min | 99,5 min | 296 min (063d37889) | 178 |

Al medir, `7713d1b15` llevaba 45 min sin desplegar (último despliegue: d55e2cb, 22:28 UTC).

## Cambio (PR 1)
- `scripts/despliegue_pendiente.py`: `despachar` (main ya desplegado / punta en vuelo / solo cambios no publicados /
  la punta ya falló → nada; si no, `gh workflow run deploy-pages.yml -f before_sha=<último OK>` y espera a ver el run)
  y `medir`.
- `.github/workflows/despliegue-pendiente.yml`: en cada push a main (las fusiones son de la cuenta de David: el push
  sí dispara) y cada 10 min (minutos 4,14,…); concurrencia propia sin cancelar.
- `deploy-pages.yml`: fuera el cron 17,47 y su rama en `dia` (duplicaba despliegues de una punta en vuelo); IndexNow
  usa el artefacto anterior también en despachos con `before_sha` (antes solo en push/17,47: reconstruía 13-23 min).
- Agrupación: `build` mantiene `pages-build` sin cancelar → uno en marcha + el pendiente más nuevo.
- Sigue de red `pulso.py relanzar_despliegue` (45 min).

## Verificado
- pytest: test_despliegue_pendiente, test_indexnow_anterior, test_reading_dia_despliegue,
  test_deploy_dia_solo_programado, test-ci-pr-concurrency, test_gh_listas, test_git_rutas_nul, test_reparar_en_origen,
  test_check_reading_data_cobertura: verdes.
- `despachar --simular` contra el repo real: «main d9604cf por delante de d55e2cb: se despacha deploy-pages.yml».

## Pendiente
- Medir en main tras 1-2 días (`medir --dias 2`): objetivo p90 < 30 min. Fila en `.ci/pendientes/actions/`.
- Problema 2 (sinopsis cortadas en «…» y biografías con título crudo): otra PR, sesión nueva.
