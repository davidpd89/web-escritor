# 0010 — Recalcular la fusión contra el main actual en el último paso de la puerta

Estado: Propuesta
Fecha: 2026-12-17
Complementa el ADR 0008 (controlador de fusión en serie) y el 0009 (#2366, puerta de PR rápida). No los sustituye.

## Contexto

El 17/12, main quedó en rojo a las 03:03 al fusionar #2396. Esa PR añadía `tests/test_salida_qa_js.py`, un test que
recorre todo `qa/` y exige el helper `qa/lib/salida-qa.mjs`. Su puerta estaba en verde, pero no veía los scripts
nuevos de #2340, #2343 y #2351. El arreglo es #2409.

Cronología medida (gh api, run 49928528332):

| Hora (UTC) | Hecho |
|---|---|
| 16/12 23:09 | Push de #2396 (`e7a8f2f`). GitHub calcula `refs/pull/2396/merge` = `4461d47`, la fusión con `b4d3512` (el main de ese momento). |
| 17/12 00:41 / 01:30 / 02:02 | Se fusionan #2340, #2343 y #2351. Añaden `qa/recorrido-listas-tematicas.mjs`, `qa/compartir-metadatos-browser.mjs` y `qa/pwa-formularios-recorrido.mjs`. |
| 02:17 | «Contratos Python (1/3)» corre `test_salida_qa_js` (1 s), con las tres PR ya en main. Hace checkout de `4461d47`: verde. |
| 03:03:49 | El job final «Required merge gate» da verde. No hace checkout. |
| 03:03:53 | El auto-merge fusiona: `73c05a7`. «Contratos en main tras fusionar» (49964450867) da 2 rojos en `test_salida_qa_js.py`. |

Reproducido en local: el test pasa sobre la fusión congelada (4 passed). Sobre `ecfe525` (el main de las 03:03)
fusionado con `e7a8f2f` falla (2 failed, 2 passed, 0,9 s).

Por qué la puerta no lo detectó:

1. **El candidato se congela en el evento.** En `pull_request`, `GITHUB_SHA` es la fusión calculada al hacer el push.
   Da igual que el job corra horas después: con la cola de runners (p90 de 14-38 min, picos de 4 h como esta), ese
   main ya no es el de la fusión.
2. **El ruleset no exige rama al día.** `main-production-integrity` tiene `strict_required_status_checks_policy:
   false`, comprobado hoy. Se quitó porque cada fusión desactualizaba todas las PR abiertas (ADR 0008, alternativa 2).
3. **No hay cola real.** La cola nativa no existe en cuentas personales. `merge-controller.yml` está en modo `sombra`
   (`vars.MERGE_CONTROLLER_MODO`): decide pero no fusiona. Fusiona el auto-merge nativo.
4. **La red de después llega tarde.** «Contratos en main tras fusionar» dio el rojo a las 03:55, 52 min después. Además
   cancela la comprobación de la fusión anterior (`cancel-in-progress`): el 17/12 hubo 6 runs cancelados seguidos.
   `night-autorepair.py` lo arregla de noche. Mientras tanto, main en rojo tumba las PR que se reconstruyen sobre él.

La clase de fallo: un test que recorre el repo entero (todo `qa/`, todo `scripts/`, todos los workflows…), nuevo o
cambiado en un lado, frente a ficheros nuevos del otro lado. Puede ser el test de la PR frente a ficheros de main,
como aquí, o un test nuevo en main frente a ficheros de la PR. Ya pasó el 24/11 (#1564 y #1395, en la cabecera de
`main-contratos.yml`) y el 25/11 (ADR 0008).

## Estado 17/12

Decisión del jefe tras revisarlo con GPT: este ADR queda como **herramienta de diagnóstico**, no como paso de la
puerta. No se toca `.github/workflows/`. La garantía la dan el controlador en serie y strict del ADR 0008. Se
entrega `scripts/fusion_recalculada.py <PR>`: fusiona la PR con el `origin/main` actual en un worktree temporal, corre
los tests tocados por cualquiera de los dos lados y imprime un resumen. `tests/test_fusion_recalculada.py` reproduce el
caso #2396 (verde sobre la fusión congelada, rojo contra el main actual).

Por qué no es paso de la puerta (tres agujeros):

1. **Carrera entre validación y fusión.** Aunque se recalcule segundos antes, otra PR puede cambiar main en ese
   intervalo. `gh pr merge --match-head-commit` protege la cabeza de la PR, no la base esperada de main.
2. **Tests no tocados que rompen por combinación.** Si una PR cambia `scripts/generar_catalogo.py` y otra
   `config/catalogo.json`, `tests/test_catalogo.py` no cambia en ninguna: ambas pasan por separado y la combinación
   falla. Elegir tests por diff no la ve.
3. **Tope de 5 minutos.** Los tests lentos que no quepan solo darían aviso, lo que no garantiza la integración. Además
   el job final `required-merge-gate` tiene `timeout-minutes: 5` y no cabe el checkout, la instalación, materializar y
   los tests.

Uso previsto: diagnosticar un rojo en main o una duda sobre una PR «verde con base vieja». Lo de los apartados
Decisión y Consecuencias (paso en el job final, fase 1 en sombra) queda como diseño descartado por ahora.

## Alternativas

1. **No hacer nada.** Sigue la red de después más `night-autorepair`. Coste: horas de main en rojo y PR ajenas rojas
   en cada caso. Descartada: la clase se repite.
2. **Activar strict o hacer update-branch en todas las PR.** Lo cubre del todo, pero cada fusión obliga a rehacer las
   ~18 PR abiertas, unos 20 jobs cada una. Es lo que saturó Actions. Descartada (ADR 0008).
3. **Controlador real en serie con strict solo en la cabeza de la cola** (ADR 0008 F1). Es la solución completa,
   pero sigue en sombra y depende de cumplir sus criterios de F1 (50 fusiones). Se mantiene como destino: esta
   propuesta no lo sustituye y el controlador podrá llamar al mismo script antes de fusionar.
4. **Que los jobs de contratos hagan `git fetch origin main` y prueben la fusión al arrancar** (solo scripts). La
   ventana pasa de «desde el push» a «desde que corre el job». Aquí el job corrió a las 02:17 y la fusión llegó a las
   03:03; otras veces son horas. Reduce el riesgo, pero no cierra la clase. Descartada.
5. **Volver a correr todos los contratos sobre la fusión recalculada en el job final.** Lo cubre, pero duplica unos
   25 min de jobs por PR. Descartada por coste.
6. **Que «Contratos en main» abra una PR de arreglo automática.** Reacciona cuando main ya está rojo; arreglar un
   fallo semántico necesita IA, que ya está en `night-autorepair`. Sirve como complemento, no evita el fallo.
   Descartada como solución principal.
7. **Recalcular la fusión en el último paso de la puerta y correr solo los tests que cambiaron en cualquiera de los
   dos lados** (la propuesta). Cuesta segundos o pocos minutos, no hace update-branch salvo en la PR que de verdad
   choca, y cierra casi toda la ventana.

## Decisión

El job final `required-merge-gate` de `required-merge-gate.yml` gana un paso, «Fusión recalculada contra main
actual», que ejecuta `scripts/fusion_recalculada.py`:

1. Hace checkout ligero (`filter: blob:none`, sin `pagefind/` ni `assets/no usadas/`) de la cabeza de la PR. Después
   hace `git fetch origin main`.
2. Toma la base congelada (`git rev-parse ${{ github.sha }}^1`). Si coincide con `origin/main`, termina en verde:
   main no ha avanzado.
3. Fusiona la cabeza de la PR sobre `origin/main` en el runner, sin commit. Si hay conflicto, falla con «actualiza la
   rama»: solo esa PR hace update-branch.
4. Elige los tests:
   - los ficheros de `tests/` que cambia la PR (`merge-base..head`);
   - los de `tests/` que cambió main desde la base congelada (`base_congelada..origin/main`);
   - y, si existe, la lista versionada de tests de repo completo (`tests/contratos-repo-completo.txt`) cuyas
     carpetas cambió el otro lado.
5. Materializa los generados con `./.github/actions/materializar`, igual que los contratos (caché de main, ~1 min).
   Así no hay rojos falsos: 52 tests leen `pagefind/`. Después corre los Python con `pytest -q -x` y los Node con
   `node --test`, con un tope de 5 min. Primero van los de la PR. Los que estén en cabeza de
   `tests/contratos-lentos.txt` (los más lentos) y no quepan en el tope salen como aviso; la red de después sigue
   cubriéndolos.
6. Un rojo hace fallar el check obligatorio «Required merge gate», y el auto-merge no fusiona.

Nada más cambia: no se activa strict ni se hace update-branch en las PR que no chocan, y los contratos de siempre
siguen sobre la fusión congelada.

## Motivo

- La clase de fallo siempre tiene un test nuevo o cambiado en un lado. Elegir los tests por el diff de los dos lados
  es barato. En las últimas 40 fusiones de main, cada PR toca de media 1,5 ficheros de test (p50 1, p90 4, máx. 6).
  En este caso el lado de la PR elige exactamente `tests/test_salida_qa_js.py` y el fallo sale en menos de 1 s.
- El job final corre justo antes del auto-merge (aquí, 4 s antes). La ventana baja de horas a segundos.
- Solo hace update-branch la PR que choca de verdad, que es lo que strict hacía con todas.
- Encaja con el ADR 0008: el controlador real podrá llamar al mismo script antes de su `gh pr merge
  --match-head-commit`, y este paso se quitará cuando strict esté activo con el controlador.

## Consecuencias

- Coste: 2-4 min de un job que ya existe (checkout ligero, `pip install` con hashes, materializar y pocos tests). No
  suma jobs ni runners a la cola.
- **Ventana residual 1:** si otro check obligatorio termina después de la puerta (visual, content-indexes), la
  ventana va desde el fin de la puerta hasta ese check. Con el ADR 0009 quedan menos obligatorios. Hay que medirla.
- **Ventana residual 2:** un test que no cambió y lee algo que sí cambió (por ejemplo, la PR quita una entrada de una
  lista de exentos en `config/`). Lo cubre la lista `tests/contratos-repo-completo.txt` cuando se añada, y si no, la
  red de después.
- Riesgo de rojos falsos: un test que dependa del entorno de los trozos (servidor, dist construido) y no de los
  generados. La fase 1 los detecta.
- Fase 1, en sombra durante 7 días: el paso solo avisa (`::warning::`). Medir cuántos rojos habría dado, cuántos eran
  reales y su duración. Fase 2: pasa a obligatorio si hay 0 rojos falsos y un p90 por debajo de 3 min.
- Complemento recomendado, aparte: en `main-contratos.yml`, no cancelar la comprobación de la fusión anterior, o
  registrar qué commit queda sin comprobar, para saber qué PR rompió main.
- Volver atrás: quitar el paso. No hay estado que deshacer.

## Control automático

Estado 17/12: sin paso en el workflow; solo el test de la herramienta y la lección.

- `tests/test_fusion_recalculada.py` reproduce el caso #2396 en un repo git temporal:
  - base con `qa/a.mjs`;
  - main añade `qa/b.mjs` sin helper;
  - la PR añade un test que recorre `qa/`.

  El script debe elegir ese test y fallar. Sobre la base congelada debe pasar.
- Un contrato en `tests/test_ci_arquitectura.py` exige que el job final de la puerta tenga el paso (y que no dependa
  de `${{ github.sha }}` para el lado de main).
- Lección `config/lecciones/test-de-repo-completo-con-base-vieja.json` como `revision-manual` hasta que exista el
  test.

## Fuentes

- Runs y PR consultados con `gh` el 17/12/2026:
  - puerta de #2396: 49928528332, job «Contratos Python (1/3)» 153929123192 (checkout de
    `refs/remotes/pull/2396/merge` = `4461d47`);
  - «Contratos en main»: 49964450867;
  - PR #2340, #2343, #2351, #2396 y #2409;
  - ruleset 21661257.
- GitHub, `GITHUB_SHA` en `pull_request` («Last merge commit on the GITHUB_REF branch»):
  https://docs.github.com/en/actions/writing-workflows/choosing-when-your-workflow-runs/events-that-trigger-workflows#pull_request
- ADR 0008 (strict, cola y controlador) y #2366 (ADR 0009).
- Informe: `.ci/hueco-tests-base-vieja-2026-12-17.md`.
