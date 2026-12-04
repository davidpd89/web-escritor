ChatGPT dijo:
Auditoría SEO y rendimiento: catálogo de libros y autores

Fecha de revisión: 2 de diciembre de 2026.

1. Diagnóstico y prioridades

Con las cifras actuales, no invertiría el mismo esfuerzo en todas las mejoras. El principal problema parece estar en el valor diferencial de las fichas, su descubrimiento y el enlazado interno. La velocidad merece atención, pero no asumiría que es la causa principal de la falta de indexación sin medirla.

Fichas de libro publicadas
17.291
Páginas de autor
808
URLs del sitemap
18.656
URLs indexadas
7.785

Estado de indexación comunicado por Search Console

70,5 %
de las URLs con estado comunicado

Indexadas: 7.785

Sin indexar: 3.255

Hay 7.616 URLs de diferencia entre el sitemap y la suma de los dos estados comunicados. No deben considerarse automáticamente desindexadas: primero hay que comprobar que ambos informes corresponden al mismo conjunto de URLs y periodo.

Orden de ejecución recomendado

Prioridad

	

Actuación

	

Impacto potencial

	

Trabajo estimado




P0

	

Eliminar páginas huérfanas

	

Muy alto

	

3–5 h




P0

	

Completar fichas de autor con contenido útil

	

Muy alto

	

4–8 h para automatizar




P0

	

Orden de lectura y bibliografías verificadas

	

Alto

	

3–5 h




P0

	

Control de calidad antes de publicar

	

Alto

	

2–3 h




P1

	

Optimizar carga de portadas

	

Alto en rendimiento

	

2–4 h




P1

	

Búsqueda global y filtros eficientes

	

Alto en usabilidad

	

4–8 h




P1

	

Medición continua de CWV

	

Alto en diagnóstico

	

2–4 h




P2

	

Enriquecer datos estructurados y sameAs

	

Complementario

	

2–3 h




P2

	

Generar imágenes WebP/AVIF durante la carga

	

Variable

	

3–5 h




Aplazado

	

Ampliación de páginas de editoriales

	

Menor prioridad actual

	

—

Los tiempos son estimaciones de implementación sobre tu arquitectura, no resultados de una auditoría ejecutada en el repositorio.

Google distingue entre descubrir una página, rastrearla, indexarla y decidir mostrarla. Mejorar una fase no garantiza automáticamente la siguiente. 
developers.google.com
+2

A. Páginas de autor
A1. Qué debe contener una ficha de autor para competir en Google

La página no debería ser únicamente una biografía seguida de tarjetas comerciales. Debería resolver las distintas intenciones de búsqueda asociadas a un escritor desde una sola URL.

Tres modelos reales que merece la pena estudiar

1. Fantastic Fiction

Ficha de Rebecca Yarros

Organiza las obras por series, numeración, títulos independientes y próximas publicaciones. Es un buen modelo para responder búsquedas sobre orden de lectura.

Coste de adaptación: 0 € · 3–5 h
Riesgo: confundir orden editorial con orden narrativo.

2. Open Library

Ficha de Isabel Allende

Combina identidad, obras, materias, ediciones e identificadores externos. Es especialmente útil como modelo de normalización bibliográfica.

Coste de adaptación: 0 € · 2–4 h
Riesgo: duplicados y metadatos incompletos.

3. Planeta de Libros

Ficha de Isabel Allende

Combina biografía, novedades, bibliografía y acceso directo a las fichas comerciales. Es un referente adecuado para un catálogo español.

Coste de adaptación: 0 € · 2–4 h
Riesgo: convertir la página en un escaparate sin orientación lectora.

Las tres páginas han sido localizadas y contrastadas durante esta consulta. No he verificado sus estadísticas privadas de tráfico ni su posicionamiento para cada consulta. 
fantasticfiction.com
+2

Plantilla que implantaría en tus 808 autores
davidportodiaz.com / autores / rebecca-yarros
Rebecca Yarros
Fantasía romántica · Romance contemporáneo

Biografía breve y contextualización de su obra.

Wikidata · Web oficial · Referencias bibliográficas

Por dónde empezar a leer a Rebecca Yarros

Alas de sangre

Entrada a su serie de fantasía romántica.

Libros de Rebecca Yarros en orden

1. Alas de sangre

Empíreo

2. Alas de hierro

Empíreo

3. Alas de ónix

Empíreo

Otros libros independientes

Obras agrupadas, con sus ediciones disponibles.

Autores parecidos y qué tienen en común

Enlaces a otros autores del catálogo, con motivos específicos.
Propuesta de estructura, no captura de la web actual.

La estructura editorial completa incluiría:

Quién es el autor: biografía comprobada, géneros y trayectoria.

Por dónde empezar: entre uno y tres libros, explicando las diferencias.

Sagas y orden de lectura.

Bibliografía agrupada por obras, no por ISBN.

Ediciones disponibles en España.

Temas y características de su narrativa.

Autores similares con enlaces internos.

Fuentes utilizadas y fecha de revisión real.

Datos estructurados: Person frente a ProfilePage

Aquí hay una distinción importante. Google documenta ProfilePage principalmente para perfiles de personas vinculadas a la creación de contenido dentro de una plataforma. Una ficha editorial sobre un escritor externo no encaja necesariamente en ese supuesto.

Para tu catálogo utilizaría WebPage + Person como entidad principal, enlazada mediante un @id estable desde cada Book.

Ejemplo esquemático para el generador:

