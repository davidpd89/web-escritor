# Pasada sobre PR abiertas (16/12/2026)

Una sola pasada, sin esperas. Excluidas #2345, #2331 y las PR del bot (automation/*).

| PR | Estado | Accion |
|---|---|---|
| 2371 | Contratos Python 3/3 rojo por codigo propio (test leia data/bot-books.json, ya no versionado) | Arreglado: quitado el test obsoleto, comentario del builder sin la ruta literal. Puerta local: 50 tests ok. Push. |
| 2393, 2391, 2379, 2370, 2369, 2359, 2356, 2351, 2340 | Conflicto (DIRTY) | No tocadas: no son los ficheros triviales ni consta que lo sean; pendiente de sesion propia |
| 2350 | Contratos 2/3 rojo de las 08:29 (workflow_run sin branches) | No tocada: workflow ADR 0008, lo lleva el jefe |
| 2365 | Contratos 2/3 + Sonar rojos | No diagnosticada en esta pasada |
| 2386 | Contratos 1/3 rojo (20:01) | No diagnosticada |
| 2383 | Humo del catalogo + Sonar rojos | No diagnosticada |
| 2396, 2398, 2390 | Rojos en content-indexes / previas (2390 es borrador: rojo a proposito) | No tocadas |
| 2343 | reflow 1/3 rojo | No diagnosticada |
| 2395, 2394, 2389 | Solo "Required merge gate" rojo (probable resultado agregado) | Sin accion |
| Resto con auto-merge | Esperando CI | Sin accion |

Heredados: worktree we-s70-foco NO retirado (#2392 sigue abierta). Linea de Sonar NO marcada (SonarCloud sigue en rojo en #2383/#2365).
Main: ultimo "Contratos en main tras fusionar" completado no cancelado = success; el ultimo esta en cola.
Pendiente de lo comprobado: el push de #2371 esta hecho, su CI no se ha visto.
