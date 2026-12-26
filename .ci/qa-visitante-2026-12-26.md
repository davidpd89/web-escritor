# QA como visitante en la web publicada (26/12/2026)

Encargo de David: recorrer https://davidportodiaz.com como un visitante (lo que se ve, lo que tarda, lo que carga y recarga).
Zona: fichas, autor, editorial, saga, buscador, Kindle, Audiolibros, Novedades, categorías, índices, enlaces de Amazon.
No entraban el panel de filtros ni la cascada de /recomendaciones/, ni `assets/reading-catalogue.js`.

Cómo: Playwright 1.62 con su Chromium headless, perfil temporal, un navegador cada vez y cerrado al acabar. Probado en
Pixel 7 con red normal, en Pixel 7 con 4G lento (562 ms de latencia, 1,6 Mb/s y CPU ×4) y en PC a 1366×800. Cada paso
graba sus cambios visibles con el tiempo (h1, lo marcado, la opacidad, la altura del documento, el desplazamiento y las
imágenes en blanco), además de los cambios de diseño (CLS), las tareas largas y los errores de consola y de red.
He mirado las capturas.

## Fallo arreglado en esta PR (reproducido 3 veces: 2 en móvil y 1 en PC)

**«Más del autor» lleva a «0 autores» en el 99 % de las fichas que lo muestran.**
- Recorrido: Google → ficha `/recomendaciones/libros/los-extranos-habitos-de-tsumiki-ogami-05-9791388553677/` → «Más del autor»
  → `/recomendaciones/autores/#q=Miyu%20Morishita` → «0 autores. Hay una opción para ampliar…», también con la pestaña
  «Todos». Si escribes el nombre a mano en el buscador de Autores, sale lo mismo. En PC pasa igual con «Javier Dols Juste».
  Con un autor que sí sale en el índice (M.C. Beaton) aparece «1 autor».
- Capturas: [móvil](visitante-2026-12-26/01-movil-mas-del-autor-0-autores.jpg), [PC](visitante-2026-12-26/02-pc-mas-del-autor-0-autores.jpg).
  El resultado sale a los 4,6–5,4 s de abrir la página.
- Causa: `scripts/build-reading-catalogue.py:2326` (`more_author_link`) solo comprobaba que el autor tuviera ficha. Pero el
  índice solo lista autores que no son «finos» (`author_is_thin`, línea 5754, aplicado en la 7684). Un autor fino tiene un
  solo libro y no tiene biografía. Su página existe pero sale con `noindex`, y es justo el caso en que se pinta «Más del autor».
- Arreglo: si el autor es fino, no se pinta el enlace (línea 2345). Los otros enlaces de autor de la ficha siguen igual.
- Medida con `data/` de origin/main (31.037 fichas publicadas): antes, 14.453 fichas con «Más del autor», de las que
  **14.327 llevaban a «0 autores»**. Después quedan 126 enlaces, todos a autores que salen en el índice.
- Prueba: `tests/test-reading-more-author-link-needs-author-page.py::test_autor_fino_no_enlaza`. Falla sin el arreglo
  (pinta el enlace) y pasa con él. Hay otra prueba nueva para un autor bibliográfico con biografía, que sigue enlazando.

## Observaciones sin arreglar (otra zona o decisión de diseño de David)

1. **Buscar en el índice de Autores descarga las 79 páginas del índice.** Son unos 23 KB comprimidos por página, así que
   cada búsqueda baja ~1,8 MB y analiza ~12 MB de HTML. El resultado tarda 4,6 s en PC con red normal. El código está en
   `assets/reading-catalogue.js:404` (`readPage` de cada `/pagina/N/`), que no es de mi zona. Propuesta: un índice
   JSON ligero (nombre y slug) para buscar.
2. **Portada en móvil, primera visita de la sesión:** el vídeo de introducción (`index.html:428`, `.intro__video`) tapa el
   botón del menú. Un toque en el menú no lo abre, y Playwright tardó 8,7 s en poder pulsarlo. Con «Entrar», el menú
   responde enseguida. Es diseño (sale una vez por sesión, `dp-intro-seen`). [Captura](visitante-2026-12-26/03-movil-intro-tapa-menu.jpg).
