---
estado: "[ ]"
prioridad: "normal"
tarea: "Contratos en main rojo a las 23:02 del 23/12 (run 51459246503): test_catalogue_index (node decode) y test_comparador_ediciones (KeyError 'offers', «La más económica»)"
pr: ""
---
Contratos en main tras fusionar rojo (run 51459246503, 23/12 23:02; 6 rojos en 3 días): test_catalogue_index.test_js_decodes_like_python… (CalledProcessError de node) y test_comparador_ediciones (KeyError 'offers'; falta «La más económica»).
  - Pendiente: ver si #2838 (00:16 del 24/12) lo deja verde; si no, arreglar los dos contratos o el código que cambió el esquema de ediciones.
  - Método ya vigente: puerta_previa antes del push; main rojo hace fallar todas las PR.
  - 24/12: sigue roja tras #2838: run schedule 51483739949 (01:35) con 7 contratos: test_comparador_ediciones (3, KeyError offers / «La más económica»), test_catalogue_index (node), test_reading_sheet_import_smoke (claves de mercado sin clasificar), test_materializar_generados (fuentes de builders), test_reading_dia_despliegue (un solo reloj). Bloquea cargas y PR.
