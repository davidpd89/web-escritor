# Posicionamiento D4: tres rondas de GPT y decisión (23/12/2026)

Encargo de David (D4, 23/12): tres rondas de GPT sobre posicionamiento cuyas conclusiones entren en la automatización, y
respuesta a «¿conviene escribir reseñas propias por libro?». Rama `docs/posicionamiento-rondas-gpt`. Sin código: solo
este informe con la decisión y la cola de tareas.

## Estado real comprobado (repo, 23/12)

| Dato | Cifra | Fuente |
|---|---|---|
| Fichas de libro | 28.274 (28.156 publicadas, 118 borrador) | `data/reading-catalogue/libros/*.json` |
| Con sinopsis editorial (`extracto_editorial`) | 5.581 (20 %) | ídem |
| Solo descripción de plantilla («Título, de X. Edición de… Consta de N páginas…») | 22.693 (80 %) | ídem |
| `resumen_propio` publicados | 0 (`scripts/resumenes_propios.py` listo, sin publicar en masa) | ídem |
| «Reseñas» | solo un enlace a la búsqueda de Goodreads por ISBN en las 28.274 | campo `resenas` |
| Edad recomendada | 293 | ídem |
| **Módulos IA «Antes de elegir este libro»** | **28.256 fichas**: `para_quien` 28.255, `lecturas_afines` 28.233, `que_formato_elegir` 28.045, `temas_y_enfoque` 2.993, `encaje_documentado` 2.337, `esta_edicion` 1.076 | `data/reading-texts/*.json`, `scripts/reading-texts.py`, `own_text_section` en `scripts/build-reading-catalogue.py:1198` |
| Autores | 4.223 (1.740 con texto propio) | `data/reading-authors.json`, `data/reading-author-texts/` |
| Sitemap vivo (15/12) | 40 sitemaps, 30.913 URL (26.125 libros) | `.ci/samuel54-seo-vivo-2026-12-15.md` |
| JSON-LD de la ficha | Book (isbn, author @id, publisher, bookFormat, genre, audience, isPartOf BookSeries, exampleOfWork, datePublished, Offer) + WebPage + BreadcrumbList + ItemList de saga; Review/AggregateRating solo con opiniones enviadas a la web | `build-reading-catalogue.py:3424-3427` |
| SEO técnico | 0 fallos de canonical, noindex, duplicados ni JSON-LD en muestras de 200-1.500 URL | `.ci/jefe06-lcp-seo-2026-12-16.md`, `.ci/samuel77-*` |
| GSC (05/12, 28 días) | 7.149 clics, CTR 2 %, posición 8,5 | `.ci/seo-descubrimiento-2026-12-12.md` |
| CrUX | sin medir (no hay `CRUX_API_KEY`) | `.ci/samuel56-rendimiento-vivo-2026-12-15.md` |
| Tarjeta del listado | portada y título enlazan a Amazon; «Ver ficha» a la ficha (decisión de diseño) | `build-reading-catalogue.py:3109` |

Muestra real de los módulos para libros sin sinopsis (aleatoria, semilla 7):
- «El título identifica Harry Potter y el cáliz de fuego como el n.º 4 de Harry Potter…»
- «La tapa dura protege el lomo para subrayado y consulta repetida como volumen de referencia.»
- «Óscar López Aguilera presenta en el subtítulo una guía sin filtros…»

Es decir: **ya publicamos a escala texto IA escrito con título y metadatos**. Es el patrón que Google describe como
«scaled content abuse» y el riesgo principal del sitio. Pesa más que la pregunta de las reseñas.

## Ronda 1 (GPT High con búsqueda; chat `https://chatgpt.com/c/6b2b2c24-f354-83eb-886c-ee6acd03dd4d`)

