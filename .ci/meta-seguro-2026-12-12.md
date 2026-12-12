# Meta: coordinación de trabajadores — 12/12/2026

## Cambios

- Worktree propio `meta-seguro-20261212`, rama `codex/meta-seguro-20261212`, desde `origin/main` (`a78f03ef26e`). Árbol principal y worktrees ajenos sin modificar.
- Estado separado de Meta por `--worker-id` (PID si no se indica); el supervisor conserva el identificador 1 entre tandas. El estado antiguo solo sirve de semilla. El resto de proveedores conserva su estado anterior.
- Opiniones: lectura, fusión y escritura bajo bloqueo entre procesos. Temporales únicos y reemplazo atómico para JSON.
- Control común a los worktrees del mismo repositorio: bloqueos del SO para lotes activos; arranque y cierre serializados. Reposo, reinicio y watchdog no cierran el perfil de otro trabajador activo; un proceso muerto libera su bloqueo sin esperar una caducidad.
- HTTP 429: Retry-After numérico o fecha HTTP; pausa compartida entre puertos, persistente y que solo puede alargarse. Se consulta antes de abrir/enviar y durante la respuesta. Sin cabecera válida se esperan 3 h. El supervisor respeta esa pausa.
- Sin cambios en workflows; no se ha activado todavía la ejecución con varias pestañas ni tocado el Edge 9265.

## Verificación

- Informe de partida: `.ci/meta-paralelo-2026-12-12.md` en el worktree `meta-paralelo-20261212`; sus tres reproducciones documentan los fallos anteriores y no se han repetido.
- `python -m unittest discover -s tests -p 'test_meta_*.py'`: **44/44 OK**. Incluye dos procesos fusionando 40 opiniones, protección del perfil con otro trabajador activo, liberación tras terminar a la fuerza, pausa entre puertos, Retry-After y watchdog durante la pausa.
- `python -m unittest discover -s tests -p test_reading_texts.py -k second_opinion`: **2/2 OK** (guardado real de opiniones y conservación entre turnos).
- `python tests/test_lecciones.py`: **OK**, 40 lecciones y 6 ADR.
- `git diff --check`: **OK** antes de preparar la PR.
- Revisión local del diff: cubiertos los caminos de arranque, reposo, reinicio, vigilante y supervisor. Bloqueos de archivos adoptan el mecanismo msvcrt/flock ya presente en el repositorio.

## Fallos y límites

- `.git` no escribible y Python/gh no disponibles dentro del aislamiento: se empleó ejecución fuera del aislamiento para Git y pruebas.
- `check-reading-data.py --fallos ...` lanzado por error sin materializar los artefactos del worktree ligero: falló por portadas/HTML ausentes y se detuvo su árbol de procesos. **No aprobado**; no se presenta como fallo de datos ni se repite sin preparar sus entradas.
- Esta protección necesita que todos los trabajadores del perfil usen el código nuevo. No habilitar más trabajadores sobre una ejecución antigua; la prueba real usará un perfil temporal propio.
- Pendientes al redactar: PR/CI/fusión; prueba real posterior a la fusión; encargo 2 (unusual activity) y encargo 3 (contrastar el plan existente). Ninguna cifra de rendimiento nuevo medida todavía.

## Procesos

Sin navegador, servicio ni proceso temporal persistente creado. Comprobador general detenido; procesos del usuario conservados. No se usó ChatGPT ni búsqueda web, y no se leyó ni editó la memoria.

Continuar: «Lee norma-corta.md y este informe; termina la PR de coordinación Meta y verifica varias pestañas solo con perfil temporal propio. Después sigue el encargo de unusual activity y el contraste de textos únicos. No uses ChatGPT ni puertos reservados».
