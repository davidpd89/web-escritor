# Textos de lectores para posicionamiento: método (23/12/2026)

Decisión de David (23/12): las reseñas **no van firmadas** (nada de «reseña de David Porto, leído mes/año»). Son
contenido propio para posicionamiento: textos de calidad que ayuden a que la gente (y las IA) encuentren los libros
en la web. Se escriben a partir de lo que dicen los lectores en Amazon y en otros sitios, siempre en positivo. Lo que
importa es **cómo** se escriben, no la maqueta.

## 0. Proceso vigente: escaneo, transformación y subida (decisión de David, 23/12/2026)

Las reseñas **no las escribe Claude**. `scripts/resenas_lectores.py` (prompt y umbrales en
`config/resenas-lectores.json`, tests en `tests/test_resenas_lectores.py`):

1. **Escaneo** (`escanear`): Edge propio por CDP (puerto 9295, perfil `%USERPROFILE%\.edge-resenas-9295`, sin
   extensiones, una pestaña, ritmo humano). **No se inicia sesión en ningún sitio** (decisión de David, 24/12: que no
   se asocie actividad a su cuenta). Las fuentes se **suman**, en este orden, hasta `max_opiniones` (30):
   1. Amazon.es, ficha `/dp/` del ASIN: las destacadas (6-14). `/product-reviews/` (todas, `filterByStar` o
      `sortBy=recent`) redirige a `/ap/signin` sin sesión (comprobado el 24/12 en 4 libros), así que no se visita.
   2. Goodreads por ISBN (`/book/isbn/<isbn>`): unas 25-30 reseñas en la ficha.
   3. Lecturalia: comentarios de lectores en la ficha `/libro/<n>/`, localizada con DuckDuckGo
      (`site:lecturalia.com "título" autor`).
   4. Si aún faltan, blogs: DuckDuckGo HTML con `"título" autor reseña`, una entrada por dominio (máx. `max_blogs`),
      solo el cuerpo de la entrada (sin comentarios, barras ni autoría). Tiendas, redes y portales quedan fuera
      (`NO_BLOGS`).

   Buscador: DuckDuckGo HTML, porque el `robots.txt` de Google y de Bing prohíbe `/search`. Cada página se comprueba
   antes de leerla: ISBN en el texto, o título en la cabecera (pestaña o `h1`) y apellido del autor en la página. Se
   respeta `robots.txt` de cada sitio, `429`/`Retry-After` (una espera; si vuelve, se deja) y el ritmo humano. Un
   portal que bloquea al navegador automatizado (verificación anti-robots, 401/403) se descarta y se apunta en
   `estado.json` (`_avisos.portales_bloqueados`); no se intenta saltar ni la sesión ni un captcha. Descartado el 24/12:
   **Babelio** (`es.babelio.com` responde 403 «Vérification de sécurité»). Un captcha de Amazon para la pasada.

   El texto se guarda en `%LOCALAPPDATA%\web-escritor\resenas\opiniones` (fuera de git): por opinión, texto,
   estrellas, país, `fuente` (`amazon.es`, `goodreads`, `lecturalia`, `blog`) y `url` de la página; sin nombres ni
   perfiles de lectores. Prioridad: más valoraciones en `data/reading-amazon-audit.json`, una edición por obra.
   `escanear --ids <id...> --rehacer` vuelve a escanear libros ya hechos.
2. **Transformación** (`transformar`): un chat de ChatGPT por libro (`scripts/gpt-consulta.mjs`, Edge 9263 por
   defecto; nunca 9240 ni 9261) con las opiniones de 4-5 estrellas (y las sin estrellas: Lecturalia y blogs) y la
   ficha; el prompt no lleva fuentes ni URL. Salida: 400-650 palabras en 4-6 párrafos, positiva, sin firma ni
   atribución, sin plataformas ni cifras. Puerta (`contrato`): sin tramos de 6 palabras iguales a **cualquiera** de
   las opiniones guardadas (todas las fuentes, blogs incluidos, y de cualquier puntuación) o a la sinopsis,
   solapamiento de shingles de 4 palabras ≤ 0,12 (sobre texto anonimizado), listas del piloto (negativos, firma,
   comodín, edición) más plataformas (`PLATAFORMAS`: Amazon, Goodreads, Lecturalia, Babelio, blogs, booktubers, webs
   de reseñas…) y polémica. Si falla, se
   repregunta en el mismo chat (2 veces por pasada); el estado por libro y fase está en `estado.json`.
