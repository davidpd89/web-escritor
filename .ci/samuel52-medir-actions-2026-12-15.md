# Medición de GitHub Actions, 8–15/12/2026 (samuel52)

Solo lectura: no se ha tocado `.github/workflows` ni Cloudflare. Script reutilizable: `python .ci/medir-actions.py` (ver cabecera; `--reusar-runs` evita volver a listar). Datos: 6.988 runs completados, 15.482 jobs, 75.040 min de job. Sin secretos.

## 1. Top 15 workflows por minutos de job

| Workflow | Runs | Min | Mediana | p90 | % fallo | % cancel. |
|---|---:|---:|---:|---:|---:|---:|
| Required merge gate | 436 | 17.149 | 32,6 | 73,5 | 17 | 31 |
| Sitewide Reflow QA | 528 | 15.112 | 28,5 | 67,0 | 5 | 20 |
| Check content indexes | 437 | 8.569 | 23,7 | 54,3 | 4 | 21 |
| Accessibility baseline (Pa11y) | 517 | 7.574 | 17,1 | 47,3 | 1 | 11 |
| Post-deploy deep audit | 304 | 3.825 | 23,0 | 76,3 | 33 | 10 |
| Deploy Pages | 206 | 3.439 | 37,7 | 61,5 | 0 | 35 |
| Contratos en main tras fusionar | 146 | 3.319 | 24,5 | 37,9 | 1 | 45 |
| Reading catalogue intake | 36 | 2.229 | 169,9 | 304,8 | 17 | 0 |
| Recommendations browser QA | 160 | 2.224 | 25,4 | 43,5 | 58 | 26 |
| Catalogue failure resilience (advisory) | 130 | 1.498 | 16,4 | 66,0 | 27 | 29 |
| Lighthouse CI | 440 | 1.385 | 7,9 | 31,9 | 1 | 10 |
| QA de la carcasa pública | 103 | 1.140 | 18,8 | 60,1 | 3 | 42 |
| Generados en main | 190 | 988 | 10,0 | 19,4 | 0 | 0 |
| CodeQL | 218 | 909 | 4,7 | 18,4 | 0 | 3 |
| Check external links | 78 | 521 | 21,9 | 50,1 | 1 | 18 |

Por evento: pull_request 43.686 min (58 %), push 24.312, workflow_dispatch 5.025, workflow_run 1.733, schedule 285.
Por resultado: éxito 56.392; **cancelado 11.248 (15 %)**, de ellos 6.689 en PR; fallo 7.400 (10 %).

## 2. PR de producto

235 PR y 437 pushes. Un push dispara una mediana de 7 workflows distintos (p90 13, máx. 23). Del push al gate verde (creación del run → fin, 223 pushes): **mediana 35,4 min, p90 76,2 min**.

| Job más largo dentro del gate | n | Mediana | p90 |
|---|---:|---:|---:|
| Contratos Python (1/3, 2/3, 3/3) | 132 | 13,2–13,8 | 16,7–16,9 |
| Comprobaciones del artefacto | 21 | 14,7 | 15,8 |
| Construir generados | 7 | 13,8 | 16,8 |

Camino crítico: los jobs del gate duran unos 14–17 min, pero el gate completo tarda 35 mediana. La diferencia (≈20 min) no es el job más largo, sino jobs en serie (previa → generados → contratos → artefacto) y cola.

## 3. Workflows en PR sin que cambien sus paths

Ninguno de los 6 workflows de PR tiene filtro `paths`. PR por tipo: código 204, docs/.ci 18, data 6, sin clasificar 7.

| Workflow | Min en PR docs/.ci | Min en PR data |
|---|---:|---:|
| Required merge gate | 263 | 248 |
| Check content indexes | 44 | 143 |
| Sitewide Reflow QA | 3 | 73 |
| Pa11y | 23 | 9 |
| Lighthouse CI | 9 | 2 |
| Visual regression | 3 | 3 |

Total evitable con filtros: **346 min (docs) + 478 min (data) ≈ 820 min, el 1,1 % del total**. Las PR de solo docs ya salen baratas (probablemente por saltos internos del gate). El filtro por paths da poco; el gasto está en PR de código.
Limitación: la clasificación usa los ficheros finales de la PR, no de cada push.

## 4. Cola frente a ejecución