Diez cambios por impacto/esfuerzo: 1) fichas con información diferencial y módulos que solo salen con evidencia;
2) enlazado interno (título de la tarjeta a la ficha); 3) páginas de saga; 4) títulos y snippets guiados por GSC;
5) comparador de ediciones por obra; 6) autores orientados a «por dónde empezar»; 7) indexación por calidad e intención
(no un noindex en bloque); 8) estudios y estadísticas propias con datos del catálogo; 9) LCP móvil; 10) rastreadores de
IA y medición.
Reseñas: **no** a 28.274 reseñas IA hechas con opiniones ajenas. Riesgo muy alto de contenido escalado y del sistema de
reseñas; no marcar como `Review` una síntesis automática, y nunca sumar medias de Amazon o Goodreads al
`AggregateRating` propio.

## Ronda 2 (autocrítica)

- Comprobó sus fuentes: la guía de Google sobre optimización para IA existe (lanzada el 15/05/2026, actualizada el 02/12/2026),
  dice que Search ignora `llms.txt`, y el informe de IA generativa de Search Console está en todas las propiedades
  desde el 31/08/2026. Pew (22/07/2025): 8 % de clics con resumen de IA frente a 15 % sin él. En Ahrefs (02/03/2026)
  corrigió la cifra: el 37,1 % orgánico, no el 38 %. Retiró sus notas de impacto en /10, los repartos de presupuesto
  y los tamaños de muestra (inventados).
- Lo principal: los módulos «Para quién es», «Lecturas afines», «Qué formato elegir» o «Recepción crítica» escritos
  desde metadatos **tienen el mismo riesgo que las reseñas con otro nombre**. La documentación del sistema de reseñas
  dice que, si un sitio publica muchas reseñas, la evaluación puede extenderse al dominio.
- Competencia (fichas de *Alas de sangre*): Goodreads (volumen de usuarios), Casa del Libro (diferencias de edición:
  capítulo extra, cantos, 35 reseñas), Lecturalia (3 opiniones con fecha y desacuerdo visible), Todostuslibros
  (traductora como entidad, 0 opiniones), Fnac (opinión firmada de librera aparte de las de clientes), blogs firmados
  (observaciones de lectura real). Ninguno escribe reseñas sintéticas. Lo replicable: traductor, premios, diferencias
  de edición, orden de saga, fragmento oficial de la editorial y opiniones reales.
- Nuevo top: 1) fuentes editoriales y fragmento oficial por ISBN; 2) quitar el relleno y controlar la utilidad;
  3) agrupar obras y comparar ediciones; 4) sagas; 5) enlazado interno; 6) GSC clásico y de IA; 7) indexación por
  intención; 8) opiniones auténticas y reseñas firmadas; 9) autores, traductores y premios; 10) LCP con datos de campo.
  Fuera: observatorio (P2), más `llms.txt`, biografías por volumen y resúmenes en masa como palanca SEO.

## Ronda 3 (plan con los datos del repo)

(La respuesta se recogió del chat con `C:/Users/pblac/ia/gpt-recoger.cjs` porque la llamada pasó de los 20 min de la
herramienta.)
- Módulos publicados: retirarlos al generar el HTML, **sin borrar los datos**, para poder volver atrás.
  `para_quien` y `lecturas_afines` solo con evidencia propia (sinopsis, fragmento, dos obras con un parecido y una
  diferencia documentados). `que_formato_elegir` se sustituye casi siempre, porque el selector de formatos ya lo dice.
  `esta_edicion`, `temas_y_enfoque` y `encaje_documentado` se quedan, con auditoría. El orden de saga y la edad pasan a
  plantilla determinista con su dato verificado.
- Antes de tocar el HTML, un clasificador compartido (`reading_evidence.py`, nuevo) en modo auditoría: cuenta cada
  módulo como keep, deterministic, regenerate, suppress o manual_review, con los clics y las impresiones de cada
  grupo. Después, despliegue por fases (10, 25, 50 y 100 % de obras), con todas las ediciones de una obra en el mismo
  grupo, un control estable y alertas: más de un 10 % de clics orgánicos o de clics a Amazon perdidos frente al control.
  El mismo filtro debe valer para tarjetas, metadescripciones, JSON-LD y Pagefind.