3. **Subida** (`publicar`): las que pasan la puerta y la similitud anonimizada (< 0,8 frente a las demás) van a
   `data/reading-resenas/<id>.json` en un árbol limpio de origin/main, commit con identidad bot, PR
   `automation/reading-catalogue-resenas-*`, regeneración en Actions y auto-merge. La ficha pinta «Qué destacan los
   lectores» tras la sinopsis con la nota «Síntesis editorial de opiniones públicas de lectores, redactada con ayuda
   de IA», sin `Review` ni `AggregateRating`.

Tarea de Windows `web-escritor-resenas` (`scripts/install-resenas-lectores-task.ps1`): registrada **desactivada**;
la activa el jefe tras leer los textos de la prueba.

Esta decisión sustituye, para las reseñas, la regla de §1 «no raspar Amazon»: el escaneo es libro a libro, a ritmo
de persona y sin publicar el texto ajeno.

Este documento fija el método. El piloto de 10 libros está en `data/resenas-seo-piloto.json` (`"publicar": false`;
ningún generador lo lee) y lo produce `scripts/resenas_piloto.py`.

## 1. Fuentes de muestras

### Lo que ya tenemos

| Fuente | Qué da | Cobertura (23/12) | Uso |
|---|---|---|---|
| `data/reading-amazon-audit.json` (lo escribe `scripts/reading-amazon-audit.py`) | Por libro: ASIN, formatos y `valoracion` = puntuación media + número de valoraciones, con fecha | 4945 libros auditados, 1056 con valoración | Elegir qué libros van primero (el número de valoraciones es la mejor señal de ventas que hay en el repo). **No** trae el texto de las reseñas. |
| Catálogo (`data/reading-catalogue/libros/*.json`) | Sinopsis de la editorial (`sinopsis_completa`, 5581 con `extracto_editorial`), páginas, editorial, edición | 28 274 fichas | Hechos de la ficha y control de literales: el texto nunca copia la sinopsis. |
| Campo `resenas` del catálogo | Solo un enlace de búsqueda a Goodreads por ISBN | 28 274 | Punto de partida para consultar; no hay texto guardado. |
| todostuslibros (CEGAL) | Altas por categoría (`scripts/catalogo_amazon.py`) | Fuente de semillas, sin reseñas | No aporta opiniones. |
| `data/reading-reviews-approved.json` | Reseñas propias aprobadas (alimentan `aggregateRating` en `build-reading-catalogue.py`) | 0 | Sigue vacío; no se mezcla con esto. |
| Search Console (`scripts/gsc_rendimiento.py`) | Clics e impresiones por página | Solo en Actions (token); no deja datos locales por libro | Para el criterio de prioridad cuando se guarde una instantánea por libro. |

### Lo que falta

1. **El texto de las opiniones.** No guardamos ni una reseña. En el piloto, ChatGPT Instant con búsqueda web lee
   las fichas públicas (Amazon.es, Goodreads, Casa del Libro, Fnac, blogs) y devuelve los **temas** que repiten los
   lectores, ya parafraseados, con las URL consultadas (`fuentes_consultadas`, `temas_lectores`).
2. **Una instantánea de tráfico por libro** (clics de Search Console por URL de ficha) para priorizar por tráfico y no
   solo por ventas en Amazon.
3. **Comprobar las fuentes declaradas**: hoy son lo que dice GPT. Antes de publicar, una muestra se revisa a mano
   (¿la URL existe y habla de ese libro?).

### Qué se puede leer y usar legalmente

- Leer reseñas públicas y **resumir las ideas** que se repiten es legítimo: las ideas no tienen derechos de autor;
  la expresión concreta de cada reseña sí.
- **Nunca** copiar frases de reseñas (ni de la sinopsis), ni citar a reseñadores, ni atribuir opiniones a personas
  («un lector dice…», nombres o alias). El texto habla de «los lectores» en general.
- **No** raspar Amazon de forma masiva: sus condiciones de uso lo prohíben y la API de afiliados (PA-API) no da el
  texto de las reseñas. La lectura la hace una consulta puntual (GPT con búsqueda web), libro a libro, como haría una
  persona.