| Medida | Mediana | p90 | p99 | Máx. |
|---|---:|---:|---:|---:|
| Cola del run (hasta primer job) | 0,45 | 14,7 | 68,3 | 150 |
| Cola de job | 0,40 | 11,5 | 46,0 | 224 |
| Ejecución de job | 0,72 | 14,7 | 29,0 | 239 |

Con la mediana no hay cola, pero en las colas hay picos: 12/12 06–07h, 10/12 08–12h (170–210 jobs por hora esperando más de 5 min). Es decir, el cuello es **ejecución en el caso típico y cola en los picos** (p90 de 14,7 min, con muchos runs de PR concurrentes). Aviso: `created_at` de un job con `needs` puede incluir espera por dependencias, así que la cola real de jobs puede ser algo menor; la cola del run es fiable.

## 5. Fallos que no parecen del código

Candidatos claros a infraestructura (paso de preparación, timeout): solo **1** (Check external links, fallo de red transitorio). Pero **147 de 433 runs fallidos no tienen jobs** (fallo de arranque o de condición): Required merge gate en PR 32, Recommendations browser QA en push 17 y dispatch 9, Catalogue failure resilience 13, Post-deploy deep audit (workflow_run) 12, Reflow en PR 9. No se ha mirado la causa de cada uno; puede ser cancelación por concurrencia contada como fallo o fallos de plantilla. Pendiente de diagnóstico, no se afirma que sean infraestructura.
No aparece «Unable to fetch environment» en los pasos fallidos medidos.
Pasos que más fallan (código/datos reales): «Validate reading catalogue and fixture interactions» 65, «Audit exact production parity» 36, «Run Python contracts» 27, «Lighthouse assert» 24.

## Propuestas priorizadas (aplicar tras el 18/12, un cambio cada vez)

| # | Propuesta | Ahorro estimado | Riesgo |
|---|---|---|---|
| 1 | Reducir cancelaciones tardías en PR: las PR de producto gastan 6.689 min en runs cancelados por un push nuevo (gate 2.728, Reflow 1.524, Content indexes 1.164, Pa11y 682). Hacer que Reflow, Pa11y y Content indexes esperen a que la previa del gate (segundos) esté verde, o que corran solo con la PR lista, y empujar menos (el hook pre-push ya ayuda). | hasta ~3.000 min/semana (4 %) | Bajo-medio: un QA tarda en dar rojo |
| 2 | Ejecutar los QA de navegador (Reflow, Pa11y, Lighthouse, Visual) solo si el PR toca HTML/CSS/JS/plantillas; en PR de datos o docs saltarlos. | ≈820 min/semana medidos (1 %), más en PR de código que no toca front (no medido) | Medio: un QA necesario podría no correr; mantener la ejecución en main |
| 3 | Acortar el camino al gate (mediana 35 min con jobs de ~14): paralelizar «generados» con «contratos» o evitar la espera previa → artefacto en serie. | 10–15 min por push al gate; sin ahorro de minutos | Medio: tocar el orden del gate |
| 4 | Diagnosticar los 147 runs fallidos sin jobs (32 en el gate de PR): si son artefactos de concurrencia/condición, corregir su conclusión; si no, son pérdida de CI. | desconocido; hasta 1 re-ejecución por cada uno | Bajo (solo lectura primero) |
| 5 | Escalonar o limitar la concurrencia de los QA pesados en horas pico (10/12 08–12h, 12/12 06–07h): cola p90 14,7 min. Alternativa: runners más grandes para Contratos Python (13–17 min cada fragmento). | −5 a −10 min en picos | Bajo en escalonar, coste € en runners |

Distinto de lo ya pendiente: «Post-deploy deep audit» falla un 33 % y «Recommendations browser QA» un 58 % (sobre todo en push a main); revisar su causa antes que optimizar minutos.

## Verificación y pendientes

- Comprobado: el script corre completo y produce estas tablas con datos de la API; cifras copiadas de su salida.
- No comprobado: causa de los 147 fallos sin jobs; cola real de jobs con `needs`; paths por push (no por PR final).
- Se ha alcanzado el límite de tasa de la API durante la medición (cuota compartida); el script ya cachea jobs en `%TEMP%`.

Prompt para seguir: «Tras el 18/12, en un worktree nuevo, aplica la propuesta 4 de .ci/samuel52-medir-actions-2026-12-15.md (diagnóstico de runs fallidos sin jobs) y mide antes/después con .ci/medir-actions.py.»
