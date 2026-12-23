---
estado: "[x]"
prioridad: "normal"
tarea: "b7b: humo del catalogo intermitente en reading-catalogue-browser.mjs:184 (waitForFunction scrollY===0, 2 de 60 fallos recientes del gate, run 50144294426) -> scrollTo reintentado dentro de la espera con Math.round(scrollY)<=1 (misma familia de esperas de hidratacion que la fila 029, humo distinto: paginacion)"
pr: "#2436"
---
b7b: humo del catalogo intermitente en reading-catalogue-browser.mjs:184 (waitForFunction scrollY===0, 2 de 60 fallos recientes del gate, run 50144294426) -> scrollTo reintentado dentro de la espera con Math.round(scrollY)<=1 (misma familia de esperas de hidratacion que la fila 029, humo distinto: paginacion)
  - 23/12: verificado: arreglo en main (Math.round(scrollY) en qa/reading-catalogue-browser.mjs); en 100 runs de la puerta (23/12) el humo corrió 6 veces, 0 fallos por scrollY (el único rojo, 51269798229, fue render_hub de #2728).
