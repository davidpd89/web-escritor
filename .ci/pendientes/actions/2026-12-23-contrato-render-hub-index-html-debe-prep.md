---
estado: "[x]"
prioridad: "normal"
tarea: "Contrato render_hub==index.html debe preparar el mismo estado global que render_outputs (set_route_ages, load_texts); #2728 roja en Contratos 1/3 y Humo por omitirlo. Arreglo permanente pendiente: que render_hub/validate fijen ROUTE_AGES solos"
pr: "#2728"
---
Contrato render_hub==index.html debe preparar el mismo estado global que render_outputs (set_route_ages, load_texts); #2728 roja en Contratos 1/3 y Humo por omitirlo. Arreglo permanente pendiente: que render_hub/validate fijen ROUTE_AGES solos
  - 23/12: arreglo en la PR de triaje: validate() fija ROUTE_AGES (como OFFERS_SWEEP), sin llamada aparte en render_outputs, contrato tests/test_validate_fija_route_ages.py. [x] tras ver el humo y Contratos 1/3 verdes en main.
  - 23/12 20:05: verificado en main: tests/test_validate_fija_route_ages.py desde #2765 (12:52 UTC); main-contratos 51390918454 (17:10) verde en sus 3 jobs y PR posteriores con humo verde.
