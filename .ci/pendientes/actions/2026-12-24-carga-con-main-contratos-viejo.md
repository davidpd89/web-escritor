---
estado: "[ ]"
prioridad: "alta"
tarea: "Carga del 23/12 (51399611620) caída en la puerta tras 4 h: main-contratos ya solo corre a las 21:20/10:20 UTC, el cron de las 21:20 no saltó y main_verde dio por buena la verde de las 17:10 con dos contratos rotos después (#2811 fixture sin segundo bloque, #2796 render_categories_index)."
pr: "#2833"
---
Carga del 23/12 (51399611620) caída en la puerta tras 4 h: main-contratos ya solo corre a las 21:20/10:20 UTC, el cron de las 21:20 no saltó y main_verde dio por buena la verde de las 17:10 con dos contratos rotos después (#2811 fixture sin segundo bloque, #2796 render_categories_index).
  - Arreglo: los dos tests (#2833).
  - Permanente: main_verde.py --esperar relanza main-contratos si la última terminada es de otro commit y tiene más de 3 h (REFRESCO_H), y la espera; job `contratos` con actions: write. Cerrar al verlo en una carga real (aviso «Main sin comprobar» en el job contratos).
  - Sin bloqueo: el título «A» de isbn-9781329655430 lo apartó la cuarentena (reparar_en_origen titulo_vacio), como debía.
  - 24/12: sigue abierta; la carga 51472105310 (00:20) se paró a tiempo por main rojo («La PR de datos caería en la puerta con tests/test_catalogue_index.py, test_materializar_generados.py…»), no por verde viejo; falta ver el aviso «Main sin comprobar» en una carga real.
  - 24/12 08:10: carga 51485895680 (verde, publicó) esperó 27 min a 51483739949 (roja) y en intake vio 51492759848 en curso y siguió sin mirar el rojo. Arreglo en main_verde.py: con una en curso y la anterior terminada roja, repite sus contratos sobre el HEAD. Cerrar al ver una carga real con el aviso «Main sin comprobar» o «anterior terminada en rojo».
