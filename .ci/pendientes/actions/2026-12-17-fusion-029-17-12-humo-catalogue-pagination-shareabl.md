---
estado: "[x]"
prioridad: "normal"
tarea: "17/12 Humo «catalogue-pagination-shareable-url» rojo en #2390 (run 49996631208, job 15412…"
pr: "#2390"
---
17/12 Humo «catalogue-pagination-shareable-url» rojo en #2390 (run 49996631208, job 154121075414: «segunda página con identificadores o portadas ausentes») y verde en otra PR el mismo día (run 49996641660). Causa medida: las tarjetas de las páginas 2+ se hidratan por fetch (`materialize` en assets/reading-catalogue.js) y el test hacía la captura justo tras el cambio de hash; #2390 solo toca el build de relacionados, no el JS ni el HTML. Arreglo permanente: la captura espera a que las tarjetas visibles tengan portada (PR jefe18/humo-paginacion-espera). [x] cuando esté en main y el humo no repita. Tarea jefe 17/12.
  - Verificado 17/12: qa/catalogue-pagination-shareable-url.mjs:8 espera a que las tarjetas visibles tengan portada; Recommendations browser QA (incluye el humo, workflow línea 165) verde en main, run 50152890384. Una sola ejecución verde: si el humo repite, reabrir.
