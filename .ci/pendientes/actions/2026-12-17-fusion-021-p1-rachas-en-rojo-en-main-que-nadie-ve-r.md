---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **Rachas en rojo en main que nadie ve:** `reading-failure-resilience` lleva 37 seguido…"
pr: "#2452, #2781"
---
P1 **Rachas en rojo en main que nadie ve:** `reading-failure-resilience` lleva 37 seguidos y `recommendations-browser-qa` 16.
  - Arreglo: f1 para resilience y a3 para browser-qa. La detección automática de rachas va en f3.
  - Falta: reading-failure-resilience sigue en failure en main (runs 50150494898 y 50138826450); su run 50152890396 estaba pendiente. recommendations-browser-qa ya verde en main (50152890384). La detección automática de rachas (f3) no existe aún (scripts/pulso.py no la tiene).
  - Hecho en PR #2452: `racha_main` con mínimo 2 y ids de run (incluye los advisory). Sigue `[ ]` hasta verificar un aviso real tras fusionar; la racha de resilience tiene fila propia (2026-12-18-p1-reading-failure-resilience).
  - 23/12: verificado: el pulso real (51306649607) avisó «racha roja en main: Controlador de fusión 10 seguidos, Sitewide Reflow QA 4, Recommendations…»; reading-failure-resilience verde en main (51310903464).
  - 23/12 (PR #2781): la racha de recommendations-browser-qa del 20 al 23/12 (último verde de693ec01, run 50618217638; rojos 50629184359…51345059831) sí se vio (pulso 51306649607), pero no la paró nada: desde #2754 la QA pesada no corre en las PR y #2577, #2580-#2582, #2686, #2728, #2744 y #2745 cambiaron el catálogo sin ella. Causa del rojo de filtros: cinco copias de la regla en los QA; ahora es una sola (catalogueRules, tests/test_reglas_catalogo_unica.py). Los 7 rojos restantes, en la fila 2026-12-23-qa-catalogo-7-rojos-de-recommendations-b.
