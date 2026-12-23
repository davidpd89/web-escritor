---
estado: "[x]"
prioridad: "normal"
tarea: "P1 reading-failure-resilience (advisory) rojo en main: el filtro de precio máximo 0.01 no excluye ediciones"
pr: ""
---
P1 **Catalogue failure resilience (advisory) lleva rojo en main** (runs 50150494898, 50138826450 y 50152890396, push). Causa (log --log-failed): qa/reading-failure-resilience-browser.mjs:101 falla en todos los viewports y escenarios de fallo de mercado (connection-failure, http-503, malformed-json, wrong-shape, delayed-empty) con «Price filtering excludes editions above the limit»: con precio_max=0.01 sigue visible alguna ficha en lugar de []. Es una regresión del filtro de precio estático o de los datos de formatos_compra, no de la resiliencia al mercado.
  - Arreglo: reproducir en local con el QA, corregir el filtro o el dato y dejar el workflow verde en main.
  - Detección: la racha ya la avisa el pulso (racha_main, mínimo 2).
  - 23/12: verificado: Catalogue failure resilience verde en main (51310903464, 51253250695, 51224027814) tras #2453.