JSON
{
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "WebPage",
      "@id": "{{author_url}}#webpage",
      "url": "{{author_url}}",
      "mainEntity": {
        "@id": "{{author_url}}#person"
      }
    },
    {
      "@type": "Person",
      "@id": "{{author_url}}#person",
      "name": "{{author_name}}",
      "url": "{{author_url}}",
      "description": "{{verified_description}}",
      "sameAs": [
        "{{verified_wikidata_url}}",
        "{{verified_bne_url}}",
        "{{verified_viaf_url}}"
      ]
    }
  ]
}

Desde la ficha del libro:

JSON
{
  "@type": "Book",
  "name": "{{book_title}}",
  "isbn": "{{isbn}}",
  "author": {
    "@type": "Person",
    "@id": "{{author_url}}#person",
    "name": "{{author_name}}",
    "url": "{{author_url}}"
  }
}

No rellenaría identificadores inexistentes ni campos vacíos.

Prueba en un día: generar 20 fichas de distintos tipos de autor, validar el JSON-LD y comprobar que las relaciones entre libros y autores coinciden con el HTML visible.

Herramientas:

Schema Markup Validator

Google Rich Results Test

Documentación oficial de ProfilePage

Fuentes consultadas el 02/12/2026. El marcado semántico ayuda a identificar las entidades, pero no garantiza resultados enriquecidos ni indexación. 
developers.google.com
+2

A2. Cómo generar contenido propio para 800 autores automáticamente

No pondría a una IA a investigar y escribir 800 biografías desde cero. Separaría la obtención de datos, la resolución de identidades, la aportación editorial y la redacción.

Tres fuentes automatizables

Solución

	

Datos aprovechables

	

Coste

	

Riesgo




Wikidata

	

Identidad, fechas, premios, géneros e identificadores

	

0 €

	

Homónimos y datos incompletos




BNE

	

Autoridades, variantes de nombres y bibliografía

	

0 €

	

Normalización de registros




Open Library

	

Obras, ediciones, títulos y años de publicación

	

0 €

	

Duplicados y cobertura desigual

Solución 1. Wikidata como identificador maestro.

Buscar candidatos mediante la API:

Bash
curl -G 'https://www.wikidata.org/w/api.php' \
  --data-urlencode 'action=wbsearchentities' \
  --data-urlencode 'search=Isabel Allende' \
  --data-urlencode 'language=es' \
  --data-urlencode 'format=json'

Propiedades que interesa recuperar:

Propiedad

	

Información




P569

	

Fecha de nacimiento




P570

	

Fecha de fallecimiento




P106

	

Ocupación




P136

	

Género




P800

	

Obras destacadas




P166

	

Premios




P856

	

Web oficial




P214

	

Identificador VIAF




P950

	

Identificador histórico BNE




P648

	

Identificador Open Library

Una vez identificado el autor, almacenar su QID permanentemente para evitar nuevas búsquedas innecesarias.

Fuentes: API de Wikidata, servicio SPARQL y control de autoridades. Consultadas el 02/12/2026. 
Wikidata
+2

Solución 2. BNE para autores españoles y ediciones en castellano.

Utilizar los registros de autoridad y bibliográficos para contrastar nombres, seudónimos, fechas y obras.

La BNE ofrece descargas en formatos reutilizables, entre ellos CSV y JSON.

Descarga de registros de la BNE. Actualizada el 02/06/2026.

Datos enlazados de la BNE.

Datos BNE.

Existe una transición de identificadores bibliográficos de la BNE documentada durante 2025 y 2026. Guardaría los identificadores originales y comprobaría las correspondencias antes de generar los enlaces sameAs. 
Biblioteca Nacional de España
+2

Solución 3. Open Library para enriquecer la bibliografía.

Endpoints documentados:

Texto sin formato
https://openlibrary.org/search/authors.json?q=Isabel+Allende

https://openlibrary.org/authors/OL228079A.json

https://openlibrary.org/authors/OL228079A/works.json?limit=100

https://openlibrary.org/search.json

Especialmente útil para separar una obra original de sus múltiples ediciones, traducciones y formatos.

Fuentes: Authors API, Search API, repositorio de Internet Archive. Consultadas el 02/12/2026. 
Open Library
+2

Para los 800 autores existentes, haría una prueba inicial de 30: diez españoles, diez internacionales y diez poco conocidos. Mediría el porcentaje de identificaciones correctas, cobertura y errores antes de escalar.

Arquitectura recomendada para la generación editorial

Catálogo propio

ISBN · títulos · géneros · ediciones

Wikidata

Identidad

BNE

Autoridades

Open Library

Obras

Normalizador Python

Resolución de identidad, deduplicación y evidencias

IA editorial

Introducciones, orientación lectora y síntesis

Validación automática + revisión por muestreo

Datos, títulos, años, sagas, similitud y enlaces

Generador HTML

Publicación · Sitemap · Buscador
Qué debe hacer Python y qué debe hacer la IA

Tarea

	

Responsable




Fechas y nacionalidades

	

Python + fuentes




Identificadores externos

	

Python




Número de obras del catálogo

	

Python




Orden cronológico

	

Python




Agrupación de ediciones

	

Python




Orden narrativo de sagas

	

Datos editoriales verificados




Resumen biográfico

	

IA con evidencias




Por dónde empezar

	

IA con evidencias y criterios editoriales




Diferencias entre obras

	

IA con evidencias




Autores semejantes

	

Algoritmo de candidatos + IA




Validación de nombres y títulos

	

Python




Generación de HTML y JSON-LD

	

Python

Guardaría un fichero de evidencias separado de la ficha final:

JSON
{
  "author_id": "",
  "identity_status": "verified",
  "wikidata_id": "",
  "bne_id": "",
  "viaf_id": "",
  "openlibrary_id": "",
  "facts": [],
  "works": [],
  "series": [],
  "reading_entries": [],
  "related_authors": [],
  "sources": [],
  "review_status": "pending",
  "content_hash": "",
  "last_verified": null
}

