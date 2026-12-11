# ia-formatos — formatos y enlaces de Amazon (11/12/2026)

Rama: `ia-formatos-2026-12-11`. Estado (11/12 16:00 UTC): #2112 FUSIONADA (14:36Z). Carga de relleno lanzada (run 48804986973, `gh workflow run reading-catalogue-sync.yml --ref main`, ~3,5 h: acaba hacia las 18:10Z); su PR de datos y la comprobación en producción siguen pendientes (§6).

## 1. Causa (por clase), medida con Amazon

Muestra real: 60 fichas de libros 2024-2026 elegidas al azar (semilla 7), comparadas con el selector de formatos de su
ficha de Amazon.es. **13 de 60 (22 %) tenían algún formato que la web no enseña**; Kindle: 9 de los 23 que existen (39 %)
faltaban; audiolibro: 2 de 4. Extrapolado a los 23 137 publicados: ~3 400 libros sin su Kindle, ~600 sin audio (orden de
magnitud, no cifra exacta). En el catálogo solo 5 400 tienen Kindle (23 % de los de 2026).

Causas, todas de clase y todas en `scripts/reading_amazon_market.py`:

1. **Consulta**: `discover()` buscaba «título entero + autor» en KindleStore. Con subtítulo y serie («… : 3 (28 días)»,
   «… : Libro 2 (Romantasy)») Amazon respondía vacío: 5 de 9 Kindle que existen. Con título corto + autor, 9 de 9.
2. **Descarte**: el Kindle devuelto se tiraba si el título no era idéntico (`title_matches` exige texto entero o prefijo):
   serie entre paréntesis o subtítulo distinto. `same_title` (más tolerante) solo se miraba después, y nunca llegaba.
3. **Audible**: nunca se buscaba (el índice KindleStore no lo trae; el índice `All` lo entierra bajo el papel) y su
   encuadernación en Creators.es, «Audible Audiolibro», no estaba en `BINDINGS`. Con índice `Books` + palabra «audible» sale el primero.
4. **Precio mínimo 1 €**: un Kindle a 0,99 € («El tao para ti») se descartaba como precio raro (y `build-reading-catalogue.py` lo rechazaba).
5. **Momento**: un libro que entra por el alta de Amazon sale con `precios_amazon_revision` = hoy y sin búsqueda de formatos
   (`price_book`); como `refresh_offers` solo recorre los no revisados hoy, su Kindle esperaba a la noche siguiente
   («Sigue adelante»: sin `formatos_amazon_buscados`, Kindle B0HTK9PJ4X a 7,99 € en Amazon). Los 1 005 libros sin buscar son los de hoy.