3. **Ficha en 4G lento:** primer pintado a 4,3 s y carga completa a 7,3 s en frío. El HTML llega en 0,1 s, pero la ficha
   pide 21 hojas CSS (13 bloquean el pintado) y carga `reading-catalogue.js` (164 KB). Antes del pintado, la altura del
   documento pasa de 15.232 a 7.018 px, fuera de la vista y con CLS 0. Propuesta de rendimiento: juntar las CSS de la
   ficha. Es un cambio grande y no lo toco aquí.
4. **Las tarjetas abren la ficha en otra pestaña** («Ver ficha», y portada y título cuando no hay Amazon). Portada y
   título van a Amazon. En móvil, eso significa que no hay «atrás» entre el catálogo o la saga y la ficha. Es diseño
   (`build-reading-catalogue.py:4229-4234` y `list_book`, línea 5945).
5. **La guía emergente «¿Te enseño esta página en medio minuto?»** tapa las primeras tarjetas del catálogo en móvil
   unos 4 s después de cargar. Es diseño (`guia-web.js`). [Captura](visitante-2026-12-26/04-movil-catalogo-guia-emergente.jpg).
6. **El buscador del catálogo enseña estados intermedios.** Con «m.c. beaton» salen 4 resultados y ~120–370 ms después
   se reordenan. Con el ISBN, en una de las dos vueltas salieron un momento «13.387 libros» antes de quedar en 1.
   Ocurre en `reading-catalogue.js`, fuera de mi zona.

## Comprobado y correcto

- Recorrido 1 (móvil y PC): ficha → autor → atrás → editorial → atrás → saga. Cada paso tarda 0,2–1,6 s en móvil y
  0,1–0,8 s en PC. Atrás vuelve a la misma posición, sin imágenes en blanco y con CLS ≤ 0,007.
- Recorrido 2: portada → «Entrar» → menú → Catálogo (1,2 s) → «Novela» → desplazar → autor de una tarjeta → atrás. Vuelve
  a la misma posición (576 px) con «Novela» y «1 activo» marcados y 6.547 libros.
- Recorrido 3: buscar por título, autor, ISBN, con errata («agata raisn»: «3 libros parecidos») y sin tildes («el nino
  con el pijama…») da el libro correcto en 0,1–1,1 s. Teclear va fluido: 30 letras en 0,45 s y la peor tecla tarda 192 ms.
- Recorrido 4: Kindle (2,1 s, 214 páginas), Audiolibros (1,4 s, 49 páginas), Novedades de la semana (0,7 s) y los índices
  de Autores y Editoriales, con página 2 y vuelta atrás, conservan la posición. No hay imágenes en blanco ni errores de consola.
- Recorrido 5: los enlaces de Amazon de ficha, saga, autor, Kindle, Novedades y editorial llevan todos
  `tag=davidporto-21` y ninguno está tapado. Los que tienen dos códigos de Amazon son formatos distintos (tapa blanda y
  Kindle). Pulsé «Ver en Amazon» en la ficha de Agatha Raisin 2: abre el mismo libro en Amazon, sin iniciar sesión ni comprar.

## Descartado (no era un fallo de la web)

- Un «Target crashed» de la pestaña tras varias búsquedas lo provocaba mi propio `timeout 55`, que mataba el renderizador.
  Sin él, la pestaña sigue viva a los 72 s.
- La caché de retroceso no se usa porque Playwright la desactiva (`BackForwardCacheDisabledByCommandLine`). No es concluyente.

## Verificación y pendientes

- Comprobado en local: la prueba nueva (falla sin el arreglo y pasa con él), las pruebas rápidas de la norma y
  `import-reading-sheet.py --check` (resultados en la PR).
- Pendiente: CI de la PR. La comprobación en la web publicada, tras fusionar y desplegar, debe ver que la ficha de
  Tsumiki Ogami 05 ya no muestra «Más del autor».
- La PR lleva «NO FUSIONAR: la revisa el jefe». Las observaciones 1 a 6 quedan para David o para la sesión dueña del catálogo.