La IA recibiría únicamente las evidencias necesarias y devolvería JSON estructurado. Cada afirmación factual relevante tendría referencias a esas evidencias en el fichero interno.

El verdadero contenido diferencial no es la biografía reescrita. Es resolver preguntas como qué libro elegir primero, cuáles pertenecen a la misma saga, qué títulos son independientes, qué ediciones existen en castellano y qué leer después.

Google confirma que la generación automática puede resultar útil, pero que producir grandes cantidades de páginas sin aportar utilidad adicional puede constituir contenido de baja calidad o abuso a escala.

Fuente: Google Search: contenido generado mediante IA, consultada el 02/12/2026. 
Google for Developers
+1

Coste estimado: 0 € en fuentes y procesamiento local; la redacción dependerá del sistema de IA empleado. No regeneraría los 800 autores cada noche, sino únicamente aquellos cuyas evidencias o contenidos hayan cambiado.

A3. Enlazado interno: ninguna página huérfana

Con 181 páginas de catálogo, depender exclusivamente de una paginación secuencial es una mala arquitectura. El usuario y el buscador deben disponer de varios caminos relevantes hacia cada ficha.

Tres soluciones complementarias

Solución

	

Coste

	

Riesgo

	

Prueba en un día




Grafo de enlaces con Python y Selectolax

	

0 €

	

Normalización de URLs

	

Analizar todo el HTML generado




Directorios de autores, géneros y paginación HTML

	

0 €

	

Exceso de enlaces repetidos

	

Generar directorios y medir profundidad




Lychee para enlaces rotos

	

0 €

	

Falsos positivos externos

	

Ejecutar sobre el directorio de salida

Selectolax tiene una versión publicada el 22/10/2026. Lychee es un comprobador de enlaces utilizado en proyectos públicos, entre ellos herramientas de mantenimiento de TLDR Pages. 
PyPI
+1

Arquitectura de navegación
Los enlaces entre fichas deben existir en el HTML generado, sin depender de que el visitante utilice los filtros o el buscador.

Cada ficha de libro debe enlazar a su autor o autores, género principal, saga cuando exista y una selección relevante de obras relacionadas.

Cada ficha de autor debe enlazar a sus libros, géneros representativos, autores semejantes y, cuando corresponda, sus sagas.

Los directorios alfabéticos de autores y los listados de géneros permiten acceder a fichas que quedarían enterradas en las últimas páginas del catálogo.

Medir el grafo desde CI

Herramientas:

Selectolax: extracción rápida de enlaces HTML.

NetworkX: análisis opcional de grafos.

Lychee: detección de enlaces rotos.

Google: enlaces rastreables.

Google recomienda que las páginas importantes estén enlazadas desde otras páginas y que la paginación tenga enlaces HTML rastreables. 
Google for Developers
+1

Ejemplo del núcleo del análisis en Python, una vez normalizadas las URLs:

Python
Ejecutar
from collections import Counter, deque