- Diez cambios: 1) publicar módulos según evidencias; 2) enriquecedor de fuentes editoriales por ISBN (sinopsis
  oficial, fragmento, traductor, título original, extras, premios); 3) `resumenes_propios` con requisitos más duros y
  grupo de control; 4) comparador de ediciones visible con `exampleOfWork`; 5) páginas de saga con `saga_amazon`;
  6) enlace «Leer fragmento oficial»; 7) enlazado interno sin tocar la tarjeta aprobada; 8) lecturas afines con
  relaciones elegidas por código y explicadas por la IA; 9) medición por grupos y web-vitals de campo; 10) LCP móvil.
- Reseñas: no a las masivas. Piloto de recepción crítica en 30 obras con revisión humana y sin `Review`; reseña
  firmada de David con `Review` cuando haya lectura real. Dio la configuración del validador (en las normas de abajo).
- Qué no: retirar los módulos de golpe, poner noindex por falta de sinopsis, borrar textos, regenerar todo con otro
  prompt, poner las estrellas de Amazon en `AggregateRating`, cambiar la tarjeta, abrir páginas indexables por cada
  filtro, ampliar `llms.txt`.
- Errores de la R3 que corrijo: (1) dice que no hay API para el informe de IA. Sí la hay (`scope: generativeAi`) y
  `gsc_rendimiento.py` ya la usa, así que sobra su `import_gsc_generative.py`. (2) Confunde a quién va
  `resumenes_propios`: va a las fichas **sin** sinopsis publicada (lee la fuente y no la guarda), no a las 5.581 que ya
  tienen extracto. (3) Para el enriquecedor editorial, `resumenes_propios.py` recuerda que los avisos legales de
  librerías y editoriales piden consentimiento para copiar: del sitio de la editorial se toman datos (traductor,
  título original, premios) y el **enlace** al fragmento, nunca su texto.

## Lo que he comprobado de GPT

- Cifras del catálogo: las he contado yo (tabla de arriba). La diferencia de 2.149 entre fichas y URL de libro del
  sitemap cuadra (28.274 − 26.125), pero su causa no la he auditado.
- Tarjeta con título hacia Amazon: cierto (`build-reading-catalogue.py:3109`). Es diseño aprobado, así que cambiarlo
  es una decisión de David y no una tarea automática.
- Módulos inferidos del título: cierto, y a escala (28.256 fichas), no un caso aislado.
- El informe de IA generativa de Search Console es real (ayuda de Google, despliegue completo el 31/08/2026), y la
  API admite `scope: generativeAi`. `scripts/gsc_rendimiento.py` ya lo pide.
- No he comprobado: las fichas de la competencia una a una ni las fechas exactas de las páginas de Google que cita
  (las doy como «según GPT»). Las políticas en que se apoya la decisión (contenido escalado desde 03/2024, sistema de
  reseñas con efecto en el sitio, prohibición de sumar valoraciones de terceros en `review snippet`) son conocidas y
  estables.

## Decisión sobre reseñas por libro

**No.** No se escriben reseñas propias por libro con IA, ni en las 28.274 fichas ni en un subconjunto, a partir de
«reseñas <título> <autor>» de Google más las valoraciones de Amazon. Motivos:
1. Nadie de la web ha leído el libro. Sería parafrasear opiniones ajenas: contenido escalado («combinar
   contenido de otras páginas sin añadir valor») y una reseña sin experiencia (sistema de reseñas), con riesgo para
   todo el dominio.
2. Las normas antiescritura IA arreglan el estilo, no la información. Un texto sin calcos ni muletillas sigue siendo
   intercambiable entre libros.
3. Google no permite sumar valoraciones de otras webs al marcado propio: las estrellas de Amazon no pueden ir a
   `AggregateRating`.
4. Ya tenemos el problema en los módulos actuales. Antes de añadir texto hay que quitar el que no aporta.

