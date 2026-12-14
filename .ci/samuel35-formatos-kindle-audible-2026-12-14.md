# samuel35 · Kindle / Audible / tapa dura que Amazon vende y la web no enseñaba (14/12/2026)

## Hecho
- **Medición antes** (240 libros publicados sin Kindle o sin audiolibro, semilla 20261214, pool 24 407): **40 libros (16,7 %) perdían 44 formatos** que Amazon vende con precio: 23 Kindle, 9 audiolibro, 11 tapa dura, 1 tapa blanda. Datos: `.ci/datos/muestra-formatos-antes-2026-12-14.json`.
- **Causas por clase** (formatos perdidos): 25 «buscado con el método antiguo y pendiente de repetir» (relleno de 1200 libros/día, ~16 días), 13 «fuera de los 10 resultados» (11 son tapa dura: la búsqueda del Kindle no puede traerla), 3 nunca buscados, 1 hito pendiente, 1 oferta no válida, 1 búsqueda del Kindle vacía por el autor. El caso de control no era un fallo del título: **«Antonio Liz Vázquez» + título devolvía 0 resultados y el título solo devolvía el Kindle**; además la ficha nunca se leyó (la lectura de la página va a 60 al día: 205 de 240 sin leer).
- **Arreglo en origen** (PR de esta rama):
  - `getVariations` (Creators API, doc oficial: variaciones de un ASIN) desde el ASIN del libro devuelve Kindle, Audible y tapas con precio, título, autor e idioma en **una petición** (`CreatorsPrices.variations`, `variation_offers`). Comprobado con el caso de control y con un libro con los cuatro formatos. Los hermanos de otro idioma, otro autor, otro tomo o sin precio se descartan.
  - La carga lo usa primero para todo libro en cola de búsqueda; la búsqueda de Kindle solo se hace si faltan; y si la del autor viene vacía se repite **solo con el título** (`discover_title`).
  - Una consulta accesoria con 400 aparta el libro, no la carga (`ask(..., soft=True)`); 429/5xx siguen igual.
  - Ritmo: `BACKFILL_BOOKS_PER_DAY` = cupo diario de Amazon (8640), sin tope propio; `DISCOVERY_METHOD_DAY` = 15/12 para que todo libro buscado antes se repita una vez. Estimación: ~24 000 libros × ~2,7 peticiones (medido: 647 para 240 libros, con precios) ≈ **7-8 noches** (antes ~16-20).
  - Regla `editorial_en_titulo` en `scripts/reparar_en_origen.py` con detector compartido `reading_titles.titulo_sin_editorial` (solo la editorial propia del libro al final entre paréntesis, p. ej. «(INCIPIT EDITORES)»; 750 títulos publicados). Idempotente; el matching con Amazon ya tolera el título con o sin editorial.
  - `muestra_formatos_amazon.py` reescrito: `antes`, `despues`, `fixture`.
  - Lección `formato-amazon-perdido-por-busqueda-textual` en `config/lecciones.json`.
- **Contrato**: `tests/test_formatos_verificados.py` con `tests/fixtures/formatos_amazon_verificados.json` (41 libros reales + caso de control): tras la carga con la respuesta guardada cada libro tiene todos los formatos verificados, el de control con Kindle `B0HS6PV9TV`; y un libro de la muestra no puede quedar publicado sin el formato y sin búsqueda pendiente (vale 45 días). `tests/test_formatos_variaciones.py` (unidad).
- **Medición después** (mismos 240 libros, carga real `refresh_offers` con Amazon real sobre copias, noche del 15/12 simulada): **44 de 44 formatos recuperados, 0 pendientes**, 647 peticiones, 0 fallos. Datos: `.ci/datos/muestra-formatos-despues-2026-12-14.json`.

## Comprobado
- `pytest` de `test_formatos_variaciones`, `test_formatos_verificados`, `test_reading_formatos_digitales`, `test_formatos_perdidos`, `test_reading_amazon_market`, `test_reparar_en_origen`: verdes en local (ver resultado final en la PR).
- Llamadas reales a Amazon: caso de control (variations: Kindle `B0HS6PV9TV` 5,99 €), ASIN inválido (200 con error, tratado como fallo del libro), ASIN mal formado (400, `RuntimeError`, ahora aparta el libro).

## Pendiente / límites
- El catálogo (`data/`) no se toca desde aquí: los 40 libros de la muestra y el resto se corrigen en las próximas cargas nocturnas del bot (7-8 noches). `scripts/formatos_perdidos.py --estricto` avisa si el relleno se atasca (14 días de gracia).
- La «verdad» de la medición es getVariations (puede faltar algún formato no agrupado por Amazon, que solo una búsqueda manual vería); la lectura de la ficha HTML (`discover_page_formats`, 60/día) queda como respaldo, sin cambios.
- El filtro de idioma de las variaciones se añadió tras la medición «antes»: la cifra «después» es conservadora.
- Suites que necesitan la web generada (`pagefind`, `qa_postmerge`…) no se ejecutaron en local (fallan por ficheros ausentes, ajeno a este cambio).
- Otro trabajador lanzó `muestra_formatos_amazon.py medir 220 35` a la vez con las mismas credenciales: las dos tandas compartieron el 1 req/s.

## Prompt para continuar
«Repo web-escritor, lee .ci/samuel35-formatos-kindle-audible-2026-12-14.md. Tras 2-3 cargas nocturnas con DISCOVERY_METHOD_DAY=15/12 ejecuta `python scripts/formatos_perdidos.py` y repite `muestra_formatos_amazon.py antes 200 <semilla>`: la cifra de libros con formato perdido debe bajar de 16,7 % a cerca de 0 y los pendientes 'metodo' bajar cada noche.»
