---
estado: "[ ]"
prioridad: "normal"
tarea: "Caso: «Sangre roja y poder azul» (9788417528973, ASIN 8417528970) tiene Kindle en Amazon…"
pr: ""
---
Caso: «Sangre roja y poder azul» (9788417528973, ASIN 8417528970) tiene Kindle en Amazon y la web no lo enseña.
Causas: el título trae «(… ) (INCIPIT EDITORES)» y la búsqueda título+autor en KindleStore no casa; la lectura de la
página de producto va a 60 libros/día y este nunca se leyó. Sistema: verificador de todos los publicados (API + página),
contrato «ningún libro sin un formato que existe» con muestra verificada, reparador en origen del título, cifras antes/después.
  - 24/12: sistema en main (getVariations + contrato tests/test_amazon_formatos_verificados.py con este caso de control), pero en producción la ficha sigue sin Kindle (solo tapa blanda y prueba Kindle Unlimited): formatos_amazon_buscados 2026-12-13; hoy discovery_reason = hito, entra en la cola de la próxima carga. 17.742 publicados aún en relleno metodo. Recomprobar la ficha tras la carga.