def audit_graph(graph, sitemap_urls, home):
    incoming = Counter(
        target
        for source, targets in graph.items()
        for target in set(targets)
        if target != source
    )


    depth = {home: 0}
    queue = deque([home])


    while queue:
        source = queue.popleft()
        for target in graph.get(source, []):
            if target not in depth:
                depth[target] = depth[source] + 1
                queue.append(target)


    return {
        "orphans": sorted(
            url for url in sitemap_urls
            if url != home and incoming[url] == 0
        ),
        "unreachable": sorted(
            set(sitemap_urls) - set(depth)
        ),
        "deep_pages": sorted(
            url for url in sitemap_urls
            if depth.get(url, 0) > 4
        ),
        "weak_links": sorted(
            url for url in sitemap_urls
            if url != home and incoming[url] < 2
        ),

En el extractor excluiría enlaces externos, fragmentos, autorreferencias y canonicals duplicadas. El grafo debe reflejar enlaces reales de navegación, no relaciones declaradas únicamente en JSON-LD.

Presupuestos SEO para CI

Comprobación

	

Objetivo

	

Tratamiento




Nuevas fichas huérfanas

	

0

	

Bloquear PR




Nuevas fichas inaccesibles desde inicio

	

0

	

Bloquear PR




Enlaces internos rotos

	

0

	

Bloquear PR




Libros sin enlace a su autor identificado

	

0

	

Bloquear PR




Autores sin enlace a sus libros disponibles

	

0

	

Bloquear PR




Profundidad superior a 4 clics

	

Minimizar

	

Aviso




Fichas con menos de 2 enlaces entrantes

	

Minimizar

	

Aviso

Estos son objetivos internos de ingeniería, no umbrales impuestos por Google.

Para un sitio de tu tamaño, ejecutaría el análisis sobre el HTML local, sin lanzar 18.656 solicitudes HTTP en cada PR.

A4. Umbral mínimo antes de publicar autores nuevos

Google no exige una extensión determinada de texto. Añadir 300 palabras vacías a una ficha no la convierte en una página útil. 
Google for Developers

Implantaría tres estados de publicación.

PENDING

Autor pendiente de identificación

Solo existe un nombre obtenido de una edición o no se ha resuelto un homónimo. Se guarda en el JSON interno sin generar una página pública.

PROVISIONAL

Autor identificado, ficha incompleta

Puede existir una página útil para navegar por sus libros, pero con noindex y fuera del sitemap mientras se completa el contenido.

READY

Autor listo para indexación

Identidad resuelta, obras enlazadas, información contrastada y orientación lectora. Entra en el sitemap.

Tres soluciones de publicación

Estrategia

	

Coste

	

Riesgo

	

Cuándo usarla




Bloquear generación hasta completar datos

	

0 €

	

Retrasar fichas útiles

	

Identidad dudosa




Publicación provisional con noindex

	

0 €

	

Olvidar retirar noindex

	

Fichas navegables incompletas




Publicación directa tras validación

	

0 €

	

Control insuficiente

	

Autores bien identificados

Mi criterio mínimo para pasar a READY sería:

YAML
author_publish_gate:
  identity_verified: true
  linked_catalogue_works_min: 1
  factual_sources_min: 1
  unsupported_claims_max: 0
  broken_internal_links_max: 0
  incoming_internal_links_min: 1
  editorial_value_required: true

  recommended:
    verified_sources_min: 2
    incoming_internal_links_min: 2
    biography: true
    reading_guidance: true
    bibliography: true

Un autor con una sola obra puede tener una ficha perfectamente válida. No lo descartaría por no tener tres libros o por no disponer de un registro en Wikidata.

Separaría los sitemaps
Texto sin formato
/sitemap.xml
/sitemaps/books.xml
/sitemaps/authors.xml
/sitemaps/categories.xml
/sitemaps/catalogue.xml

Esto no mejora automáticamente el posicionamiento, pero facilita comprobar qué familias de URLs se indexan peor.

El campo lastmod debe actualizarse cuando cambie el contenido relevante de una ficha, no porque se haya ejecutado de nuevo el generador nocturno.

Fuentes consultadas el 02/12/2026:

Google: crear y enviar un sitemap · API de Search Console. 
Google for Developers
+2

Prueba de un día: simular la entrada de 30 autores nuevos, incluyendo homónimos, seudónimos, autores desconocidos y autores con una única obra. Confirmar que ninguna ficha provisional entra por error en el sitemap.

B. Velocidad de una web estática grande
B1. Optimizar el hub de 100 tarjetas

Antes de reducir las 100 tarjetas por página, probaría a optimizar su carga. No es lo mismo tener 100 portadas declaradas en el HTML que descargar y renderizar las 100 inmediatamente.

Los objetivos oficiales de Core Web Vitals

LCP

≤ 2,5 s

Tiempo de carga del contenido principal
≤ 2,5 s
4 s
> 4 s

INP

≤ 200 ms

Capacidad de respuesta a interacciones
≤ 200 ms
500 ms
> 500 ms

CLS

≤ 0,1

Estabilidad visual
≤ 0,1
0,25
> 0,25
Objetivos de experiencia real en el percentil 75, diferenciando móvil y escritorio.

Fuentes: Google Search: Core Web Vitals y definición de umbrales. 
Google for Developers
+2

Solución 1. Carga nativa de imágenes y dimensiones explícitas

Prioridad P0 · Coste 0 € · 1–2 horas · Riesgo bajo.

Es la primera mejora que aplicaría.

Para las imágenes visibles al entrar en la página, usar carga normal. Solo la imagen que previsiblemente sea el elemento LCP debería recibir prioridad alta, cuando el análisis de Lighthouse confirme que lo es.

HTML
<img
  src="/covers/libro-240.webp"
  width="240"
  height="360"
  loading="eager"
  fetchpriority="high"
  alt="Portada de Título del libro">

Para las demás portadas situadas fuera de la primera pantalla:

HTML
<img
  src="/covers/libro-240.webp"
  width="240"
  height="360"
  loading="lazy"
  decoding="async"
  alt="Portada de Título del libro">

CSS:

CSS
.book-cover {
  aspect-ratio: 2 / 3;
  width: 100%;
  overflow: hidden;
}

.book-cover img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

Las dimensiones declaradas en cada imagen deben corresponder a su proporción real, aunque el contenedor visual tenga una proporción común para todas las tarjetas.

Prueba en un día: comparar cinco ejecuciones de Lighthouse antes y después sobre el hub. Medir LCP, CLS, solicitudes de imágenes y transferencia inicial.

Evidencia real: el Web Almanac 2025, elaborado con datos del rastreo de julio de 2025, documenta el uso de fetchpriority="high" en el 17 % de las páginas móviles que tienen una imagen como LCP.

Fuentes: Optimize LCP, Lazy loading y Web Almanac 2025: Performance. 
web.dev
+3

Solución 2. WebP y AVIF generados durante la carga nocturna

Prioridad P1 · Coste 0 € en procesamiento local · 2–4 horas · Riesgo medio.

No necesitas pagar un servicio de transformación de imágenes. Python puede crear las variantes durante la incorporación de libros.

Utilizaría Pillow, cuya documentación actual recoge escritura de WebP y AVIF. 
Pillow (PIL Fork) 12.3.0 documentation

Bash
pip install Pillow
Python
Ejecutar
from pathlib import Path
from PIL import Image, ImageOps


def generate_cover(source, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)


    original = ImageOps.exif_transpose(
        Image.open(source)
    ).convert("RGB")


    for width in (160, 320):
        image = original.copy()
        image.thumbnail(
            (width, width * 2),
            Image.Resampling.LANCZOS
        )


        image.save(
            destination / f"{width}.webp",
            format="WEBP",
            quality=78,
            method=4
        )

Y en el HTML:

HTML
<img
  src="/covers/ISBN/160.webp"
  srcset="
    /covers/ISBN/160.webp 160w,
    /covers/ISBN/320.webp 320w"
  sizes="(max-width: 600px) 140px, 160px"
  width="160"
  height="240"
  loading="lazy"
  decoding="async"
  alt="Portada del libro">

El generador debe sustituir los anchos y alturas del ejemplo por las dimensiones efectivamente producidas.

Empezaría por WebP, no por AVIF. AVIF merece una comparación posterior de peso, calidad del texto de las portadas y tiempo de conversión.

Simulador de ahorro de imágenes
Estimaciones modificables, no mediciones de tus portadas actuales.
Número de portadas
Peso medio original

100 KB

Peso medio optimizado

25 KB

Imágenes descargadas inicialmente

12

Transferencia de portadas por visita al hub

100 originales

10.00 MB

Carga optimizada

0.30 MB

Reducción inicial estimada
97.0 %
Peso de una variante de todo el catálogo
0.43 GB

Con 17.291 fichas, antes de generar todas las variantes comprobaría cómo afecta al número de archivos desplegados y al tamaño del repositorio. Generaría únicamente las variantes necesarias y las reutilizaría entre ediciones cuando compartan exactamente la misma portada.

Prueba en un día: procesar 200 portadas representativas. Comparar original, WebP y AVIF por peso, calidad visual y tiempo de generación. No convertir todavía las 17.291.

Solución 3. content-visibility para reducir trabajo de renderizado

Prioridad P1 · Coste 0 € · 30–60 minutos · Riesgo bajo-medio.

Permite que el navegador posponga parte del trabajo de renderizado de contenido alejado de la pantalla.

CSS
.book-card--below-fold {
  content-visibility: auto;
  contain-intrinsic-size: auto 320px;
}

Los 320 px son un ejemplo. Deben ajustarse a la altura real de las tarjetas en cada diseño responsive.

Aplicaría la propiedad a las tarjetas fuera de la primera pantalla o a bloques de filas de altura predecible. No a todo el contenido principal indiscriminadamente.

Prueba en un día: grabar una traza de rendimiento en Chrome DevTools, desplazarse por el listado y comprobar renderizado, estabilidad visual y respuesta de los filtros.

Fuente: Chrome/web.dev: content-visibility, documentación consultada el 02/12/2026. 
web.dev

B2. Filtros en cliente: JSON fragmentado, Pagefind o HTML

Aquí cuestionaría directamente el funcionamiento actual del hub.

Si los filtros operan únicamente sobre las 100 tarjetas de la página visible, entonces no funcionan como filtros globales de catálogo. Un usuario que seleccione fantasía juvenil espera encontrar todos los libros que cumplen los criterios, no solo los correspondientes a la página 57.

Comparativa de las tres soluciones

HTML estático

0 €
Filtrado sobre las tarjetas existentes.

Filtrado local

Búsqueda global

Simplicidad

Escalabilidad

JSON fragmentado

0 €
Índice propio de facetas, precios y metadatos.

Filtrado local

Búsqueda global

Simplicidad

Escalabilidad

Pagefind

0 €
Búsqueda de texto completo e índices estáticos por fragmentos.

Filtrado local

Búsqueda global

Simplicidad

Escalabilidad

Valoración técnica orientativa de 1 a 5. No representa un benchmark ejecutado sobre tu web.
Solución 1. Pagefind

Mi primera elección para búsqueda global por título, autor, temática y texto.

Pagefind sigue teniendo desarrollo durante 2026: su registro de cambios recoge, por ejemplo, la versión 1.5.0-beta.2 del 3 de abril de 2026.

Además, tiene un caso de uso real verificable: Astro Starlight lo incorpora como buscador predeterminado de sitios de documentación. No es necesario migrar a Astro para utilizarlo. 
GitHub
+2

Instalación:

Bash
npm install --save-dev pagefind
npx pagefind --site dist

En las fichas individuales de libros:

HTML
<main data-pagefind-body>

  <h1 data-pagefind-meta="title">
    Título del libro
  </h1>

  <span data-pagefind-filter="genero">
    Fantasía
  </span>

  <span data-pagefind-filter="publico">
    Juvenil
  </span>

  <span data-pagefind-filter="formato">
    Tapa blanda
  </span>

</main>

Consulta de libros sin introducir una búsqueda textual:

JavaScript
const pagefind = await import(
  "/pagefind/pagefind.js"
);

const search = await pagefind.search(null, {
  filters: {
    genero: "Fantasía",
    publico: "Juvenil"
  }
});

const books = await Promise.all(
  search.results
    .slice(0, 30)
    .map(result => result.data())
);

Pagefind permite cargar los datos detallados únicamente de los resultados que se van a mostrar.

Fuentes:

Repositorio Pagefind · Versiones · API de filtros · Implementación real en Starlight.

La documentación de Pagefind afirma que puede realizar búsquedas en sitios de 10.000 páginas con una transferencia total inferior a 300 KB. Es una referencia del proyecto, no una medición garantizada para tus 17.291 libros. 
Pagefind
+1

Coste: 0 €.
Riesgo: aumento del tiempo de construcción e índices demasiado grandes si incluyes contenido repetido, menús y páginas de listados.

Prueba en un día: indexar el catálogo completo, medir tamaño del índice y ejecutar 30 búsquedas desde una conexión móvil simulada. Excluir las páginas de catálogo y otros resultados duplicados si el buscador está destinado a localizar fichas individuales.

Solución 2. Índice JSON especializado por facetas

Mi elección para precios, rangos numéricos, ordenaciones y combinaciones exactas de filtros.

En lugar de enviar un JSON con todas las sinopsis, autores, portadas y descripciones, generaría índices compactos.

Texto sin formato
/search-index/
    manifest.json
    genre-fantasia.json
    genre-romance.json
    genre-historica.json
    audience-adults.json
    audience-young.json
    format-paperback.json
    prices.json
    records-000.json
    records-001.json

Los índices de facetas contendrían identificadores numéricos de libros. El navegador realizaría intersecciones de conjuntos y descargaría únicamente los registros necesarios para las primeras tarjetas.

JavaScript
function intersect(a, b) {
  const values = new Set(b);
  return a.filter(id => values.has(id));
}

No cargaría 17.000 elementos en el DOM. Mostraría 24–40 resultados y paginaría el resto.

Coste: 0 €.
Riesgo: más código propio, invalidación de caché y mantenimiento de índices.

Prueba en un día: crear índices para género, público y formato; ejecutar 30 combinaciones y comparar sus resultados con los obtenidos directamente del catálogo Python.

Es una implementación propuesta, no un repositorio bibliográfico concreto que haya verificado en producción. La estrategia de fragmentación sí está respaldada por implementaciones reales como Pagefind.

Solución 3. Filtros sobre HTML

Para las 100 tarjetas de la página actual, JavaScript nativo es suficiente.

JavaScript
const cards = [
  ...document.querySelectorAll(".book-card")
];

function filterCards(genre) {
  for (const card of cards) {
    card.hidden = Boolean(
      genre && card.dataset.genre !== genre
    );
  }
}

Coste: 0 €.
Riesgo: alcance limitado a las tarjetas cargadas.

Prueba en un día: comprobar los tiempos de interacción sobre 100 tarjetas en un dispositivo móvil simulado. Si el filtro pretende abarcar todo el catálogo, comparar además el número real de resultados con el JSON maestro.

Qué combinación utilizaría

Función

	

Tecnología




Navegación rastreable

	

HTML estático




Directorios de géneros y autores

	

HTML estático




Búsqueda por título y autor

	

Pagefind




Búsqueda dentro de sinopsis y fichas

	

Pagefind




Filtros exactos de género, edad y formato

	

Pagefind o JSON




Rangos de precio

	

JSON especializado




Ordenación numérica

	

JSON especializado




Resultados visibles

	

24–40 tarjetas

No crearía tres buscadores independientes. Mantendría una única interfaz de usuario, con Pagefind como base y un índice adicional únicamente si las pruebas demuestran que los filtros numéricos lo necesitan.

B3. Medición gratuita y continua de CWV

Necesitas distinguir tres tipos de medición: datos reales de Google, datos reales propios y pruebas sintéticas en CI. Cada uno resuelve una necesidad diferente.

Solución 1. Chrome UX Report API (CrUX)

Coste: 0 € · Riesgo: ausencia de datos en URLs con poco tráfico.

Google ofrece una API gratuita para consultar métricas de experiencia real. La documentación consultada indica 150 consultas por minuto por proyecto.

Los resultados representan una ventana móvil de 28 días, por lo que no sirven para determinar inmediatamente si un despliegue de esta mañana ha mejorado la experiencia. 
Chrome for Developers
+1

Activación:

Acceder a Google Cloud API Library.

Activar Chrome UX Report API.

Crear una clave en Credentials.

Guardarla en GitHub Actions como CRUX_API_KEY.

Ejecutar una consulta diaria y almacenar los resultados.

Bash
curl -s -X POST \
"https://chromeuxreport.googleapis.com/v1/records:queryRecord?key=$CRUX_API_KEY" \
-H "Content-Type: application/json" \
-d '{
  "origin": "https://davidportodiaz.com",
  "formFactor": "PHONE",
  "metrics": [
    "largest_contentful_paint",
    "interaction_to_next_paint",
    "cumulative_layout_shift"
  ]
}'