- **No** copiar la puntuación ni el número de valoraciones al texto ni al marcado `Review`/`AggregateRating` (ver
  §3): la cifra de Amazon caduca y Google no la admite como valoración propia.

Esto es criterio práctico del proyecto, no asesoría jurídica.

## 2. Estilo y calidad

### Estructura (campos del JSON)

| Campo | Qué es | Pauta |
|---|---|---|
| `de_que_va` | De qué va, **sin destripar** | Premisa de la sinopsis con palabras propias: lugar, época, personajes, tema. Nada del final, giros o culpables. |
| `para_quien` | Para quién es | Tipo de lector concreto (gustos, momento, edad si aplica). Nada de «para todos los públicos». |
| `que_destacan` | Qué destacan los lectores | Los 3-5 temas que repiten las opiniones, en positivo y en prosa propia. |
| `con_que_casa` | Con qué libros casa | 2-3 libros reales, con el porqué en una frase. |
| `preguntas` | Preguntas frecuentes | 2-4 preguntas que se buscan de verdad (¿es una saga?, ¿orden de lectura?, ¿edad?, ¿es duro?), respuesta < 60 palabras. |
| `palabras_clave` | Palabras clave | 3-8, naturales (título, autor, género, tema); solo para revisión, no se repiten en el texto. |

### Longitud y tono

- Cuerpo (`de_que_va` + `para_quien` + `que_destacan`): **140-230 palabras** (el contrato admite 120-260).
- Español de España, tercera persona, sin firma ni primera persona.
- **Siempre en positivo**: lo que valoran los lectores. Sin pegas, sin «pero», sin «divide opiniones».
- **Concreto y propio de ese libro**. Prohibidas las frases comodín que valdrían para cualquiera («imprescindible»,
  «obra maestra», «desde la primera página», «no te dejará indiferente», «te atrapará»…): son justo lo que hace
  intercambiables los textos.
- Palabras clave como saldrían al hablar del libro, sin repetirlas de más.

### Qué aporta a Google y a las respuestas de IA

