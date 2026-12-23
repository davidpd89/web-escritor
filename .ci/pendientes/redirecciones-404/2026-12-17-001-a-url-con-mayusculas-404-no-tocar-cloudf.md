---
estado: "[x]"
prioridad: "normal"
tarea: "A) URL con mayúsculas → 404. NO tocar Cloudflare. (1) 404.html redirige en el navegador a…"
pr: ""
---
A) URL con mayúsculas → 404. NO tocar Cloudflare. (1) 404.html redirige en el navegador a la versión en minúsculas si existe (comprobar que funciona hoy); (2) contrato en la puerta de enlaces/SEO ya existente: ningún href/canonical/sitemap/og:url interno con mayúsculas en la ruta; arreglar en el builder de origen con test; (3) URL externas con mayúsculas que dan 404: impacto bajo, aceptadas. Estado: hecho en la PR jefe13 (404-redirect con minúsculas + contrato uppercase-path en check-internal-graph; 0 casos en origen). Pendiente CI/fusión.
  - 23/12: verificado en vivo. /Recomendaciones/ sirve el 404 con /assets/404-redirect.js (pasa la ruta a minúsculas, toLowerCase); contrato de mayúsculas en scripts/check-internal-graph.py; #2352 y #2371 fusionadas