Consultaría el dominio y una selección de fichas representativas. Si una URL no dispone de datos suficientes, utilizaría la medición del origen como información separada, no como si fuera el resultado específico de esa URL.

Fuentes: CrUX API y CrUX History API, consultadas el 02/12/2026.

Prueba en un día: consultar dominio, portada, catálogo, cinco autores y diez libros.

Solución 2. Web Vitals + Cloudflare Worker

Coste: potencialmente 0 € con el volumen y plan adecuados · Riesgo: muestras pequeñas o sesgadas.

La librería oficial GoogleChrome/web-vitals permite obtener las métricas directamente desde el navegador del visitante. Su changelog incluye la versión 5.3.0 del 28/05/2026. 
GitHub
+1

Arquitectura:

Navegador del lector

web-vitals: LCP, INP y CLS
sendBeacon

Cloudflare Worker

Recepción de métricas

Workers Analytics Engine

Agregación por plantilla y dispositivo

Informe diario

Percentil 75 · tendencias · regresiones

Código del navegador:

JavaScript
import { onCLS, onINP, onLCP } from "web-vitals";

const template =
  document.body.dataset.template || "other";

function report(metric) {
  const payload = JSON.stringify({
    name: metric.name,
    value: metric.value,
    id: metric.id,
    template,
    viewport: window.innerWidth < 768
      ? "small"
      : "large"
  });

  if (!navigator.sendBeacon("/api/vitals", payload)) {
    fetch("/api/vitals", {
      method: "POST",
      body: payload,
      keepalive: true
    }).catch(() => {});
  }
}

