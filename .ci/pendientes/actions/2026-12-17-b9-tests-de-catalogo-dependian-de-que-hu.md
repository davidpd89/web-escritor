---
estado: "[x]"
prioridad: "alta"
tarea: "b9: tests de catálogo dependían de que hubiera descuentos de los últimos 3 días"
pr: "#2446"
---
Problema (run 50146505952, PR #2399/#2444): 'Contratos Python (1/3)' (test_published_cards_show_every_current_discount, assertGreater(expected, 0)) y 'Humo del catálogo' (waitForFunction .catalogue-format__off.is-current, 30 s) fallaban en toda PR porque el último barrido de precios en main es del 13/12 y hoy (17/12) no hay descuentos con ≤3 días (OFFER_MAX_DAYS). Causa raíz del barrido parado: desde el 15/12 las cargas nocturnas reanudan los datos de la PR del bot abierta (roja por main/QA) 'sin nueva consulta', así que no consultan Amazon; PR roja → sin barrido → sin descuentos → tests rojos → PR roja (círculo). Solución: el contrato pasa a 'insignia si y solo si hay descuento vigente' (0 vigentes ⇒ 0 insignias) y el humo espera la insignia solo si best>0; la antigüedad del barrido solo avisa (warnings / ::warning::). Pendiente: tras fusionar, comprobar que la siguiente carga consulta Amazon y el barrido vuelve a ser de hoy.
  - 23/12: verificado: #2446 fusionada; main-contratos verde (51309264233) y Precios Amazon (reading-prices-sync) verde a diario 19-22/12.