Lo que sí se hace (versión acotada y honesta):
- **Datos de Amazon visibles, sin prosa ni marcado**: «4,6 de 5 en Amazon (1.234 valoraciones), 23/12/2026», con
  enlace. No va al JSON-LD (lo vigila un contrato).
- **Opiniones reales** (ya existe `render_approved_reviews`): pedirlas con preguntas concretas (qué edición leíste,
  a quién se lo darías, qué te convenció menos). Solo estas van a `Review` y `AggregateRating`.
- **Reseña firmada por David** (lectura real con notas suyas; la IA solo ordena): `Review` con autor y fecha. Sin
  cupo: las que él lea.
- **Recepción crítica documentada**: solo un piloto manual de 30 obras con 3 o más críticas firmadas e independientes,
  atribuidas con enlace. Sin `Review`. No se automatiza hasta ver el piloto en GSC.

Normas antiescritura IA para cualquier texto atribuido a fuentes (piloto de recepción y textos de ficha), comprobables
por código. Se suman a las de `reading-texts.py` (n-gramas, `AI_TELLS`, `META`, `TAXONOMY`):
1. Cada afirmación valorativa lleva su fuente (nombre y URL) en la misma frase. Si no la lleva, se rechaza.
2. Prohibido el consenso sin cifra ni fuente: «los lectores destacan», «muchos opinan», «la crítica coincide».
3. Prohibida la primera persona de experiencia sin lectura real registrada: «tras leerlo», «nos ha parecido».
4. Sin inferencias desde el título o el formato: «el título identifica/sugiere», «la tapa dura protege», «el formato
   Kindle permite».
5. Calco: como mucho el 30 % de trigramas en común con cualquier fuente (método de `resumenes_propios.errores`) y
   nunca cinco palabras seguidas de una fuente.
6. Intercambiabilidad: con título, autor y nombres propios quitados, ningún texto puede ser casi igual a otro del
   catálogo (ampliar `scripts/textos_casi_duplicados.py`).
7. Módulo vacío permitido: sin evidencia nueva frente a la ficha de Amazon, no se publica.
8. Mínimo de fuentes: tres críticas independientes para una síntesis, o dos para explicar un desacuerdo explícito.
   Varias que repiten la misma nota de prensa cuentan como una.
9. Forma (de la configuración de la R3): de 2 a 4 frases y 850 caracteres como máximo; ni preguntas ni exclamaciones;
   como mucho un adverbio en «-mente» y un «como si»; dos frases no pueden empezar igual; ninguna cifra ni nombre
   propio que no esté en las fuentes. En el piloto: revisión humana antes de publicar, fuentes visibles, y nada de
   `Review`, `AggregateRating` ni puntuación generada.

## Tareas para encolar (tarea → fichero/script → contrato que la vigila)

Orden de ejecución: primero medir y auditar, y después retirar, de impacto mayor a menor. Cada tarea es una sesión.
Las tareas 0 a 2 van en serie. Las demás no dependen entre sí, pero no se aplican dos tratamientos a las mismas obras
del experimento a la vez.

0. **Grupos de medición**: asignar cada obra (todas sus ediciones juntas) a tratamiento o control con un hash estable
   del `work_id`, y sacar un informe semanal de GSC clásico y `generativeAi` (clics, impresiones, CTR) por grupo y tarea,
   guardado en `.ci/`. → `scripts/gsc_rendimiento.py` (ya pide `generativeAi`) y nuevo `scripts/seo_grupos.py` →
   nuevo `tests/test_seo_grupos.py`: el grupo de una obra no cambia entre ejecuciones y todas las ediciones de una
   obra caen en el mismo grupo.
1. **Auditoría de evidencia de los módulos publicados**, sin tocar el HTML: clasificar cada bloque de
   `data/reading-texts` como keep, deterministic, suppress o regenerate según la evidencia que cita (los que solo
   citan título, formato o páginas son suppress) y cruzarlo con los clics de GSC. → nuevo
   `scripts/reading_evidence.py`, que usarán `reading-texts.py` y el builder → nuevo `tests/test_reading_evidence.py`
   con los tres ejemplos reales de este informe (suppress) y uno de `esta_edicion` con extra verificado (keep).
   Entrega: recuento por módulo y estado en `.ci/`.
