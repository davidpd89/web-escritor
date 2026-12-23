---
estado: "[x]"
prioridad: "normal"
tarea: "jefe19 16/12: enganchar qa/recorrido-clics-escritorio.mjs al flujo de jefe16 (bugs-web-no…"
pr: "#2365"
---
jefe19 16/12: enganchar qa/recorrido-clics-escritorio.mjs al flujo de jefe16 (bugs-web-nocturno.yml, #2365): `node qa/recorrido-clics-escritorio.mjs publicada escritorio.json` + `--fuente escritorio=...` y adaptador `escritorio: _hallazgos_lector` en LECTORES de scripts/bugs_web.py. No lo toco: #2365 sin fusionar y workflows son de jefe15/jefe16.
  - 23/12: verificado en main. scripts/bugs_web.py tiene LECTORES escritorio (_hallazgos_escritorio) y el comando node qa/recorrido-clics-escritorio.mjs publicada escritorio.json; bugs-web-nocturno.yml lo nombra