- **Contenido único frente a texto intercambiable.** Google pregunta literalmente «Are you mainly summarizing what
  others have to say without adding much value?» (guía de contenido útil). El valor está en **ordenar** las
  opiniones dispersas (patrones, tipo de lector, libros afines, dudas frecuentes), no en parafrasear veinte reseñas.
  Se mide con la similitud anonimizada de #2738 (`scripts/textos_casi_duplicados.py`): se quitan título, autores,
  editorial, nombres propios, citas y cifras, y se comparan shingles de 4 palabras. Si dos textos de libros distintos
  se parecen al anonimizar, son plantilla. Umbral del contrato: **< 0,8** (el provisional de #2738); objetivo
  **≤ 0,3** (por encima ya no es azar: el azar da un p99 de 0,03 a 0,11).
- **E-E-A-T.** La experiencia es la de los lectores, y se dice así («los lectores destacan…»); la web aporta el
  criterio editorial (selección, contexto, afines). No se inventa autor ni experiencia de lectura. Lo que da
  confianza es una autoría editorial real (la web), una página de método enlazada, la fecha de revisión y decir que
  se redacta con ayuda de IA y se revisa.
- **Respuestas de IA (AI Overviews, AI Mode).** Las preguntas frecuentes y el «para quién» responden en texto claro lo
  que se pregunta («¿qué destacan los lectores de…?», «¿es para mí si me gustó…?»). No hace falta ni `llms.txt` ni un
  marcado especial: basta con que la página sea indexable y apta para fragmentos.

## 3. Buenas prácticas de Google (investigado con GPT Instant y comprobado)

Consulta: ChatGPT Instant con búsqueda web, 23/12/2026
(<https://chatgpt.com/c/6b2bb768-b820-83eb-bd8a-bc2e69ff8028>). Las citas de abajo se han **comprobado leyendo las
páginas oficiales** el mismo día.

| Punto | Qué dice Google (comprobado) | Consecuencia para nosotros |
|---|---|---|
| Contenido con IA | Usar IA no es spam en sí. *Scaled content abuse* es «when many pages are generated for the primary purpose of manipulating search rankings», típicamente «creating large amounts of unoriginal content that provides little to no value to users» ([spam policies](https://developers.google.com/search/docs/essentials/spam-policies)). | Nada de tandas masivas sin revisión. Se escala por tandas, midiendo similitud y revisando una muestra. |
| Resumir a otros | «Are you mainly summarizing what others have to say without adding much value?» ([contenido útil](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)). | El texto organiza (para quién, afines, dudas); no es una lista de paráfrasis. |
| Quién, cómo y por qué | Decir cómo se hizo el contenido es útil «for content where someone might think» cómo se ha producido; «Consider adding these when it would be reasonably expected» (misma guía). | Nota visible: «Síntesis editorial de opiniones públicas de lectores, redactada con ayuda de IA y revisada», con enlace al método. |
| Datos estructurados | Guía de fragmentos de reseña: «Don't aggregate reviews or ratings from other websites». `Book` es un tipo admitido ([review snippet](https://developers.google.com/search/docs/appearance/structured-data/review-snippet)). | Estos textos **no** llevan `Review` ni `AggregateRating`, y la valoración de Amazon tampoco. El marcado `Book` sigue como está. |
| Sistema de reseñas | Según GPT (página no comprobada aquí), premia el análisis y la investigación propios ([reviews system](https://developers.google.com/search/docs/appearance/reviews-system)). Interpretación de GPT: un resumen de opiniones con intención de recomendar puede caer en su ámbito, aunque no se titule «reseña». | No llamar «reseña» a lo que no lo es. No fingir experiencia propia. Aportar comparación (afines) y perfil de lector. |
| Funciones de IA | El 2/12/2026 Google retiró «AI features and your website» y la integró en su guía de optimización para IA ([novedades de Search Central](https://developers.google.com/search/updates)). | Lo de siempre: contenido original, indexable, con estructura clara; sin trucos específicos. |
| Duplicados | Algo de contenido duplicado es normal; Google elige una URL canónica (según GPT). | Un texto **por obra**, no por ISBN: las ediciones de la misma obra comparten texto y canónica. |

## 4. Contrato de calidad (lo comprueba `scripts/resenas_piloto.py::contrato`)

Bloquea (el texto vuelve a GPT con los fallos, hasta 2 veces):

1. Estructura completa: 2-3 libros afines, 2-4 preguntas, 3-8 palabras clave.
2. Cuerpo de 120-260 palabras; cada respuesta, ≤ 70.
3. **Sin literales**: ningún tramo de 6 palabras seguidas igual a la sinopsis o a la descripción del catálogo.
4. Sin citas entre comillas de más de 8 palabras (cabe un título, no una frase de reseña).
5. **Sin juicios negativos** (lista `NEGATIVOS`: aburrido, lento, predecible, decepción…).
6. **Sin firma ni atribución a personas** («reseña de», «he leído», «un lector», «según X», David Porto).
7. Sin cifras de valoración (estrellas, «4,5 de 5», «valoraciones»).
8. Sin frases comodín (lista `COMODIN`).
8 bis. Sin fechas ni datos de una edición concreta (lista `EDICION`): caducan y ya están en la ficha. En el piloto,
   GPT dio 2025 como año de una edición de «Maldita Roma» que el catálogo fecha el 28/01/2027.
9. **Similitud anonimizada < 0,8** frente a los otros textos del piloto y frente a los bloques ya publicados del
   mismo libro en `data/reading-texts`. Por encima de 0,3 da aviso.

Si el contrato cambia, al relanzar el script los textos de la caché que ya no lo cumplen se repreguntan en su mismo
chat con los fallos, sin empezar de cero.

Avisa para la revisión humana (no bloquea): posibles destripes («el final», «desenlace», «muere»…) y textos sin
fuentes declaradas.

## 5. Piloto y siguientes pasos

- Selección automática: los 10 libros publicados con más valoraciones en Amazon, con sinopsis y una edición por obra.
  Prompt (`prompt_plantilla`), contrato, chat de GPT y resultado de cada libro quedan en el JSON.
- Antes de publicar: (1) David lee los 10 textos (están pegados en `.ci/resenas-seo-plan-2026-12-23.md`);
  (2) se revisan las fuentes declaradas de una muestra; (3) se decide dónde va el módulo en la ficha, con la nota de
  método visible y sin `Review`/`AggregateRating`; (4) se escala por tandas de 50-100 obras con el contrato como
  puerta y la similitud medida sobre todo el conjunto.