2. **Retirar de la página los módulos suppress** por fases (10, 25, 50 y 100 % de las obras), sin borrar datos y con
   control. Después, dejar de generarlos. Mismo filtro en la metadescripción, la tarjeta, el JSON-LD y Pagefind. →
   `scripts/build-reading-catalogue.py` (`own_text_section` y descripciones) y `scripts/reading-texts.py` (módulos
   admitidos por evidencia) → nuevo `tests/test_modulos_con_evidencia.py`: ninguna ficha del grupo tratado pinta un
   bloque suppress, y el control no cambia. Medida: clics de GSC y clics a Amazon a 28 y 56 días frente al control;
   alerta si caen más de un 10 %.
3. **Validador de frases inferidas y genéricas** en los textos que se queden: rechazar «el título
   identifica/sugiere», «el subtítulo», «la tapa dura protege», «el formato Kindle permite», consensos sin fuente y
   primera persona de experiencia. → `scripts/reading-texts.py` (`AI_TELLS`/`META`, `validate_block`) →
   `tests/test_reading_texts.py` (casos con los ejemplos reales de este informe) y una auditoría del corpus publicado
   (cuántos textos actuales caen).
4. **Intercambiabilidad entre fichas**: anonimizar título, autor y nombres, y medir la similitud entre módulos del
   mismo tipo. → `scripts/textos_casi_duplicados.py` → `tests/test_textos_casi_duplicados.py` y una puerta en la
   publicación de textos. Antes de bloquear, calibrar el umbral con 200 pares clasificados a mano.
5. **Publicar resúmenes propios** en las fichas sin sinopsis que tengan fuente, empezando por las de más impresiones,
   con grupo de control. Ocupan el sitio de los módulos retirados en la tarea 2. Requisitos añadidos: dos hechos
   argumentales, el resumen puede quedar vacío y nada inferido del título. → `scripts/resumenes_propios.py bucle` (ya
   existe) → `tests/test_resumenes_propios.py` (ya existe, se amplía) y el contrato de procedencia de `sinopsis_tipo`
   (`build-reading-catalogue.py:488`). Medida: GSC a 28 días, con y sin resumen.
6. **Página de saga** con el orden de lectura, desde `saga_amazon` (serie y número que ya lee la carga) y la página de
   autor de Amazon (ADR 0011, fases 2 y 4): una URL por saga con 3 o más entregas en castellano, enlazada desde cada
   ficha. → carga nocturna (`campos_ficha_amazon.py`, `amazon_autores.py`) y builder (nuevo `render_saga`) → nuevo
   `tests/test_paginas_saga.py`: posiciones sin huecos ni duplicados; ItemList igual al HTML; fuera del sitemap si
   tiene menos de 3 entregas; no se dice «saga completa» por el número de entregas que muestre Amazon. Medida:
   impresiones de consultas con «orden», «saga» o «libro N».
7. **Comparador de ediciones por obra** (las ediciones con el mismo `exampleOfWork`): tabla de páginas, formato,
   precio, PVP, traductor y extras verificados («Qué distingue esta edición» solo con un dato distinto comprobado).
   → builder (`render_book`, bloque nuevo) y carga (formatos con ASIN) → nuevo `tests/test_comparador_ediciones.py`:
   cada fila sale de un campo con fuente; no hay tabla si las ediciones no difieren en nada; un extra desconocido se
   omite y nunca se pinta como «No».
8. **Datos de editorial por ISBN y enlace al fragmento oficial**: traductor, ilustrador, título original, premios y la
   URL del fragmento o «primeras páginas» de la editorial (solo el enlace, nunca su texto). Se toman de la ficha de la
   editorial y de los listados de Amazon, que ya traen «(Traductor)». Van a la ficha y al JSON-LD (`translator`,
   `illustrator`, `award`) solo con la fuente guardada. → carga (`amazon_listados_extraer.js` y un lector nuevo de
   editoriales, empezando por los grupos grandes) y builder → contrato en `test-published-jsonld-integrity.py`:
   `translator` y `award` solo con fuente; el enlace al fragmento se comprueba de noche, no en la CI.
