---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **Rachas en rojo en main que nadie ve:** `reading-failure-resilience` lleva 37 seguido…"
pr: "#2452"
---
P1 **Rachas en rojo en main que nadie ve:** `reading-failure-resilience` lleva 37 seguidos y `recommendations-browser-qa` 16.
  - Arreglo: f1 para resilience y a3 para browser-qa. La detección automática de rachas va en f3.
  - Falta: reading-failure-resilience sigue en failure en main (runs 50150494898 y 50138826450); su run 50152890396 estaba pendiente. recommendations-browser-qa ya verde en main (50152890384). La detección automática de rachas (f3) no existe aún (scripts/pulso.py no la tiene).
  - Hecho en PR #2452: `racha_main` con mínimo 2 y ids de run (incluye los advisory). Sigue `[ ]` hasta verificar un aviso real tras fusionar; la racha de resilience tiene fila propia (2026-12-18-p1-reading-failure-resilience).
  - 23/12: verificado: el pulso real (51306649607) avisó «racha roja en main: Controlador de fusión 10 seguidos, Sitewide Reflow QA 4, Recommendations…»; reading-failure-resilience verde en main (51310903464).
