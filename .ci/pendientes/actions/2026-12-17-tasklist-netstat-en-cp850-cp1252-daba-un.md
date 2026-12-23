---
estado: "[x]"
prioridad: "normal"
tarea: "tasklist/netstat en cp850/cp1252 daba UnicodeDecodeError (2 fallos falsos en puerta_previa); arreglo: scripts/salida_windows.py + test_salida_windows.py"
pr: "#2448"
---
tasklist/netstat en cp850/cp1252 daba UnicodeDecodeError (2 fallos falsos en puerta_previa); arreglo: scripts/salida_windows.py + test_salida_windows.py
  - 23/12: verificado en Windows: tests/test_salida_windows.py pasa y pid_en_tasklist(pid propio)=True con tasklist real.