6. Lo demás descartado: no hay reversión que lo oculte (#2101/#2103 no tocan datos ni `format_box`); la ficha muestra «Buscar»
   cuando falta el formato. Kindle Unlimited no sale en la API (el 0,00 € de KU solo está en la ficha web).
7. No se puede arreglar leyendo fichas: el bucle de auditoría local (`reading-amazon-audit.py run`) está apagado desde el 19/11 a propósito
   (requiere `PERMITIR_SCRAPING_AMAZON_ES=1` y orden de David) y `page_formats_per_run` es 0. **No se ha reactivado.**
   Las 61 fichas leídas para medir fueron una comprobación puntual a petición de la tarea.

## 2. Arreglo (hecho en la rama)

- `discover()`: título corto (`search_title`) + autor; `discover_audio()`: `Books` + «audible»; solo si el libro tiene o acaba de encontrar Kindle (mitad de peticiones).
- `select_offers`: Kindle/audio sin ISBN valen con el mismo título tras quitar subtítulo y serie (`digital_title_matches`), mismo autor y
  idioma español (Audible no declara idioma); no valen otra edición (marcas, ahora incluye «adaptación gráfica», «cómic»…) ni otro tomo.
  El título idéntico gana a uno parecido más barato. Suelo de precio 0,99 € solo en digital (y en `build-reading-catalogue.py`).
- `refresh_offers`: cola `discovery_queue`: nuevos/hitos/esperas sin tope y **relleno por cambio de método** (`DISCOVERY_METHOD_DAY` = 12/12) de los
  libros ya buscados con el método viejo y sin Kindle o sin audio, los más recientes primero, hasta `BACKFILL_BOOKS_PER_DAY`=1800 libros/día en total
  (≤3 600 peticiones; el resto de las 8 640 es el barrido de precios). Un libro con precio del día se busca esa misma noche.
- Verificación contra Amazon con la muestra: **9 de 9 Kindle y 1 de 2 audios recuperados** (el otro audio está publicado con otro título, «Conversaciones con Dios 2»).
- Tests: `tests/test_reading_formatos_digitales.py` (14 casos, con ids de la muestra); fallan 8 de 11 con el código anterior.
  `tests/test_reading_amazon_market.py` 53 OK. Lección `formatos-digitales-se-encuentran-y-se-aceptan` en `config/lecciones.json`.

## 2b. Segundo hallazgo: formatos guardados pero invisibles

309 Kindle/audio estaban en `formatos_compra` (los trajo la auditoría de fichas de noviembre) **sin precio**, y la ficha solo enseña un
formato con precio (`purchase_formats`). 293 se descartaban en `select_offers` aunque el ASIN era el hermano verificado: Amazon escribe
el autor «González, Dra.Olga» y nosotros «Olga González Domínguez». Regla nueva (`loose_author_match`) solo para ASIN ya verificados:
**74 de 309 pasan a tener precio** (antes 16). Los 218 restantes son otra edición (la regla de 08/11 de «edición especial» no toma el precio del Kindle
de la normal; se respeta) o un título distinto (alias de serie). 13 sin oferta y 1 ASIN que Amazon ya no devuelve.

## 3. Informe/contrato

`scripts/formatos_perdidos.py [--json] [--estricto]` (sin red): cobertura de Kindle/audio por año y libros pendientes por motivo
(`nuevo`, `hito`, `espera`, `metodo`); `--estricto` sale 1 si pasados 45 días del cambio de método aún quedan libros esperándolo (relleno atascado).
Contrato `tests/test_formatos_perdidos.py`. Hoy: 23 137 publicados, Kindle 5 035, audiolibro 423, 895 sin buscar (los de hoy).
Medida real de pérdidas: `scripts/muestra_formatos_amazon.py` (Amazon) y la muestra de fichas descrita arriba.

## 4. Enlaces (tarea 3): comprobado, sin cambios necesarios salvo un caso

- Datos: 27 573 enlaces de formatos y `amazon_busqueda_isbn`/`url_amazon_afiliada`: todos `amazon.es`, todos con `tag=davidporto-21`.
- Web renderizada (27 413 html): 367 482 enlaces de compra; todos con `tag=davidporto-21` y `rel="sponsored"`, salvo los `amzn.to` (2 distintos:
  `/4zW6Yeu` en el pie → Las Manecillas del Recuerdo tapa blanda B0HHY9MYLM, `/3SM4Oxu` en /ai/ → Kindle B0HHM71F46; los dos redirigen a amazon.es con `tag=davidporto-21`)
  y `amazon.com/sendtokindle` (utilidad de Kindle, no es compra).
- Edición correcta: 61 formatos de papel de la propia edición con ASIN distinto del ISBN-10; 60 confirmados por Amazon con el mismo EAN. Uno
  (`isbn-9788409920020`, «¡Abre tus alas!») apunta a B0HNTN9Y9C, un listado «PRUEBA: ¡Abre tus alas!» sin EAN ni precio que entró por la auditoría de fichas
  de noviembre; **no corregido** (un caso; la clase «ASIN de la propia edición sin EAN ni precio» es de 1 libro).
- Rotos: no hay forma de probar 27 000 URL sin rastrear Amazon; el barrido nocturno pide cada ASIN con precio por la API cada día (si no existe, no hay precio y la
  ficha enseña la búsqueda etiquetada). 461 entradas sin precio (217 Kindle, 92 audio, 152 papel) quedan ocultas salvo la edición propia (54).
- No se ha corregido nada de enlaces: no había una clase rota. `scripts/audit-amazon-links.py` queda sin ejecutar entera (materializa 23 000 fichas, >30 min).

## 5. Ingresos (tarea 4)

Propuesta con capturas antes/después en `.ci/ia-formatos-propuesta-ingresos.md` (imágenes en `.ci/ia-formatos-2026-12-11/`). **Sin publicar.**
Ya puesto: prueba de Audible en la ficha (#2081, solo con audiolibro con precio, 423 libros hoy). Falta: Kindle Unlimited (nada puesto).

## 6. Pendiente (en este orden)

- [x] #2112 fusionada. Revisión de código hecha (`/code-review high` + Codex): hallazgos aplicados. CI roja una vez por `test_check_reading_data_cobertura` (un test que leía el catálogo real) — arreglado; comprobar siempre ese contrato en local antes de subir.
- [x] Carga lanzada: run 48804986973.
- [ ] Cuando acabe el run: revisar su PR de datos (identidad bot, no tocar a mano), esperar `python scripts/esperar_requeridos.py <PR>`; medir Kindle/audio nuevos con `python scripts/formatos_perdidos.py` (hoy: Kindle 5 035, audiolibro 423, de 23 137) — el relleno son ≤1 200 libros/día, tardará semanas en pasar por todos.
- [ ] Comprobar en producción: «Sigue adelante» (isbn-9788409905829, Kindle B0HTK9PJ4X a 7,99 €), «El infinito en un junco» (isbn-9788417860790).
- [ ] David: aprobar o no la propuesta de ingresos.
- [ ] Opcional: `isbn-9788409920020` (ASIN de prueba); audio de libros sin Kindle (hoy solo se busca si hay Kindle).

## Herramientas

- `scripts/sondeo_amazon_formatos.py <isbn> [titulo autor]`: respuesta cruda de Creators para un libro.
- `scripts/muestra_formatos_amazon.py <n> [semilla] > salida.json`: muestra de libros sin Kindle y por qué se descartan sus resultados.
- Credenciales: `AMAZON_CREATORS_CLIENT_ID/SECRET` del entorno o de `.env.local` (no se imprimen).