onCLS(report);
onINP(report);
onLCP(report);

El Worker almacenaría las métricas de forma agregable:

JavaScript
export default {
  async fetch(request, env) {
    if (
      new URL(request.url).pathname !== "/api/vitals" ||
      request.method !== "POST"
    ) {
      return new Response(null, { status: 404 });
    }

    let metric;

    try {
      metric = await request.json();
    } catch {
      return new Response(null, { status: 400 });
    }

    if (
      !["LCP", "INP", "CLS"].includes(metric.name) ||
      !Number.isFinite(metric.value) ||
      metric.value < 0
    ) {
      return new Response(null, { status: 400 });
    }

    env.VITALS.writeDataPoint({
      indexes: [metric.name],
      blobs: [
        String(metric.template || "other"),
        String(metric.viewport || "unknown"),
        String(metric.id || "")
      ],
      doubles: [metric.value]
    });

    return new Response(null, { status: 204 });
  }
};

Configuración de ejemplo en wrangler.toml:

toml
[[analytics_engine_datasets]]
binding = "VITALS"
dataset = "web_vitals"

Agruparía las métricas por plantilla:

Inicio.

Catálogo.

Libro.

Autor.

Género.

Búsqueda y filtros.

La documentación de Cloudflare consultada, actualizada durante 2026, recoge el funcionamiento de Analytics Engine y su modelo de precios. No he comprobado el consumo real de tu cuenta ni puedo garantizar el coste cero para cualquier volumen.

