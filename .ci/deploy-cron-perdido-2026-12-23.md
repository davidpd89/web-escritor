# Cron de despliegue perdido (23/12/2026)

## Fallo
- #2759 (11:23 UTC) quitó el despliegue por push de `deploy-pages.yml`; quedó `*/30` + `workflow_dispatch`.
- Ningún run `schedule` de Deploy Pages después del push de las 11:08. Solo despachos a mano: 12:36, 13:20
  (run 51333834514, el jefe) y 15:25 (run 51368290024, este trabajador: main 33a48fe llevaba 124 min sin desplegar).
  Los otros crons del repo sí saltaban; ninguno usa los minutos :00/:30.

## Causa concreta
- `*/30` cae en :00 y :30, los minutos de más carga de Actions, donde GitHub retrasa o descarta schedules (lo
  documenta GitHub). El job `dia` no puede ser la causa: no había ni runs cancelados, es decir, GitHub no creó el run.
  Además, un workflow recién cambiado tarda en registrar su schedule; cambiar el fichero lo vuelve a registrar.

## Cambios (PR https://github.com/davidpd89/web-escritor/pull/2783)
- `.github/workflows/deploy-pages.yml`: cron `17,47 * * * *` (y la condición del job `dia` que lo reconoce).
- `tests/test_reading_dia_despliegue.py`: el contrato exige `17,47` y prohíbe `*/30`.
- `scripts/pulso.py`: comprobación `relanzar_despliegue`. Si el sha de main (gh api) ≠ headSha del último Deploy Pages
  con éxito en main, ese éxito tiene > `max_min` (45) min y no hay run en cola/en marcha, hace
  `gh workflow run deploy-pages.yml -R … --ref main` y avisa por ntfy «cron de despliegue perdido, relanzado».
  Como mucho una vez cada `cada_min` (60): estado `relanzado` en `_logs` del JSON de estado del pulso.
  `--sin-avisos` solo dice que lo relanzaría; gh caído = no comprobable; despacho fallido = MAL (aviso normal).
  No entra en `--actions` (empleados-latido.yml): el estado vive en el PC.
- `config/pulso.json`: entrada «despliegue pendiente (cron perdido)» con `max_min` 45 y `cada_min` 60.
- `tests/test_pulso.py`: clase `RelanzarDespliegue` con gh falso (8 casos) y dos tests existentes al día.

## Tarea de Windows web-escritor-pulso
- `schtasks /query /tn web-escritor-pulso /v`: cada 1 h (inicio 21:35, sin fin), habilitada, tope 50 min.
- Retraso máximo de un cambio en main sin cron: ≈ 1 h (la siguiente pasada tras pasar 45 min desde el último
  despliegue) más lo que tarde el despliegue. No he cambiado la tarea.

## Verificado
- `pytest tests/test_pulso.py tests/test_pulso_ntfy_x3.py`: 67 passed. `tests/test_reading_dia_despliegue.py -k DespliegueTest`: 10 passed.
- Prueba en seco contra GitHub real (`actuar=False`): «main 33a48fe sin desplegar (último despliegue con éxito hace
  124 min): se relanzaría deploy-pages.yml».

## Pendiente
- CI de la PR (no esperada, la sigue el jefe).
- Ver en main un run `schedule` a :17/:47, o un relanzamiento del pulso en su registro; entonces cerrar la fila
  `.ci/pendientes/actions/2026-12-23-cron-de-deploy-pages-perdido-23-12-30-no.md` con [x].
- El pulso de este PC copia el script de origin/main: hasta fusionar no relanza.
