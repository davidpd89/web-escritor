# Propuesta: pruebas de Audible y Kindle Unlimited junto a cada formato (11/12/2026)

**Estado: propuesta, sin publicar. Necesita el visto bueno de David** (añade algo visible en las fichas).

## Qué hay ya puesto (comprobado)

- #2081 (fusionada el 10/12): en la ficha, debajo de «Formatos y precios en Amazon», un enlace «Escúchalo con la prueba gratis de Audible»
  si el libro tiene audiolibro con precio comprobado. Destino `amazon.es/hz/audible/mlp/membership/plus?actionCode=…&tag=davidporto-21`
  (bonus de 10 € por prueba, según el plan de comisiones del 10/12), `rel="sponsored nofollow"`, evento `audible-prueba-ficha`.
  No sale en las tarjetas (compactas). Comprobado hoy: el enlace responde 200 y conserva `tag=davidporto-21` tras el redirect.
- No hay nada de Kindle Unlimited en ningún sitio. Kindle+ paga 3 € por prueba (la suscripción en sí no da comisión).
- Alcance hoy: 423 libros con audiolibro (la PR de formatos #2112 debería subirlo en las próximas semanas al encontrar los de Audible que no se mostraban).
  5 035 fichas con Kindle con precio.

## Propuesta

1. **Kindle Unlimited**: una línea igual que la de Audible bajo la lista de formatos, en las fichas con Kindle comprobado:
   «Lee en Kindle con la prueba gratis de Kindle Unlimited» → `https://www.amazon.es/kindleunlimited?tag=davidporto-21`
   (comprobado: redirige a `/kindle-dbs/ku2` con el tag; mismo `rel`, evento nuevo `kindle-unlimited-prueba-ficha`).
   *No se dice que el libro esté incluido en la suscripción*: la API de Amazon no lo indica y no se inventa. Si algún día lo indica,
   se podría cambiar a «Incluido en Kindle Unlimited».
2. **Audible**: se mantiene la línea y alcanza a más fichas por sí sola cuando entren los audiolibros nuevos (sin cambio de diseño).
3. Sin CSS ni JS nuevos (reutiliza la clase de la línea de Audible), así que no cambia la versión de los assets ni afecta a la velocidad.

Alternativa B (más visible, más trabajo de diseño): un enlace pequeño dentro de cada celda de formato. No recomendado ahora:
dentro de un `<a>` no caben más enlaces y habría que rehacer la celda. Se queda para cuando David pida cambios de diseño.

## Antes / después (simulación sobre la ficha real en producción, «La casa de la ciénaga», con Kindle y audiolibro)

El recuadro discontinuo marca lo nuevo; el resto es la página tal cual.

| | Escritorio | Móvil |
|---|---|---|
| Antes | ![](ia-formatos-2026-12-11/antes-escritorio.png) | ![](ia-formatos-2026-12-11/antes-movil.png) |
| Después | ![](ia-formatos-2026-12-11/despues-escritorio.png) | ![](ia-formatos-2026-12-11/despues-movil.png) |

## Si se aprueba

PR pequeña en `scripts/build-reading-catalogue.py` (`kindle_unlimited_trial`, hermana de `audible_trial`), con su test en
`tests/test_reading_formats.py` y el evento en `data/analytics-events.json`. Medir 2–4 semanas como Audible (clics frente a altas en el panel).
Preguntas para David: ¿vale el texto?, ¿en todas las fichas con Kindle o solo en las que no estén en oferta?
