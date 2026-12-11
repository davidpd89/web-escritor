# Auditoría de GitHub Actions, del 27/11 al 11/12/2026 (solo lectura)

Fecha: 11/12/2026. No se ha cambiado código ni workflows, no se ha abierto ninguna PR y no se ha relanzado ni cancelado nada.
Datos: 25.234 runs, 2.931 runs con detalle de jobs, 272 extractos de log, 600 PR y el registro local de la
autorreparación. Todo está en `.ci/auditoria-actions-2026-12-11/` (ver el final).

## Resumen

- **Ya tarda mucho menos.** De la semana del 27/11 a la del 04/12, una PR normal pasó de tardar 9,3 h en fusionarse
  a 1,2 h (mediana). La puerta obligatoria bajó de 2-3,5 h a 20-37 min. La cola de espera de la PR, en el 90 % de los
  casos, bajó de 63 min a 14 min.
- **Falla más.** Los commits de main con algún rojo pasaron del 12 % al 23 %. La puerta en verde al primer intento
  bajó del 85 % al 75 %.
- **La causa nº 1 son los propios cambios en la CI.** En 14 días entraron 324 commits en main y 105 tocaban workflows,
  unos 7,5 al día, con picos de 15 el 06/12 y el 08/12. Ningún cambio se observó más de un día antes del siguiente.
- En esa misma semana se triplicaron las PR de producto (de 80 a 213) y hubo un rediseño que luego se revirtió.
  Más fusiones dan más ocasiones de romper main.

## Las 5 causas principales (1.810 runs en rojo)

