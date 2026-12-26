# Comprobación de seis arreglos en la web y en los datos (26/12/2026)

Web publicada = despliegue de `f92f3aaaf89` (Deploy Pages, success 19:19 UTC). Datos = `data/reading-catalogue/libros`
de origin/main (`bda7bb5dee9`, iguales a los desplegados). Solo curl con 1 s de pausa, `git show` y Python por
trozos; sin navegador ni construir la web. Estado de la carga leído de la rama `catalogo-estado` (solo lectura).

Contexto clave: la última carga fusionada en main es la del 25/12 (21:42). La carga de hoy (run 51978026376, código
`6385de86`, que ya lleva los seis arreglos) seguía **en curso** a las ~19:40 UTC (job `intake`), con 4.126 altas
preparadas y 0 publicadas. Lo que solo se aplica en la carga (#3217, #3225, #3226) aún no puede estar en la web.

## 1) #3221 sagas, tomos y portadas — comprobado
- Sagas: el constructor de origin/main da 283 con todos los publicados (256 con la regla vieja: 27 nuevas, como dice
  la PR). La web pinta solo libros con portada real y no autopublicados: con ese filtro salen 267, y el sitemap
  publicado tiene exactamente esas 267 (0 de más, 0 de menos). De las 27 nuevas, 24 están publicadas (Ciudad
  Medialuna, Divergente, Africanus, Tokyo Babylon, Bocchi the Rock, Zelda…); faltan 3: Blue Exorcist, Kakegurui
  y La mazmorra integral, porque sus tomos con portada provisional no cuentan (Blue Exorcist: 3, 6, 10 y 16
  provisionales; solo 1 y 2 en la web). Las 16 de 283 sin página dan 404, que es lo esperado.
- Números de tomo: 0 libros pendientes de `saga_corregida` (la aplicó «Actualizar artefactos generados», #3232).
  Vinland Saga nº 29 → 29; Tomie 01/02 → 1/2.
- Portadas: 12 publicadas con tamaño que el mínimo viejo de 400 px retenía (Drácula 65 250×395, Zelda perfect
  edition 1 256×360, Undertaker 06 262×350, Ataque a los titanes 25, Una pareja de cucos 05, Trabuco 3, Tripas…).
  Ninguna «alargada» (proporción < 0,4, los dudú 370×1050) en la web: esas siguen fuera. La lista exacta de las ~15
  retenidas no está en datos versionados; no se ha podido cruzar una a una.

## 2) Sinopsis repetida de otra obra (#3218) — comprobado
- `tests/test_sinopsis_repetida_smoke.py`: 2 verdes sobre origin/main → 0 libros con la sinopsis de otra obra de
  otro autor (los 15 los quitó #3232).
- Búsqueda propia de textos idénticos (≥120 caracteres): 6 grupos con firmas distintas, 5 son la misma obra con el
  nombre escrito distinto (Hyuganatsu / Nekokurage Hyuganatsu…) y 1 es el texto genérico de Aranzadi (130 car.) en
  3 códigos, por debajo del mínimo del detector. Aparte (fuera del contrato, mismo autor): unos 24 grupos/60 libros
  de tomos distintos con la misma sinopsis de serie (Bocchi the Rock 01/04/06/08, Anatol Lapifia 3/4/5…).

## 3) Autores «Mª», «Etc», «AI» (#3217) — falla (pendiente de la carga)
- Quedan 5: `isbn-9788410859920` («Mª»), `isbn-9781996021552`, `-859`, `-750` («AI») e `isbn-9781021291172` («Etc»).
- Causa: la regla `autores` es de libro a libro y solo la pasa la carga completa (`reading_quarantine` →
  `reparar`); no ha habido carga fusionada desde #3217. `normalizar_autores` de origin/main sí deja limpios los 5
  (probado). No es un fallo de código: se arregla con la carga en curso. No se cambia nada.

## 4) Libros sin categoría pese a traerla de Amazon (#3225) — comprobado
- Web: 0 libros publicados con `categorias_amazon` y sin materia.
- Las 6.000 fichas del lector (catalogo-estado, 26/12) pasadas por `to_record` + `classify` de origin/main sin
  escribir nada: 5.636 con materia, 79 sin materia y sin categoría, y **9 sin materia que traen categoría**. Las
  materias: «Libros de texto» (7) y «Consulta» (2); solo hay esas 2, no 20. Las 9 traen únicamente el nodo raíz,
  que por diseño va a revisión (la PR medía 3 de 3.000).
- `pendientes.json`: 1.101 «sin materia», de ellos 75 con ficha del lector y solo 2 con categoría.

## 5) Muy leídos de autores nuevos (#3226) — no se ha podido comprobar (0 entradas aún)
- En la web han entrado 0: no hay altas nuevas en main desde el 25/12 (la carga con 4.126 altas sigue en curso).
- En las 6.000 fichas listas para la carga, 1.388 son de autores que no están en la web y «Patria (Andanzas)»
  (9788490663196) está entre ellas. Las opiniones están en el fondo del lector (`fondo.jsonl`, local del lector, que no
  se toca), así que no se ha contado cuántas tienen ≥ 50. Nota: Aramburu ya tenía 5 libros en la web.

## 6) Diez fichas de altas recientes — falla (1 clase, arreglada en PR)
Muestra al azar (semilla 20261226) de 932 altas visibles verificadas desde el 25/12. Título, autor, editorial,
precio y portada coinciden con los datos en las 10; las 10 portadas (og:image) responden 200 image/webp.
- **Falso**: «Textos recobrados 1919-1929» enseña como «Sinopsis de la editorial» el anuncio de un librero de usados
  («Barcelona. 24 cm. 462 p. … Este libro es de segunda mano…»). Misma clase en **12 fichas** publicadas.
- Raro: misma ficha con fecha 31/12/1995 (fecha de relleno de fin de año) y «Salamandra».
- Raro: «El Mentalista / Box» (H1 con el título inglés tras la barra); «Aula Magna Proyecto Clave Mcgraw Hill»
  (grafía de McGraw Hill); «Lions Roar / Los Leones Rugen» sin sinopsis (sale la descripción breve).
- Las fechas futuras no salen en el JSON-LD (`datePublished` vacío): coherente con no afirmar una fecha que no ha
  llegado.

## Arreglo (rama `porto-datos-web-2026-12-26`)
- `scripts/reading_sinopsis_librero.py`: detector único del anuncio de librero (ficha «Ciudad. NN cm. NNN p.»,
  «Encuadernación en tapa … de editorial», «Este libro es de segunda mano», «Firma anterior propietario»…).
- `sinopsis_google_books.sinopsis_de` (puerta común de Amazon, Google Books y almacén) ya no lo acepta.
- `reparar_en_origen`: regla `sinopsis_de_librero` que quita la sinopsis y su procedencia en la próxima carga.
- `tests/test_reading_sinopsis_librero.py`: 5 anuncios reales y 6 sinopsis reales que dicen «segunda mano» o «Ex
  Libris» y se quedan. Sobre el catálogo real acusa 12 y ninguna novela.

## Verificado
- Pruebas: la nueva, `test_sinopsis_google_books`, `test_sinopsis_almacen`, `test_amazon_ficha_completa`, las 4
  rápidas de la norma y `python scripts/puerta_previa.py` (16 contratos): en verde.
- `test_resumenes_propios`: 1 error de entorno local (permiso en la carpeta temporal de pytest); sale igual con el
  código de origin/main.

## Pendiente
- Ver la carga de hoy fusionada y repetir los puntos 3 y 5 (autores 0; altas de autores nuevos y «Patria»).
- Tras la próxima carga con la PR: 0 sinopsis de librero (`detecta_sinopsis_de_librero` sobre el catálogo).
- PR sin fusión automática, por encargo: la fusión la decide David.