Fuentes: Analytics Engine, precios y límites. 
Cloudflare Analytics docs
+1

Prueba en un día: desplegar el endpoint en staging, realizar navegaciones desde Chrome y comprobar que las métricas aparecen agrupadas correctamente. Para obtener percentiles fiables será necesario acumular visitas reales y tratar las mediciones repetidas de una misma métrica.

Solución 3. Lighthouse CI con presupuestos y tolerancia al ruido

Coste: 0 € en herramientas · Riesgo: falsos fallos por variabilidad de los runners.

No ejecutaría Lighthouse sobre las 18.656 URLs ni lo convertiría en un requisito estricto para cada PR de datos nocturna.

Utilizaría cinco plantillas representativas y la mediana de varias ejecuciones.

La documentación oficial de Lighthouse indica que utilizar la mediana de cinco ejecuciones proporciona una medición más estable que una sola ejecución. 
GitHub

Instalación:

Bash
npm install --save-dev @lhci/cli

Configuración orientativa de lighthouserc.cjs:

JavaScript
module.exports = {
  ci: {
    collect: {
      staticDistDir: "./dist",
      numberOfRuns: 5,
      url: [
        "http://localhost/",
        "http://localhost/libros/",
        "http://localhost/libros/LIBRO-REAL/",
        "http://localhost/autores/AUTOR-REAL/",
        "http://localhost/generos/GENERO-REAL/"
      ]
    },

    assert: {
      assertions: {
        "largest-contentful-paint": [
          "warn", {
            maxNumericValue: 2500,
            aggregationMethod: "median"
          }
        ],
        "cumulative-layout-shift": [
          "error", {
            maxNumericValue: 0.15,
            aggregationMethod: "median"
          }
        ],
        "total-blocking-time": [
          "warn", {
            maxNumericValue: 200,
            aggregationMethod: "median"
          }
        ],
        "categories:performance": [
          "warn", {
            minScore: 0.85,
            aggregationMethod: "median"
          }
        ],
        "total-byte-weight": [
          "warn", {
            maxNumericValue: 800000,
            aggregationMethod: "median"
          }
        ]
      }
    },

    upload: {
      target: "filesystem",
      outputDir: "./lhci-reports"
    }
  }
};

Las rutas deben sustituirse por URLs reales del generador.

Ejecución:

Bash
npx lhci autorun

Fuentes: Lighthouse CI, configuración de presupuestos y variabilidad de Lighthouse. Consultadas el 02/12/2026. 
GitHub
+1

Presupuestos que establecería

Estos valores son objetivos iniciales internos que ajustaría después de obtener una línea base.

Métrica

	

Objetivo

	

Aviso

	

Fallo grave




LCP laboratorio

	

2.500 ms

	

3.000 ms

	

4.000 ms




CLS laboratorio

	

0,10

	

0,12

	

0,15




TBT

	

150 ms

	

200 ms

	

400 ms




JavaScript inicial comprimido

	

50 KB

	

100 KB

	

150 KB




Transferencia inicial

	

400 KB

	

800 KB

	

1.200 KB




HTML comprimido del hub

	

60 KB

	

100 KB

	

150 KB




Puntuación Lighthouse

	

95

	

85

	

No bloquear solo por puntuación




Respuesta del filtro en prueba controlada

	

100 ms

	

200 ms

	

500 ms

TBT es una métrica de laboratorio, no una medición equivalente a INP. Para INP utilizaría los datos de CrUX y web-vitals, además de pruebas de interacción.

Durante la primera semana dejaría la mayoría de los presupuestos en modo aviso. Después activaría los bloqueos sobre regresiones reproducibles.

Cuándo ejecutar cada control

Tipo de cambio

	

Comprobación




PR nocturna de libros

	

Enlaces, datos, sitemap y calidad




PR que cambia CSS

	

Lighthouse representativo




PR que cambia JavaScript

	

Lighthouse + pruebas de filtros




PR que cambia plantillas

	

Lighthouse + SEO estructural




Cada noche

	

Análisis global del HTML




Cada día

	

CrUX y métricas propias




Cada semana

	

Informe de evolución SEO y CWV

Así evitas convertir la mejora de velocidad en otra fuente de saturación de GitHub Actions.

3. Plan de implantación prioritario

He ordenado las 21 líneas de actuación por impacto estimado en tu catálogo, esfuerzo y utilidad para el usuario.

#

	

Tarea

	

Prioridad

	

Horas estimadas




1

	

Grafo de enlaces internos

	

P0

	

3




2

	

Directorio alfabético de autores

	

P0

	

2




3

	

Verificar enlaces libro ↔ autor

	

P0

	

2




4

	

Plantilla editorial completa de autor

	

P0

	