1. **Arreglos de CI que rompen otra cosa.** Al menos 226 rojos (12 %), más unos 10.000 min de runner gastados en
   mecanismos que después se quitaron.
   - #1759 y #1726 se escribieron en paralelo y añadieron el mismo bloque a 3 workflows. Quedaron inválidos 17 h,
     con 175 runs en rojo, hasta #1794
     ([ejemplo](https://github.com/davidpd89/web-escritor/actions/runs/47155742347)).
   - La «espera a la carga» se cambió 6 veces (#1656 → #1665 → #1673 → #1732 → #1761) y al final se quitó
     (#1934, #1955). Dejó 47 rojos en la puerta y 210 runs de «Main congelado».
   - #1713 provocó timeouts en recommendations, que arregló #1758. #1716 dejó main en rojo, que arregló #1789.
     #1724 (plan por job) obligó a #1818 y a #1885. #1943 obligó a #2041.
   - La QA de main se rehízo 6 veces en 3 días: #1940, #1943, #1957, #1963 (cerrada), #1968 y #2076.
2. **Pruebas de navegador frente a cambios de diseño:** 405 rojos (22 %), 358 de ellos en la segunda semana. 98
   llegaron a main.
   - La QA de recomendaciones estuvo en rojo en el 43 % de los runs de main.
   - Casi todo son fallos reales de maquetación provocados por el rediseño de los días 09 al 11/12, que se revirtió
     en #2101 y #2103. Algunas pruebas, en cambio, se quedaron obsoletas: tras #2089 la prueba encuentra 2 botones
     de compra donde espera 1
     ([run](https://github.com/davidpd89/web-escritor/actions/runs/48697311874/job/149687744113)).
3. **La auditoría de producción está siempre en rojo:** 191 rojos, el 71 % de sus runs en main y rojo los 15 días.
   Por eso no sirve para saber si un despliegue concreto rompió algo.
   - Mezcla datos caducados del radar («expired 2026-11-30»), el marcador de versión en 404 justo tras desplegar,
     y redirecciones, HTTP→HTTPS y robots desde el paso a Workers
     ([ejemplo](https://github.com/davidpd89/web-escritor/actions/runs/48244441229/job/148099299441)).
   - Se llevó 54 de los 212 intentos de la autorreparación (25 %).
4. **Ruido de las PR automáticas del radar:** 503 rojos (28 %) que no llegaron a arrancar ni un job. No gastan
   runner, pero inflan el rojo y confunden. 21 de sus 27 PR se cerraron sin fusionar, y su refresco está en rojo en
   el 31 % de los runs de main.
5. **Contratos Python:** 174 rojos, repartidos entre muchos tests. Entre los fallos de la muestra que nombran un
   test, cerca de la mitad son tests de la propia maquinaria de CI y automatización (`test_gh_listas`, cobertura,
   `gate_espera`, `congelar_main`, `branch_retry`…), no de la web. El resto son límites de tamaño de datos (Pagefind
   de 32 MB, catálogo de 48 MB) y taxonomía.

Para comparar: la infraestructura de GitHub y las webs ajenas suman menos del 3 % (13 rojos de enlaces externos y
algún error de red). **GitHub no es el problema.**

## Tiempo y minutos de runner

- **Minutos por workflow** (estimación: muestra de jobs × número de runs): unos 338.000 min en 14 días, unos 17
  runners ocupados de media sobre un tope de 20. Se los llevan sobre todo:

  | Workflow | Parte del total |
  |---|---|
  | Puerta obligatoria | 15 % |
  | Reflow | 13 % |
  | CodeQL | 10,5 % |
  | Content-indexes | 9 % |
  | Pa11y | 7,6 % |
  | Auditoría de producción | 5,6 % |

  CodeQL ya no corre en las PR desde el ADR 0005 del 10/12.
- **Minutos de reloj sumados por PR** (mediana, contando todos sus runs): bajaron de 1.228 a 250.
- **Trabajo tirado:** el 13 % de los minutos fueron a runs que se cancelaron después, por pushes repetidos sobre la
  misma PR.

## Qué se puede quitar, juntar o dejar sin bloquear

- **25 workflows no han fallado ni una vez en 14 días** (2.459 runs). De ellos, unos 16 son QA de herramientas,
  Manecillas, consentimiento, copy del asistente, research offline, etc. Se pueden juntar en una pasada nocturna; la
  lista está en `datos/clasificacion.txt`.
- **La auditoría de producción tras cada despliegue:** siempre en rojo, así que no aporta señal. Es el cambio 2.
- **El orquestador de QA «en sombra»** (#1968): 106 runs que duplican lo que ya corre. Hay que decidir si se adopta
  o se quita, no mantener los dos.
- **«Catálogo a +1000/+5000 libros»** (62 % en rojo, 8 días) y la **auditoría nocturna completa** (35 % en rojo):
  nadie actúa sobre ellos. Que avisen, pero sin entrar en la autorreparación.

## Autorreparación y Codex (pregunta 4)

Entre el 01/12 y el 11/12 hubo 212 intentos (Claude 120, Claude cuenta 2: 46, Codex 46). Salieron 27 PR: 12 se
fusionaron y 15 se cerraron.
- 7 de las cerradas eran del mismo flujo («publicación de textos»), y #2044/#2055 estaban repetidas. El candado
  contra duplicadas (#2059) entró el 10/12 y aún no se ha medido.
- **Codex: 46 intentos y 0 PR.** El desglose:

  | Resultado | Veces |
  |---|---|
  | La PR no se creó porque la rama no tenía commits | ~22 |
  | No pasó la puerta local | 13 |
  | Sin cuota | 8 |
  | Superó los 90 min | 3 |

- De las PR fusionadas que se pueden comprobar en Actions, solo #2094 y #2020 dejaron el flujo en verde. #1986 no
  lo consiguió: la auditoría sigue alternando rojo y verde.

**Esfuerzo medium o low: ninguno de los dos.** Con medium no ha producido nada, y bajar a low no arregla ni la
falta de commits ni la puerta. Además, medium es un ajuste global de `~/.codex/config.toml` que también usa la
revisión de código. Lo recomendado es sacar a Codex de la rotación (cambio 3).

## Tres cambios, de uno en uno y en este orden

Cada cambio se mide con los mismos scripts (`scripts/fetch_runs.py` con fechas nuevas, `por_dia.py` y
`clasificar.py`). No se empieza el siguiente hasta cerrar la observación del anterior.

1. **Pausa de 7 días en cambios de CI** (workflows, `ci_*.py`, puerta). Solo se admiten reverts de algo roto.
   - Hoy: 7,5 commits al día tocan workflows; el 23 % de los commits de main tiene algún rojo; la puerta sale verde
     al primer intento el 75 % de las veces.
   - Objetivo: 0 commits de CI salvo reverts; ≤12 % de commits de main con rojo; ≥85 % de verde al primer intento;
     el tiempo hasta fusionar sigue ≤1,5 h.
   - Observar: 7 días, hasta el 18/12. Así se mide de paso el ADR 0005, que solo tiene un día de datos.
   - Si no se cumple: se levanta la pausa. El problema no estaba en los cambios de CI y se pasa al cambio 2.
2. **Auditoría de producción solo de noche y fuera de la autorreparación.**
   - Qué se quita: el disparo tras cada despliegue (`workflow_run` en `postdeploy-deep-audit.yml`) y la entrada
     en `VIGILADOS` de `scripts/night-autorepair.py`.
   - Hoy: 691 runs (unos 49 al día), 71 % en rojo, ~18.800 min (5,6 %) y el 25 % de los intentos de reparación.
   - Objetivo: ≤2 runs al día y 0 intentos de reparación sobre ella. Una persona revisa la lista de la noche y
     anota cuántos fallos son reales de producción.
   - Observar: 7 días.
   - Si no se cumple: revertir esa única PR.
3. **Sacar a Codex de la autorreparación.** Es una línea de `agentes()` en `scripts/night-autorepair.py`.
   - Hoy: unos 19 intentos al día, 46 de Codex sin ninguna PR, y unas 6 PR fusionadas a la semana.
   - Objetivo: ≤14 intentos al día y que no bajen las PR fusionadas a la semana (≥6). La cuota de Codex queda para
     la revisión de código.
   - Observar: 7 días.
   - Si no se cumple (bajan las PR fusionadas): devolver esa línea.

## Forma de trabajo para no encadenar parches

1. **Un solo cambio de CI abierto a la vez.** Nunca dos PR de CI en paralelo sobre los mismos ficheros: eso causó
   la rotura de 17 h.
2. **Cada PR de CI lleva escrito** la cifra de hoy, la cifra objetivo, los días que se observa y cómo se deshace.
   Si no tiene las cuatro cosas, no entra.
3. **Si un cambio de CI rompe algo, se revierte primero** (revert de esa PR) y se vuelve a intentar después. No se
   arregla con otro parche encima.
4. **Se mide con el mismo script antes y después**, desde GitHub, no con opiniones. David solo tiene que mirar dos
   cifras: horas hasta fusionar y % de commits de main con rojo.
5. **Las soluciones salen de los datos de los runs**, no de preguntar a un modelo qué hacer.

## Qué no sé

- **Los minutos de runner son una estimación.** Salen de una muestra: 8 runs verdes y 3 cancelados por workflow,
  más todos los rojos. Las duraciones de reloj incluyen la cola.
- **No he leído todos los rojos.** La causa de cada uno sale de reglas sobre el job y el paso que fallaron,
  comprobadas con 272 logs.
- **Por qué fallan sin arrancar** los runs de las PR del radar. Supongo que es porque la PR se cierra o la rama se
  borra antes de que arranquen, pero no lo he confirmado.
- **Qué parte de los rojos de navegador eran fallos reales** y qué parte pruebas obsoletas. Solo he confirmado un
  caso obsoleto, el de #2089.
- **Si los «sin commits» de Codex son culpa de Codex** o de cómo el script recoge sus cambios.
- **Si los fallos de producción** (HTTP→HTTPS, robots, redirecciones) son reales en la web: no la he consultado.
- **Las dos semanas no son del todo comparables.** En la segunda se triplicaron las PR y hubo un sprint de diseño.
- **El efecto del ADR 0005**, porque solo hay unas 20 h de datos.
- **Las tareas locales** (publicación de textos) no dejan rastro en Actions.

## Para repetir la medida

Carpeta: `.ci/auditoria-actions-2026-12-11/` (ignorada por git).

| Fichero | Qué contiene |
|---|---|
| `datos/runs.jsonl` | Los 25.234 runs |
| `datos/jobs.jsonl` | Detalle de jobs |
| `datos/logs.jsonl` y `datos/logs_resumen.txt` | Extractos de log |
| `datos/prs.json` | Las PR del periodo |
| `datos/clasificacion.txt` | Clasificación de los rojos |
| `datos/jobs_analisis.txt` | Minutos de runner por workflow |
| `datos/autorepair_periodo.log` | Registro de la autorreparación |

Los scripts están en `scripts/`. En `fetch_runs.py` hay que cambiar `start` y `end`; después se ejecuta
`por_dia.py` y `clasificar.py`, siempre con `python -I -X utf8`.

## Continuidad

- Hecho: auditoría de solo lectura e informe. Verificado: las cifras de arriba salen de los ficheros citados.
- Pendiente: que David elija si se empieza por el cambio 1 y apuntar las cifras de partida del 11/12 que se usarán
  para comparar el 18/12.
- Procesos: la descarga en segundo plano terminó. No queda nada en marcha creado por esta sesión.
