# Sesión 07/12/2026 (tarde) — reglas de CI que bloquean

## Pedido
David pidió quitar las reglas autoimpuestas que solo bloquean o ralentizan Actions, valorándolas con GPT y sin
subir bugs a la web.

## Veredicto GPT (High + búsqueda web)
| Regla | Veredicto | Estado |
|---|---|---|
| R1 Espera a la carga | Rediseñar | Aparcar desde la puerta **descartado** (ver Fallos). Se queda lo actual: la espera falla en segundos sin gastar contratos y el segador relanza la puerta. |
| R2 Registros transversales | Automatizar | Backlog: `sync_registries.py --fix/--check` |
| R3 925 contratos siempre | Selector común | **Hecho: `scripts/puerta_previa.py`, PR #1931** |
| R4 11 checks obligatorios | Un gate agregador | Después del modo sombra |
| R5 UNSTABLE no es apto | Categorías | BLOCKING / RELEASE_BLOCKING / ADVISORY (memoria actualizada) |
| R6 Tope 2+1, update-branch en serie | Mantener | — |
| R7 Regeneración obligatoria | Automatizar | Backlog |
| R8 Rojos heredados | Diferencial base/candidato | Pendiente (JSON de main-contratos por SHA) |
| R9 Cancelaciones | Agrupar pushes | Backlog |

## Cambios
- #1931 `scripts/puerta_previa.py` + `tests/test_puerta_previa.py`: elige los contratos que toca el cambio (tocados,
  por import y los que recorren workflows/ o scripts/) y los corre en paralelo sobre una copia como la de la CI.
  Opciones: `--lista` y `--instalar` (gancho pre-push).

## Verificaciones
- Puerta previa sobre su propia rama: 24 contratos, todos en verde. Sobre #1924 se probó antes con 113 en verde.
- `tests/test_puerta_previa.py`: 3 tests pasados.
- La propia puerta previa encontró en local tres rojos que la CI habría tardado ~30 min en dar:
  1. `pull-requests: write` en un workflow `pull_request` (test_workflow_secret_boundaries);
  2. git sin `-z` (CI-027);
  3. `ls-files` a pelo (test_arbol_publicado).

## Fallos y decisiones
- Aparcar en borrador desde la puerta habría exigido escritura de GITHUB_TOKEN, o secretos de la App, en
  `pull_request`. Es una barrera de seguridad legítima y no se rebaja. `workflow_run` tampoco sirve, porque solo
  admite ejecuciones de main (test-workflow-run-solo-main). Revertido.

## Pendientes
- #1931 con auto-merge armado; la CI la lanza GitHub. La carga 47879550868 sigue en marcha y #1924 está congelada,
  pendiente de que el segador la devuelva.
- R8, modo sombra, R4, R2, R7 y R9: en `.ci/PENDIENTES.md`, sección P0.
- Medir otra vez el 14/12 con `consumo_actions.py --dias 7`. Objetivo: menos del 20 % de puertas rojas.

## Revisión (tarde 07/12): quitar el bloqueo en vez de rodearlo
David pidió cuestionar las reglas propias que bloquean. Se consultó a GPT con referencias de repos de sitios
estáticos grandes con datos diarios (respuesta en el scratchpad de la sesión). Conclusión: ninguno versiona el HTML
generado ni congela main; construyen en CI y despliegan el artefacto. Lo que bloqueaba (congelar main durante la
carga, «Espera a la carga», StaleMerge por entradas) existía solo porque la PR de datos llevaba HTML.

Decisión: hacer el corte ya (ADR 0002 sin condición previa, commit en #1924) y, en la misma PR (rama
`feat/corte-html`):
- `git rm --cached` de 23 174 generados más `.gitignore`. Siguen versionadas las 3 páginas `A_MANO`,
  `data/content-registry.json` y `mapa-del-sitio/index.html`.
- Fuera `congelar_main.py`, sus pasos en la carga y en el reaper, y el job «Espera a la carga». La puerta queda con
  «Comprobaciones previas».
- `publish-radar-refresh`: sin espera a la carga ni StaleMerge por entradas tras el corte.
- Caché de la acción `materializar`: clave `generados-v2-<día Madrid>-<fuentes>`, y la huella local también lleva
  el día.
- +10 min de timeout en los 46 jobs que materializan.

Verificaciones locales:
- 145 tests de lo tocado: 1 fallo, un test que daba por hecho el HTML versionado; reescrito, y pasa.
- Reconstrucción byte a byte idéntica a lo versionado (prueba anterior del corte).
- La puerta previa completa sigue corriendo cuando se escribe esto.

Riesgo: el primer build en frío de cada día cuesta ~4-8 min por job. Pendiente: construir una vez y compartir el
artefacto.