4




5

	

Bibliografías y sagas deduplicadas

	

P0

	

4




6

	

Control previo a publicación

	

P0

	

2




7

	

Separación de sitemaps

	

P0

	

1




8

	

Enriquecimiento mediante Wikidata

	

P0

	

3




9

	

Enriquecimiento mediante Open Library

	

P1

	

2




10

	

Contraste mediante BNE

	

P1

	

3




11

	

Validación de redacción y evidencias

	

P0

	

3




12

	

Lychee sobre enlaces internos

	

P1

	

1




13

	

Lazy loading y prioridad de imágenes

	

P0

	

1




14

	

Dimensiones de portadas

	

P0

	

1




15

	

content-visibility

	

P1

	

1




16

	

Conversión de portadas a WebP

	

P1

	

3




17

	

Pagefind con filtros globales

	

P1

	

4




18

	

Índices JSON especializados

	

P2

	

4




19

	

CrUX API

	

P1

	

1




20

	

Web Vitals + Worker

	

P1

	

3




21

	

Lighthouse CI por plantillas

	

P1

	

2

Distribución estimada del trabajo

P0 · Contenido, indexación y carga básica

26 h

P1 · Optimización y medición

19 h

P2 · Mejoras especializadas

4 h

49 horas estimadas de desarrollo. No incluye revisión editorial exhaustiva de los 808 autores.
4. Qué haría mañana en ocho horas

Hora

	

Trabajo

	

Resultado




09:00–11:00

	

Auditoría del grafo HTML

	

Listado de huérfanas y profundidad




11:00–12:30

	

Relaciones libro-autor-género

	

Enlaces internos corregidos




12:30–13:30

	

Sitemaps separados

	

Seguimiento por familias




13:30–14:00

	

Línea base Lighthouse

	

Métricas iniciales




14:00–15:30

	

Optimización de portadas

	

Menor carga inicial




15:30–16:30

	

Validación de autores

	

Control de publicación




16:30–17:00

	

CrUX y revisión final

	

Línea base de experiencia real

No comenzaría por convertir las 17.291 imágenes ni por rehacer el buscador entero. Primero comprobaría que las páginas actuales son accesibles, útiles y que Google puede descubrirlas mediante enlaces internos.

5. Cómo comprobar si estas mejoras funcionan

No basta con que CI esté en verde. Establecería una comparación de cohortes de páginas en Search Console.

Indicador

	

Frecuencia

	

Objetivo




Páginas huérfanas

	

Cada PR

	

0 nuevas




Autores con ficha completa

	

Diario

	

100 % progresivo




Libros con autor enlazado

	

Diario

	

100 % de autores identificados




URLs indexadas por sitemap

	

Semanal

	

Tendencia ascendente




Rastreadas sin indexar

	

Semanal

	

Tendencia descendente




Descubiertas sin indexar

	

Semanal

	

Tendencia descendente




Impresiones orgánicas de autores

	

Semanal

	

Crecimiento




Clics orgánicos de libros

	

Semanal

	

Crecimiento




CWV móvil p75

	

Diario

	

Umbrales buenos




Enlaces externos relevantes

	

Mensual

	

Crecimiento natural

Seleccionaría 100 fichas de autor para mejorar primero y otras 100 comparables como grupo de control. Haría lo mismo con fichas de libros actualmente sin indexar, siempre que se puedan identificar estados individuales.

Compararía resultados a los 7, 28 y 56 días, teniendo en cuenta las diferencias de demanda y rastreo.

6. Repositorios y herramientas que incorporaría

Herramienta

	

Función

	

Enlace




Selectolax

	

Auditoría HTML

	

GitHub




NetworkX

	

Grafo de enlaces

	

GitHub




Lychee

	

Enlaces rotos

	

GitHub




Open Library

	

Metadatos bibliográficos

	

GitHub




Pillow

	

Conversión de portadas

	

GitHub




Pagefind

	

Buscador y facetas

	

GitHub




Web Vitals

	

Métricas reales

	

GitHub




Lighthouse CI

	

Rendimiento en CI

	

GitHub




CrUX

	

Experiencia real de Chrome

	

Documentación




Wikidata

	

Identidad de autores

	

API

Conclusión

Tu ventaja competitiva no debería ser tener 17.000 libros. Hay catálogos mucho mayores. Debería ser responder mejor que ellos a las preguntas que tiene un lector español antes de elegir un libro.

Concentraría el trabajo en cinco frentes:

808 autores completos, con orientación lectora y bibliografías verificadas.

17.291 fichas conectadas, sin páginas huérfanas.

Publicación nocturna condicionada por controles de calidad.

Búsqueda y filtros sobre todo el catálogo, no únicamente sobre la página visible.

Rendimiento medido y optimizado sin incrementar el coste recurrente.

Dejaría las editoriales para después de completar libros y autores. También aplazaría cualquier esfuerzo por generar más combinaciones de páginas para captar búsquedas.

Para conseguir enlaces entrantes, las bibliografías completas, los órdenes de lectura y las comparativas editoriales son activos más susceptibles de ser enlazados por blogs literarios que otras 1.000 fichas comerciales prácticamente intercambiables.

Alcance de la verificación: he contrastado documentación oficial vigente, repositorios públicos, publicaciones de 2025–2026 y ejemplos de sitios bibliográficos existentes. No he ejecutado los scripts sobre tu repositorio, medido los CWV de tu dominio ni inspeccionado directamente Search Console. Los presupuestos, tiempos, umbrales editoriales y arquitecturas propuestas son decisiones técnicas recomendadas, pendientes de validación en staging; no resultados ya obtenidos ni garantías de indexación.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High