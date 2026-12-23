---
estado: "[x]"
prioridad: "alta"
tarea: "15/12 20:00 ARQUITECTURA CI (prioridad 1, pedido de David): solución total y duradera, no…"
pr: ""
---
15/12 20:00 ARQUITECTURA CI (prioridad 1, pedido de David): solución total y duradera, no parches. Causa estructural: lo obligatorio por PR son ~22 jobs (gate 12 + content-indexes 3 + Pa11y 4 + Reflow 2 + Lighthouse + visual) con 20 runners de cuenta -> techo ~4 pushes de PR/h. Método skill cambio-arquitectura: GPT High (r-ci-arq-1) + crítica, ADR 0008, fases con cuarentena/paridad, contratos sobre YAML, métrica diaria con aviso. Sin tocar workflows hasta el ADR.
  - 23/12: hecha. ADR 0008 (#2350) y ADR 0009 (#2366) están en docs/decisiones y fusionados; el ruleset ya no exige lighthouse, pa11y, reflow ni content-indexes