9. **Valoración de Amazon visible y fuera del JSON-LD**: «4,6/5 en Amazon (N valoraciones), fecha», con enlace, solo
   si la carga la trae fresca (≤ 30 días). → carga (listados y autores, ADR 0011) y builder → nuevo
   `tests/test_valoracion_externa_fuera_jsonld.py`: `aggregateRating` y `review` solo existen si hay opiniones propias
   aprobadas; ninguna cifra de Amazon en el JSON-LD.
10. **Lecturas afines elegidas por código**: Python elige los candidatos (misma saga, temática con evidencia, autor) y
    la IA solo explica un parecido y una diferencia documentados. Si solo coincide el autor o el género, se pone un
    enlace («Más de este autor» o el género) y no hay prosa. Además, pedir opiniones reales con preguntas concretas
    (edición leída, para quién, lo que menos convenció). → `scripts/reading-texts.py`, nuevo
    `scripts/related_reading.py` y el formulario de opiniones → nuevo `tests/test_related_reading.py` y
    `tests/test-reader-review-outbound.mjs` (existe) ampliado.

Para David (diseño o decisión, no se encolan solas):
- Que el título de la tarjeta lleve a la ficha y no a Amazon. R1 y R2 lo proponían; R3 lo retira por respeto al
  diseño aprobado. Se queda como está salvo que David quiera probarlo en una sección con control.
- El LCP móvil (R3, n.º 10) ya tiene su línea en `.ci/jefe06-lcp-seo-2026-12-16.md` y no se duplica aquí.
- Leer y firmar reseñas propias. Es la única reseña que suma; requiere su tiempo, no automatización.
- Piloto de recepción crítica de 30 obras: se hace a mano y se decide escalar según GSC.

## Qué no se hace

- Reseñas IA por libro, en masa o en un subconjunto.
- Noindex en bloque de las fichas de plantilla (se pierde la cola larga por ISBN; primero retirar el relleno y medir).
- Más trabajo en `llms.txt` y `llms-full.txt` para Google (Search los ignora). Se mantienen porque no cuestan.
- Biografías por volumen; títulos SEO con «reseña» u «opiniones» si la página no tiene ese contenido.
- Observatorio de datos del catálogo: queda para P2, cuando haya histórico.

## Verificaciones y pendientes

- Comprobado: las cifras del catálogo y de los módulos (scripts propios sobre `data/`), el código de la tarjeta y de
  `own_text_section`, y el informe `generativeAi` de GSC (ayuda de Google y `gsc_rendimiento.py`).
- No comprobado: los datos de GSC de la propiedad (el último del repo es del 05/12), la causa de las 2.149 fichas fuera
  del sitemap, las fichas de la competencia (son de GPT) y CrUX.
- Sin código en esta PR. Las tareas 0 a 10 están listas para encolar. Las cinco de más impacto: 1+2 (auditar y retirar
  los módulos sin evidencia), 3+4 (validador de inferencias e intercambiabilidad), 6 (sagas), 7 (comparador de
  ediciones) y 8 (datos de editorial y fragmento oficial). La 0 (grupos de medición) va antes que todas.
- Fallo de proceso: la R3 superó los 20 min de la herramienta y se recogió del chat con `gpt-recoger.cjs`. El Edge
  9263 estaba cerrado y lo abrí con su perfil (`C:\Users\pblac\edge-cloudflare-9263`). Lo cierro al terminar.

Fuentes verificadas por mí:
[Generative AI performance report (Search Console Help)](https://support.google.com/webmasters/answer/16984139?hl=en),
[Search Console API: generativeAi (blog, 12/2026)](https://developers.google.com/search/blog/2026/12/search-console-api-ai-platforms).
