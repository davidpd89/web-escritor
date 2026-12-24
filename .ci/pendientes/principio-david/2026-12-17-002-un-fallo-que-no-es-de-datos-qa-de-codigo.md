---
estado: "[ ]"
prioridad: "normal"
tarea: "Un fallo que no es de datos (QA de código rojo en main) no debe hacer perder la carga: #2…"
pr: "#2259"
---
- Un fallo que no es de datos (QA de código rojo en main) no debe hacer perder la carga: #2259 hace que la PR de datos se reanude en vez de rehacerse. Falta además que un cambio de motor no entre con el QA de navegador rojo; se revisa tras el 18/12, cuando la CI deje de estar congelada.
  - 24/12: #2259 fusionada (14/12). Lo de que un cambio de motor no entre con el QA de navegador rojo no está: el ruleset de main solo exige public-artifact-contract y Marcadores de salto de CI, y la normativa del 23/12 prueba el QA tras desplegar. Decisión de David/jefe: exigir o no el QA de navegador.
