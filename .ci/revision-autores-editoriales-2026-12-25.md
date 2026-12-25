# Revisión de autores y editoriales tras unificar firmas (#2983, #2989) — 25/12/2026

## 1) Retiradas (66 en `data/reading-author-retirements.json`)
- HEAD a la web (5 a la vez): **las 66 daban 404**, ninguna redirigía (solo el `404-redirect.js` de la web, que no las cubre).
- Arreglo de la clase: `reparto_workers.reglas_autores` genera un 301 por retirada (con y sin barra) en el `_redirects` del núcleo.
  Una heredera: esa. Varias: la de slug más parecido (`homer` → `homero`, `ana-oncina-tortosa` → `ana-oncina`); si ninguna se publica, índice de autores.
  Nunca redirige una ficha viva ni a un 404. Prueba: `tests/test_generos_retirados.py::AutoresRetiradosTest`.
- **Sin comprobar en producción**: el 301 saldrá con el siguiente despliegue; repetir el HEAD de las 66 después.

## 2) Muestra de 60 fotos + 60 biografías (semillas 1225/1226)
- Fotos: 60/60 coherentes (profesión, país, años vs libros). Ninguna foto con nacimiento posterior a su primera edición (0 de 835).
- Biografías: 58/60 coherentes. Homónimos que se cuelan (el detector `soltar_homonimos` solo mira año de nacimiento y «no debe confundirse»):
  - `sophie-collins`: bio de la poeta (1989) con libros «Cómo ayudar a los erizos» y «Shakespeare. Cuaderno de notas».
  - `eduardo-fernandez`: bio del político leonés; un libro suyo es de serpientes (otro Eduardo Fernández).
  Sin tocar el dato a mano (la carga lo regenera). Pendiente: señal de «ningún libro del catálogo casa con la persona de Wikidata» (hoy solo la pide la foto, `same_person`; la biografía no).
- Otras sospechas revisadas y descartadas: Benigni, Anne Berest, Seth Burkett, Pablo Rivero (son autores reales de esos libros).

## 3) Autores con 5+ libros sin foto ni biografía: 419 de 823
- 1.500 autores (133 con 5+ libros) no tienen aún entrada en Wikidata: son las fichas nuevas de la unificación; la carga las mira primero, es cola.
- 120 con ID de Amazon sin leer: el lector recorría el fichero en orden alfabético. **Arreglado**: `ids_de_autores(texto, libros_por_autor)` ordena por nº de libros y `reading-amazon-audit.py` lo pasa. Prueba en `tests/test_amazon_autores.py`.
- `Emily Brontë` (14 libros) salía «ambiguo (2)»: Charlotte Brontë la lleva de alias. **Arreglado** en `choose()`: el nombre principal gana al alias. Prueba en `tests/test_enrich_reading_authors_carga.py`.
- Sin foto aun con Wikidata (72): sin imagen libre o sin libro corroborado; es correcto (sin licencia no se publica).
- Pendiente (decisión): «Félix Lope de Vega y Carpio» (16) y «Lope de Vega»; «Tirso de Molina»: variantes de nombre que `unify_spellings` no une (riesgo de falsos positivos con nombres comunes). Autores colectivos (Varios autores, Disney, Marvel…) no necesitan bio.

## 4) Editoriales con más de 20 libros: 185
- Sin texto propio: 123 (la cola la genera el proceso de ChatGPT local por nº de libros; avanza por orden, no es fallo).
- Sin fuente que no sea tienda (web oficial): 144; sin Wikidata: 155 (el emparejado por prefijo ISBN solo casa 65 de 791 y no guarda la web P856).
- Pendiente: guardar `web` de Wikidata al emparejar y ampliar el emparejado; no se ha tocado (trabajo de red grande, fuera de esta tarea).

## Verificaciones
- `pytest` de test_generos_retirados, test_reparto_workers, test_enrich_reading_authors_carga, test_reading_enrichment, test_amazon_autores: verdes.
- Las 4 pruebas de la puerta de la norma: 58 verdes. `puerta_previa.py`: **se pasó de 10 min sin terminar** (anotado; la cubre Actions).
- No se construyó el catálogo ni se ejecutó el reparto real: las reglas de `_redirects` no se han probado con `wrangler`; el límite de 2.000 reglas del núcleo no se ha medido (añade 132).

## Prompt para seguir
«En web-escritor, tras la PR de revisión de autores (rev-autores-editoriales): repite el HEAD de las 66 retiradas en producción y, si hay homónimos, añade a `es_homonimo` la señal de ningún libro corroborado (sophie-collins, eduardo-fernandez).»
