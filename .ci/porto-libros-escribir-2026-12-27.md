# «Libros para escribir mejor» en las herramientas de escritura (27/12/2026, encargo portodiaz__p18)

Rama `porto/libros-escribir`. La PR lleva «NO FUSIONAR: falta que David vea las capturas» y no tiene auto-merge.

## Cambios
- `data/libros-para-escribir.json`: 23 libros (título, autor, ASIN, ISBN-13, herramientas, frase de para qué te vale), tag `davidporto-21`.
- `scripts/build-libros-escribir.py`: un solo generador que pinta 3 o 4 libros por herramienta al final de `<main>`, debajo de la
  herramienta y antes de la nota «Invitar a un café». Reutiliza `.tool-next`, `.id-cards`/`.id-card`, `.text-action` y el aviso
  `.affiliate-disclosure` de las listas, que ya existen: sin CSS ni JS nuevos. Enlaces `amazon.es/dp/<ASIN>?tag=davidporto-21`,
  `rel="sponsored nofollow noopener noreferrer"`, `target="_blank"`, `data-gc="escribir-<herramienta>"`. Con `--check` comprueba que
  las páginas están al día.
- 14 herramientas: diálogo, convenciones de diálogo, personajes, nombres, repeticiones, legibilidad, manuscrito, limpiador, variedad
  léxica, distribución de POV, contador, voz alta, metadatos, kit de prensa. He añadido «Convenciones de diálogo» porque también es de
  diálogo (el informe de monetización hablaba de 14). Ninguna de web ni de lectores.
- `tests/test_libros_escribir.py`: tag, rel, data-gc, 3 o 4 libros, bloque debajo de la herramienta y antes de la nota de apoyo, que
  cada herramienta de la lista tenga su bloque y que las de web y lectores no lo tengan, y que el generador esté al día.

## Comprobación de libros (Amazon.es, una petición cada 20 s, con curl, sin captcha)
Se comprobó que cada ficha existe, que es ese libro, que está en español y que se puede comprar. Del catálogo: Colomer, Cassany (Describir el
escribir), El arte de escribir ficción (Alba), Dillard, Cameron, Segovia, Palabros, Código Editorial (Rosal). Clásicos: King, McKee
(El guión, El diálogo, El personaje), Vargas Llosa, Snyder, Goldberg, RAE (Libro de estilo), Martínez de Sousa, Wood, Brande
(Círculo de Tiza), Cassany (La cocina de la escritura), Lodge, Vogler, Grijelmo.
Descartados: Kiko Amat *La Tarea* (preventa, 20/01/2027), Gordoa (envío en 6-7 meses), Syd Field (sin disponibilidad, idioma mal
puesto), Lamott y Fundéu (solo encontré ASIN B0 sin disponibilidad de papel), Kleon *Muestra tu trabajo* (no salió en español).

## Verificaciones
- `pytest tests/test_libros_escribir.py`: 24 aprobados. Tests rápidos de la norma: 62 aprobados. host-boundaries, return-journey,
  canonical-metamorphic, form-error-aria, salida_qa_js y gpt_modo: aprobados.
- Navegador (Playwright Chromium headless, servidor estático propio :8791, ya cerrado): las 14 herramientas a 390 y 1366 px tienen
  el bloque con 3-4 libros, debajo de la herramienta, sin desborde horizontal (scrollWidth = ancho) y sin errores JS. Cada herramienta
  responde a su uso (texto pegado y enviado; personajes añadiendo dos nombres; kit de prensa con sus campos obligatorios).
- Capturas: `C:/GIT/web-escritor/.ci/capturas-herramientas/` (bloque de cada herramienta a los dos anchos y página entera de
  diálogo, contador y kit de prensa). En las capturas del bloque a 390 px, la cabecera fija aparece encima: es efecto de la captura.

## Fallos y pendientes
- **GoatCounter no cuenta estos clics hoy**: las herramientas no cargan `script.js` y su CSP lleva `connect-src 'none'` (por
  privacidad). El `data-gc` ya está puesto; contarlo obliga a abrir la CSP de las herramientas, y eso lo decide David.
- Falta un ID de seguimiento propio de Amazon para «herramientas» (lo crea David en su panel); hoy se usa el tag general.
- ChatGPT (Edge 9263) estaba caído: no lo arranqué. La lista salió del catálogo y de búsquedas en Amazon. Las 23 frases las escribí yo,
  a partir del título y el subtítulo comprobados: conviene que David las lea.
- Main está rojo por un contrato que no tiene que ver con esto (`test_reading_builder_robustez`; también falla en local sobre
  c1e750791a3). Está apuntado en `.ci/pendientes/actions/2026-12-27-main-rojo-...`. Los contratos que miran el árbol publicado
  entero (support-nav, aria-live y backslash) quedan para Actions: en local construyen el catálogo.
