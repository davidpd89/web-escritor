ChatGPT dijo:
Ronda 8 — GEO/AEO: conseguir que las IAs recomienden tu catálogo de libros

Auditoría a 2 de diciembre de 2026 · Presupuesto: 0 €

Tu catálogo tiene una ventaja competitiva para el posicionamiento en buscadores generativos: dispone de aproximadamente 17.300 libros estructurados, generación automatizada de contenido, actualización diaria y capacidad para cruzar datos bibliográficos a escala.

Sin embargo, tener 18.431 fichas individuales no equivale a disponer de 18.431 respuestas útiles para una inteligencia artificial. Existe una diferencia fundamental entre identificar un libro y responder a alguien que busca su próxima lectura.

Mi propuesta es convertir parte del catálogo en una fuente editorial y bibliográfica especializada en literatura en español, capaz de responder preguntas, comparar obras y proporcionar datos originales que otros sitios puedan citar.

Todo ello aprovechando el JSON, los generadores Python y la infraestructura actuales, sin añadir servicios de pago.

1. Qué funciona realmente en GEO según los estudios de 2025-2026

Conviene distinguir cuatro objetivos:

Descubrimiento: que el buscador conozca la existencia de la página.

Recuperación: que seleccione la página como fuente relevante.

Citación: que incluya un enlace a tu web en la respuesta.

Recomendación: que mencione expresamente tu web como recurso para encontrar libros.

Son objetivos relacionados, pero no equivalentes.

Evidencia disponible

Técnica

	

Evidencia actual

	

Prioridad




SEO e indexación tradicional

	

Alta

	

P0




Contenido que responde directamente

	

Moderada-alta

	

P0




Información original y verificable

	

Moderada-alta

	

P0




Comparativas con criterios explícitos

	

Moderada

	

P0




Citas y estadísticas propias

	

Moderada-alta

	

P0




Actualización real del contenido

	

Moderada

	

P0




Bing e IndexNow

	

Respaldo técnico oficial

	

P0




Accesibilidad para rastreadores de IA

	

Respaldo técnico oficial

	

P0




Presencia editorial en comunidades

	

Moderada, variable

	

P1




Datos estructurados Schema.org

	

Útiles semánticamente; efecto GEO directo no demostrado

	

P1




Wikidata y entidades bibliográficas

	

Utilidad indirecta

	

P2




llms.txt

	

Evidencia débil

	

P2




llms-full.txt masivo

	

Beneficio no demostrado

	

P3

Estos son los estudios y novedades más relevantes que he localizado:

GEO: Generative Engine Optimization — Princeton y colaboradores

ACM KDD · Agosto de 2024 · Estudio fundacional

Las técnicas basadas en estadísticas, citas y referencias lograron mejoras de hasta aproximadamente un 40 % en determinadas métricas experimentales de visibilidad. No significa un 40 % más de tráfico ni garantiza ese incremento en las plataformas actuales.

Investigación original · Repositorio experimental 
collaborate.princeton.edu
+1

Coincidencia entre resultados tradicionales y citas de IA — Ahrefs

11 de agosto de 2025

Solo alrededor del 12 % de las URL citadas por los asistentes estudiados coincidía con los diez primeros resultados de Google para la consulta original. Esto apunta a la importancia de responder también a búsquedas derivadas y preguntas específicas.

Estudio completo 
ahrefs.com

Impacto de Schema.org sobre las citas — Ahrefs

11 de mayo de 2026

Comparación de 1.885 páginas que incorporaron datos estructurados frente a 4.000 páginas de control. No encontró una mejora importante y generalizada de las citas atribuible al marcado.

Estudio completo 
ahrefs.com

Análisis de las primeras 100 palabras — Surfer

Datos recogidos el 2 de junio de 2026

En su muestra de 100.000 ubicaciones de citas procedentes de Google AI Overviews, cerca del 40 % se encontraba en las primeras 100 palabras de las fuentes. Es una observación, no una prueba causal, pero respalda la conveniencia de responder pronto.

Investigación 
surfer.ai

Análisis de 137.210 dominios y llms.txt — Ahrefs

Datos de mayo de 2026

El 97 % de los archivos llms.txt estudiados no llegó a ser solicitado durante el periodo analizado. Su implantación masiva como estrategia de visibilidad carece de respaldo suficiente.

Estudio completo 
ahrefs.com

Redes sociales y contenido comunitario — Semrush

Noviembre de 2026 · Datos de enero a agosto

Las citas a los 18 dominios sociales estudiados aumentaron en los productos de IA de Google, pero descendieron en ChatGPT.

Estudio completo 
semrush.com

Evolución de las citas a plataformas sociales durante 2026
Variación entre enero y agosto · Muestra de Semrush

Google IA

+52 %

ChatGPT

−44 %

Google agrupa AI Overviews, AI Mode y Gemini. Datos de consultas estadounidenses; no son una predicción para el mercado español.

La conclusión es que no existe un truco GEO universal. La estrategia debe combinar contenido recuperable, autoridad temática, indexación y medición independiente por plataforma.

Dos investigaciones adicionales de 2026 refuerzan esta conclusión:

19 de julio de 2026: What Gets Cited: Competitive GEO in AI Answer Engines. Experimento de 252.000 pruebas con seis modelos. La relevancia temática tuvo mucho más peso que los cambios exclusivamente estéticos o de formato. 
doi.org
+1

10 de octubre de 2026: What Drives AI Citations?. Prepublicación basada en 158.099 respuestas y 468.037 citas. La recuperación de documentos explica considerablemente más variabilidad que las características superficiales de las páginas. 
arxiv.org

Para tu proyecto, esto significa que una buena página de «Libros parecidos a X» tiene más sentido que incorporar indiscriminadamente veinte preguntas frecuentes a cada ficha.

2. Canal ChatGPT Search

Problema: que ChatGPT conozca los libros de tu catálogo no implica que conozca tu web ni que la seleccione como fuente de recomendaciones.

Solución 1. Garantizar acceso a OAI-SearchBot
P0
Adaptación: 1–2 h · Riesgo: bajo · 0 €

Configurar el robots.txt del dominio principal y comprobar que el espejo de Cloudflare no devuelve desafíos, errores 403 o páginas intermedias.

OpenAI distingue el rastreador de búsqueda del utilizado para recopilar datos de entrenamiento.

Agente

	

Finalidad




OAI-SearchBot

	

Descubrimiento para búsquedas




GPTBot

	

Recopilación para entrenamiento




ChatGPT-User

	

Consultas iniciadas por usuarios

Fuentes oficiales, consultadas el 02/12/2026:

Documentación de rastreadores de OpenAI · FAQ para editores 
developers.openai.com
+1

La prioridad es OAI-SearchBot. Permitir GPTBot no constituye por sí solo una estrategia de posicionamiento en ChatGPT Search.

Solución 2. Crear páginas específicas de recomendaciones por similitud
P0
Adaptación: 12–20 h · Riesgo: medio · 0 €

Crear un generador independiente de las fichas actuales:

Texto sin formato
/recomendaciones/parecidos-a/
/recomendaciones/parecidos-a/el-nombre-del-viento/
/recomendaciones/parecidos-a/dune/
/recomendaciones/parecidos-a/la-sombra-del-viento/
/recomendaciones/parecidos-a/el-imperio-final/

Cada página debería ofrecer entre cinco y diez recomendaciones reales, con una explicación concreta de por qué encaja cada obra y en qué se diferencia del libro de referencia.

La similitud se puede calcular utilizando género, temática, público, ambientación, tipo de conflicto y descripción bibliográfica.

Repositorio para implementarlo: scikit-learn.

Código inicial para generar candidatos sin contratar ninguna API:

Python
Ejecutar
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def build_recommender(books):
    documents = [
        " ".join(
            str(book.get(field) or "")
            for field in (
                "genero",
                "temas",
                "ambientacion",
                "descripcion"
            )
        )
        for book in books
    ]


    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=2,
        sublinear_tf=True
    )


    matrix = vectorizer.fit_transform(documents)


    def recommend(index, limit=8):
        scores = cosine_similarity(
            matrix[index], matrix
        ).ravel()


        ranked = scores.argsort()[::-1]


        return [
            books[i]
            for i in ranked
            if i != index and scores[i] > 0

En producción añadiría exclusión de ediciones duplicadas, control de público y filtros temáticos. El algoritmo selecciona candidatos; el criterio editorial determina la recomendación final.

Fuente: estudio de recuperación semántica y citas de octubre de 2026. 
arxiv.org
+1

Solución 3. Construir una entidad editorial reconocible
P1
Adaptación: 4–8 h · Riesgo: bajo · 0 €

La web debe ser identificable como un proyecto especializado y no como una colección anónima de fichas de Amazon.

Crearía o reforzaría estas páginas:

Texto sin formato
/sobre-el-proyecto/
/metodologia-de-recomendaciones/
/fuentes-bibliograficas/
/criterios-editoriales/
/estadisticas-del-catalogo/

Deben explicar quién mantiene el catálogo, cómo se seleccionan las recomendaciones, qué fuentes se utilizan y cómo se corrigen los errores.

En cada ficha y comparativa, mostraría un enlace visible a la metodología y utilizaría identificadores JSON-LD consistentes para el sitio y su responsable.

Implementación: Jinja · Schema.org WebSite · Schema.org Person.

Fuente: investigación de Chen y Koudas, octubre de 2026, que diferencia la recuperación de páginas del conocimiento previo de las marcas.

3. Canal Perplexity

Problema: Perplexity puede seleccionar otras webs que aportan respuestas más completas o fácilmente verificables.

Solución 1. Acceso directo de sus rastreadores
P0
Adaptación: 1–2 h · Riesgo: bajo · 0 €

Permitir PerplexityBot y comprobar el acceso de Perplexity-User.

Documentación oficial, comprobada el 02/12/2026:

Perplexity Crawlers.

Direcciones IP de PerplexityBot.

Direcciones IP de Perplexity-User.

La propia documentación incluye instrucciones específicas para Cloudflare. 
Perplexity

Solución 2. Incorporar referencias bibliográficas verificables
P0
Adaptación: 5–10 h · Riesgo: bajo-medio · 0 €

En vez de limitar cada ficha a recomendaciones y botones de compra, incorporar un apartado con procedencia de los datos.

Ejemplo de módulo editorial
Información bibliográfica

Dato

	

Fuente




Autoría

	

Editorial o registro bibliográfico




ISBN

	

Edición identificada




Fecha de publicación

	

Editorial




Número de páginas

	

Ficha de la edición




Género y público

	

Clasificación del catálogo




Lecturas afines

	

Metodología editorial propia

Consulta y verificación de datos: fecha real de la última revisión.

Es especialmente importante separar los hechos bibliográficos de las interpretaciones editoriales.

Herramientas:

Extruct para extraer y comprobar metadatos estructurados; GEO-bench para reproducir experimentos de visibilidad.

La combinación de referencias y datos verificables está respaldada por el estudio fundacional de GEO de 2024 y por las investigaciones posteriores de 2026. 
collaborate.princeton.edu
+1

Solución 3. Publicar estadísticas literarias originales
P0
Adaptación: 8–14 h · Riesgo: bajo-medio · 0 €

Este es uno de los activos más interesantes que puedes generar a partir de tus datos.

Texto sin formato
/estudios/
/estudios/novela-negra-en-espana-2026/
/estudios/fantasia-y-romantasy-2026/
/estudios/extension-de-las-novelas-por-genero/
/estudios/novedades-editoriales-por-mes/

Datos susceptibles de convertirse en referencias:

Indicador

	

Fuente de cálculo




Número de novedades por género

	

Fecha de publicación




Extensión mediana por género

	

Páginas




Distribución de formatos

	

Ediciones




Evolución mensual de novedades

	

Histórico




Distribución por público

	

Clasificación




Editoriales con más títulos registrados

	

Editorial

Utiliza siempre expresiones como «entre los libros registrados en nuestro catálogo». No extrapoles una muestra propia al conjunto de la industria editorial española.

Para generar los informes:

DuckDB · Datasette.

DuckDB puede analizar los 64 fragmentos JSON y generar los resultados durante el proceso nocturno. No necesitas desplegar un servicio de base de datos.

SQL
SELECT
    genero,
    COUNT(DISTINCT isbn) AS ediciones,
    MEDIAN(paginas) AS mediana_paginas
FROM read_json_auto('catalogo/*.json')
WHERE paginas > 0
GROUP BY genero
ORDER BY ediciones DESC;

La consulta presupone esos nombres de campos y una estructura JSON de registros; habrá que ajustarla al catálogo real.

4. Canal Gemini

Problema: la información bibliográfica puede estar indexada, pero carecer de suficiente contexto semántico para resolver recomendaciones complejas.

Solución 1. Habilitar Google-Extended y comprobar Googlebot

P0 · Adaptación: 1 h · Riesgo: bajo · 0 €

Google diferencia el acceso para su buscador tradicional del uso de contenido para entrenamiento y fundamentación de respuestas en otros productos generativos.

Mantendría accesibles:

Texto sin formato
User-agent: Googlebot
Allow: /

User-agent: Google-Extended
Allow: /

Google-Extended no es un rastreador independiente ni un factor de posicionamiento en Google Search. Su función es diferente.

Documentación oficial de Google-Extended, consultada el 02/12/2026. 
developers.google.com

Solución 2. Enriquecer las entidades bibliográficas

P1 · Adaptación: 8–16 h · Riesgo: medio · 0 €

Separaría las obras de sus ediciones, conservando las relaciones entre:

Obra original y traducciones.

ISBN y edición.

Autor y seudónimos verificados.

Saga y orden de lectura.

Editorial y fecha de publicación.

Identificadores externos comprobados.

Puedes complementar los datos mediante Open Library API y Wikidata Query Service.

Ejemplo de consulta por ISBN:

Bash
curl -G 'https://openlibrary.org/api/books' \
  --data-urlencode 'bibkeys=ISBN:9780140328721' \
  --data-urlencode 'format=json' \
  --data-urlencode 'jscmd=data'

Repositorios y documentación:

Open Library · Pywikibot · Modelo bibliográfico de Wikidata.

Fuentes técnicas consultadas el 02/12/2026. La mejora de desambiguación es razonable; el incremento directo de citas en Gemini no está demostrado. 
Open Library
+2

Solución 3. Generar páginas que combinen varias condiciones de lectura

P0 · Adaptación: 6–12 h · Riesgo: medio · 0 €

Gemini debe poder localizar contenido que responda a consultas más elaboradas que el nombre de un libro.

Ejemplos:

Consulta del lector

	

Página propuesta




Fantasía adulta sin romance

	

/guias/fantasia-adulta-sin-romance/




Novela negra española corta

	

/guias/novela-negra-espanola-corta/




Romantasy sin escenas explícitas

	

/guias/romantasy-sin-sexo-explicito/




Ciencia ficción para principiantes

	

/guias/ciencia-ficcion-para-empezar/




Fantasía autoconclusiva

	

/guias/fantasia-autoconclusiva/




Misterios para adolescentes

	

/guias/misterio-juvenil/

Generaría inicialmente 30–50 páginas que respondan a necesidades claramente diferenciadas, utilizando exclusivamente atributos disponibles o revisados editorialmente.

Implementación: Jinja y scikit-learn.

Respaldo: What Drives AI Citations?, octubre de 2026. 
arxiv.org

5. Canal Microsoft Copilot y Bing

Problema: la incorporación de aproximadamente 900 libros cada noche necesita un mecanismo de descubrimiento incremental. No basta con publicar el HTML.

Este canal merece especial atención porque Microsoft dispone desde 2026 de herramientas específicas para medir las citas generativas.

Solución 1. IndexNow integrado después del despliegue

P0 · Adaptación: 2–4 h · Riesgo: bajo · 0 €

IndexNow permite notificar hasta 10.000 URL por petición. Tu volumen nocturno encaja perfectamente en el protocolo.

El workflow debería ser:

ETL nocturno

Identificar libros modificados

Manifest de cambios

URL nuevas, modificadas y eliminadas

Despliegue confirmado

GitHub Pages / Cloudflare

IndexNow

Una petición por lote

Bing y buscadores participantes

Código para scripts/submit_indexnow.py:

Python
Ejecutar
import os
import json
import urllib.request
from urllib.parse import urlparse
from pathlib import Path


base = os.environ["SITE_URL"].rstrip("/")
key = os.environ["INDEXNOW_KEY"]
host = urlparse(base).netloc


urls = json.loads(
    Path("changed_urls.json").read_text()
)


urls = sorted(set(urls))


for start in range(0, len(urls), 10_000):
    batch = urls[start:start + 10_000]


    assert all(
        urlparse(url).netloc == host
        for url in batch
    )


    payload = {
        "host": host,
        "key": key,
        "keyLocation": f"{base}/{key}.txt",
        "urlList": batch
    }


    request = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json"

El archivo con la clave debe estar publicado previamente. Las URL deben corresponder al dominio canónico y notificarse después de que los cambios sean accesibles.

No ejecutaría este proceso desde la PR ni condicionaría el despliegue a que IndexNow responda correctamente.

Documentación y alternativas:

Protocolo IndexNow · FAQ oficial · GitHub Action indexnowkit.

Microsoft recomienda expresamente IndexNow para mantener actualizada la información disponible en experiencias de búsqueda e IA desde febrero de 2026. 
blogs.bing.com
+3

Solución 2. Sitemaps incrementales y consolidación de dominios

P0 · Adaptación: 3–6 h · Riesgo: bajo · 0 €

Aprovecharía los 64 fragmentos de datos existentes para generar sitemaps independientes si esa división facilita la actualización incremental.

Texto sin formato
/sitemap.xml
/sitemaps/catalogo-00.xml
/sitemaps/catalogo-01.xml
...
/sitemaps/catalogo-63.xml
/sitemaps/guias.xml
/sitemaps/novedades.xml
/sitemaps/estudios.xml

Los valores lastmod deben corresponder a modificaciones reales del contenido, no al momento en que se ejecuta GitHub Actions.

Utilizaría un hash de los campos editoriales y bibliográficos para decidir si una ficha ha cambiado.

También establecería un único dominio canónico, aunque GitHub Pages y Cloudflare sirvan copias de las páginas.

Fuentes:

Microsoft: Keeping Content Discoverable with Sitemaps in AI Powered Search, 31/07/2025.

Microsoft: Does Duplicate Content Hurt SEO and AI Search Visibility?, 19/12/2025.

blogs.bing.com
+1
Solución 3. Bing AI Performance

P0 · Adaptación: 1–2 h · Riesgo: bajo · 0 €

Es probablemente la herramienta gratuita de medición GEO más interesante para tu proyecto.

Acceso: Bing Webmaster Tools.

Microsoft ha incorporado progresivamente:

Fecha

	

Funcionalidad




10/02/2026

	

Citas y páginas citadas en experiencias de IA




16/06/2026

	

Intenciones, temas y cuota de citación




13/10/2026

	

Topics Portfolio y oportunidades temáticas

La última permite detectar consultas donde aparecen otros sitios y todavía no aparece el tuyo, cuando existe suficiente información.

Fuentes oficiales: febrero de 2026 · junio de 2026 · octubre de 2026. 
blogs.bing.com
+2

Importante: Bing es un canal relevante para ChatGPT Search, pero no asumiría que constituye su índice único ni que posicionarse primero en Bing garantiza aparecer citado en ChatGPT.

6. Canal Google AI Overviews y AI Mode

Problema: las fichas individuales pueden responder correctamente a búsquedas bibliográficas, pero no a la intención de descubrir, comparar y seleccionar lecturas.

Solución 1. Respuestas directas y formato pregunta-respuesta

P0 · Adaptación: 3–5 h · Riesgo: bajo · 0 €

Modificaría la plantilla existente antes de crear miles de páginas adicionales.

ANTES — Ficha bibliográfica

Título del libro

Autor

Portada

Descripción general

Datos técnicos

Comprar libro

DESPUÉS — Ficha orientada al lector

Título del libro

¿Para quién está recomendado?

¿Qué tipo de historia cuenta?

¿Qué libros se le parecen?

¿En qué orden debe leerse?

Ediciones y fuentes

No hace falta convertir todas las secciones en preguntas. El objetivo es que cada apartado aporte una respuesta identificable y útil.

Ejemplo de plantilla:

HTML
<section aria-labelledby="lecturas-afines">
  <h2 id="lecturas-afines">
    ¿Qué libros se parecen a {{ libro.titulo }}?
  </h2>

  <ul>
    {% for afin in lecturas_afines %}
    <li>
      <a href="{{ afin.url }}">
        {{ afin.titulo }}
      </a>
      — {{ afin.motivo }}
    </li>
    {% endfor %}
  </ul>
</section>

Fuentes: guía oficial de Google para búsqueda generativa y estudio de Surfer, datos de junio de 2026.

Google no exige una estructura especial para IA ni dividir artificialmente todos los textos en fragmentos pequeños. 
Google for Developers
+1

Solución 2. Schema.org bibliográfico y editorial

P1 · Adaptación: 4–8 h · Riesgo: bajo · 0 €

Utilizaría los siguientes tipos:

Página

	

Schema




Ficha de libro

	

Book




Comparativa

	

ItemList + Article




Estudio estadístico

	

Article + Dataset, si procede




Autor literario

	

Person




Proyecto editorial

	

WebSite




Navegación

	

BreadcrumbList

Ejemplo de generador Python:

Python
Ejecutar
def book_schema(book):
    schema = {
        "@context": "https://schema.org",
        "@type": "Book",
        "@id": book["url"] + "#book",
        "url": book["url"],
        "name": book["titulo"],
        "isbn": book["isbn"],
        "author": {
            "@type": "Person",
            "name": book["autor"]
        }
    }


    fields = {
        "paginas": "numberOfPages",
        "fecha_publicacion": "datePublished",
        "idioma": "inLanguage",
        "genero": "genre"
    }


    for source, target in fields.items():
        if book.get(source):
            schema[target] = book[source]


    return schema

Se debe adaptar la representación de autores múltiples, ediciones y formatos a la estructura real del catálogo.

Fuentes y herramientas:

Schema.org Book · ItemList · Validador · Extruct.

El marcado bibliográfico general no debe confundirse con el programa específico de datos de libros de Google. Tampoco dedicaría recursos a FAQPage buscando resultados enriquecidos para un catálogo literario.

El estudio de Ahrefs del 11/05/2026 no demuestra una mejora importante de citación por incorporar Schema.org. Lo implementaría por su utilidad semántica y bibliográfica, no como atajo GEO. 
Ahrefs
+2

Solución 3. Utilizar el nuevo informe generativo de Search Console

P0 · Adaptación: 1–2 h · Riesgo: bajo · 0 €

Novedad de ayer, 1 de diciembre de 2026: Google ha anunciado la incorporación de clics y CTR medio a sus informes específicos de rendimiento en búsquedas generativas, además de nuevas métricas agrupadas en Insights.

Estos informes comenzaron a desplegarse el 3 de junio y alcanzaron todas las propiedades a finales de agosto, según su documentación.

Acceso: Google Search Console.

Utilizaría estos informes para identificar:

Fichas y guías que obtienen impresiones generativas.

Consultas y grupos temáticos con potencial.

Páginas con visibilidad, pero pocos clics.

Diferencias entre búsqueda tradicional y generativa.

Resultados antes y después de modificar las plantillas.

Fuentes oficiales:

Anuncio del 03/06/2026 · Actualización del 01/12/2026 · Documentación del informe. 
Search Console Help
+2

No necesitas contratar Semrush o Ahrefs para obtener una primera medición real de este canal.

7. Canal llms.txt y contenido legible por máquinas

Problema: existe mucha promoción comercial de llms.txt, pero poca evidencia de que aumente las citas en buscadores generativos.

Google ya ha indicado expresamente que no utiliza este archivo como señal de posicionamiento en su buscador, incluidas sus funciones generativas. 
Google for Developers

Solución 1. Generar un llms.txt editorial reducido

P2 · Adaptación: 30–60 min · Riesgo: bajo · 0 €

Es la opción que elegiría.

No incluiría los 17.300 libros. Incluiría las mejores páginas de navegación, metodología, novedades y estadísticas.

Markdown
# Nombre del proyecto literario

> Catálogo independiente de libros en español.
> Recomendaciones por género, temática, público
> y similitud entre obras.

## Recomendaciones

- [Catálogo de libros](URL_CANONICA/recomendaciones/)
- [Libros parecidos](URL_CANONICA/recomendaciones/parecidos-a/)
- [Guías de lectura](URL_CANONICA/guias/)

## Novedades

- [Novedades editoriales](URL_CANONICA/novedades/)
- [Novela negra](URL_CANONICA/novedades/novela-negra/)
- [Fantasía](URL_CANONICA/novedades/fantasia/)

## Datos y fuentes

- [Metodología](URL_CANONICA/metodologia-de-recomendaciones/)
- [Estadísticas](URL_CANONICA/estudios/)
- [Fuentes](URL_CANONICA/fuentes-bibliograficas/)

Repositorios:

AnswerDotAI/llms-txt · Especificación llmstxt.org.

El coste reducido justifica el experimento, no una expectativa demostrada de posicionamiento.

Solución 2. Generarlo automáticamente a partir del sitemap

P2 · Adaptación: 1–3 h · Riesgo: bajo · 0 €

Repositorio localizado:

TryGeoSuite/llms-txt-generator.

Permite generar el índice desde un sitemap mediante una herramienta CLI y una GitHub Action, sin necesitar llamadas a modelos de IA.

Lo adaptaría para procesar exclusivamente sitemaps editoriales:

Texto sin formato
sitemaps/guias.xml
sitemaps/estudios.xml
sitemaps/novedades.xml

No utilizaría los 64 sitemaps bibliográficos completos como entrada.

Repositorio consultado el 02/12/2026. 
GitHub

Solución 3. Exportación Markdown de los mejores estudios y guías

P3 · Adaptación: 3–6 h · Riesgo: bajo-medio · 0 €

Publicar versiones Markdown de determinados contenidos:

Texto sin formato
/llms.txt
/recursos/guia-novela-negra.md
/recursos/estadisticas-2026.md
/recursos/metodologia.md

Herramientas:

Trafilatura · AnswerDotAI/llm-ctx.

Podría servir para asistentes y clientes capaces de consumir Markdown directamente. Su efecto en el posicionamiento automático no está demostrado.

Descartaría generar un Markdown adicional para cada libro. Duplicaría decenas de miles de archivos justo cuando ya tienes problemas de capacidad y despliegue.

Fuente: Ahrefs, estudio sobre 137.210 dominios, 2026. 
ahrefs.com

8. Canal de rastreadores y robots.txt

Problema: permitir un rastreador mediante robots.txt no garantiza que Cloudflare, el Worker correspondiente o la ruta de despliegue entreguen correctamente el contenido.

Solución 1. Política unificada para buscadores e IAs

P0 · Adaptación: 30–60 min · Riesgo: bajo · 0 €

Generaría un único robots.txt para ambos despliegues.

Texto sin formato
User-agent: *
Allow: /
Disallow: /pagefind/

User-agent: OAI-SearchBot
Allow: /
Disallow: /pagefind/

User-agent: GPTBot
Allow: /
Disallow: /pagefind/

User-agent: ChatGPT-User
Allow: /
Disallow: /pagefind/

User-agent: PerplexityBot
Allow: /
Disallow: /pagefind/

User-agent: Perplexity-User
Allow: /
Disallow: /pagefind/

User-agent: Googlebot
Allow: /
Disallow: /pagefind/

User-agent: Google-Extended
Allow: /

User-agent: bingbot
Allow: /
Disallow: /pagefind/

Sitemap: https://TU-DOMINIO/sitemap.xml

He optado por permitir también los agentes asociados al entrenamiento porque tu objetivo declarado es maximizar la disponibilidad de contenido. Es una decisión independiente de su posible citación en búsquedas.

El bloqueo de /pagefind/ presupone que los fragmentos se sirven bajo esa ruta. Hay que comprobarlo antes de aplicarlo y mantener accesible el contenido HTML.

Agente

	

Prioridad para tu objetivo




OAI-SearchBot

	

Muy alta




Googlebot

	

Muy alta




bingbot

	

Muy alta




PerplexityBot

	

Alta




ChatGPT-User

	

Alta




Perplexity-User

	

Alta




Google-Extended

	

Complementaria




GPTBot

	

Complementaria

Fuentes oficiales, consultadas el 02/12/2026: OpenAI · Google · Perplexity.

Solución 2. Cloudflare AI Crawl Control

P0 · Adaptación: 1–2 h · Riesgo: bajo-medio · 0 €

En el panel de Cloudflare:

Seleccionar el dominio.

Abrir AI Crawl Control.

Revisar los rastreadores bloqueados.

Permitir los agentes de búsqueda correspondientes.

Comprobar solicitudes, respuestas y bloqueos.

Revisaría también la opción de bloqueo general de bots de IA y la configuración de Bot Fight Mode si está activada.

Documentación de Cloudflare AI Crawl Control.

El panel cuenta con funcionalidades disponibles en el plan gratuito. 
Cloudflare AI Crawl Control docs

Solución 3. Test automatizado de accesibilidad GEO

P0 · Adaptación: 2–4 h · Riesgo: bajo · 0 €

Añadiría un test posterior al despliegue sobre una pequeña muestra de URL, en lugar de sumar otro check masivo a los 40 actuales.

Python
Ejecutar
import os
import urllib.request


base = os.environ["SITE_URL"].rstrip("/")


agents = [
    "OAI-SearchBot",
    "Googlebot",
    "bingbot",
    "PerplexityBot",
    "GPTBot"
]


paths = [
    "/",
    "/robots.txt",
    "/sitemap.xml",
    "/recomendaciones/"
]


for agent in agents:
    for path in paths:
        request = urllib.request.Request(
            base + path,
            headers={"User-Agent": agent}
        )


        with urllib.request.urlopen(
            request, timeout=20
        ) as response:
            assert response.status == 200
            assert response.read(1024)
            print(agent, path, response.status)

Complementaría este test con Trafilatura para comprobar que las fichas realmente contienen texto extraíble, y con Playwright Python para detectar páginas intermedias.

Simular un User-Agent únicamente comprueba el comportamiento frente a esa petición; el acceso real de los rastreadores se debe corroborar mediante los registros y estadísticas disponibles en Cloudflare.

9. Canal Reddit, foros y comunidades literarias

Problema: una web puede ser técnicamente impecable y, aun así, carecer de referencias editoriales externas.

Los estudios de 2026 muestran que las comunidades tienen relevancia en las citas generativas, aunque su importancia cambia sustancialmente entre motores y periodos.

Solución 1. Reddit como canal de aportaciones útiles

P1 · Adaptación: 2 h iniciales + 1–2 h semanales · Riesgo: medio · 0 €

Comunidades donde investigar preguntas reales de lectores:

Reddit r/libros · r/suggestmeabook · r/Fantasy.

Publicaría recomendaciones completas y comparativas que tengan valor por sí mismas, identificando tu relación con el proyecto cuando lo menciones.

Ejemplos de contenidos:

Cinco novelas de fantasía para quien se inicia en el género.

Diferencias entre novela negra nórdica y mediterránea.

Cómo empezar a leer una saga extensa.

Datos originales sobre las novedades editoriales españolas.

La finalidad es construir reputación editorial y descubrir preguntas que posteriormente merezcan una guía en tu web.

Fuentes: acuerdo OpenAI-Reddit, 16/05/2024 y Semrush, noviembre de 2026. 
OpenAI
+1

Solución 2. Foros literarios especializados

P1 · Adaptación: 2–4 h iniciales + 1 h semanal · Riesgo: medio · 0 €

Exploraría espacios como Ábrete Libro para localizar intereses y necesidades de lectores.

Crearía un registro editorial de preguntas, sin automatizar la publicación de mensajes:

csv
pregunta,genero,tipo,frecuencia,url_objetivo
"Libros parecidos a Dune",ciencia ficcion,similitud,,
"Fantasia adulta sin romance",fantasia,tematica,,
"Novela negra corta",novela negra,extension,,

Las preguntas recurrentes se convierten en contenidos propios de mayor utilidad que las páginas generadas únicamente a partir de palabras clave.

Fuente de respaldo: Google, guía de optimización generativa, consultada el 02/12/2026.

La contribución específica de este foro a las citas de IA no está verificada.

Solución 3. Conseguir referencias editoriales independientes

P1 · Adaptación: 4–8 h por campaña · Riesgo: medio · 0 €

Publicar estudios propios que puedan utilizar:

Blogs literarios.

Clubes de lectura.

Librerías independientes.

Revistas culturales.

Creadores de contenido sobre libros.

Boletines de novedades editoriales.

Una estadística original bien documentada tiene más posibilidades de convertirse en referencia editorial que una ficha individual de un libro ampliamente conocido.

Para facilitar su reutilización, publicaría un HTML con los resultados, un CSV descargable y la metodología correspondiente.

Implementación: DuckDB · Datasette.

Respaldo experimental: GEO-bench y What Drives AI Citations?, 2026.

10. Canal Wikipedia, Wikidata y conocimiento bibliográfico

Problema: las IAs pueden confundir obras, traducciones, ediciones y autores. Además, una web nueva puede carecer de reconocimiento como entidad independiente.

Solución 1. Incorporar identificadores de Wikidata

P1 · Adaptación: 5–10 h · Riesgo: bajo-medio · 0 €

Enriquecer autores y obras cuando exista una correspondencia inequívoca.

Ejemplo conceptual:

JSON
{
  "isbn": "ISBN_REAL",
  "wikidata_obra": "QID_OBRA_VERIFICADO",
  "wikidata_autor": "QID_AUTOR_VERIFICADO",
  "openlibrary_edition": "ID_EDICION_VERIFICADO",
  "openlibrary_work": "ID_OBRA_VERIFICADO"
}

Utilizar estos identificadores también en sameAs cuando representen exactamente la misma entidad.

Herramientas:

Wikidata Query Service · Pywikibot · WikiProject Books.

El modelo de Wikidata distingue obras y ediciones, lo que resulta especialmente útil para tu catálogo. 
Wikidata

Solución 2. Resolver sagas y órdenes de lectura

P1 · Adaptación: 8–16 h · Riesgo: medio · 0 €

Crearía páginas bibliográficas especializadas con información comprobada.

Texto sin formato
/sagas/
/sagas/{nombre-saga}/
/autores/{nombre-autor}/
/guias/orden-de-lectura/{nombre-saga}/

Incluiría orden de publicación, orden narrativo cuando difiera, obras principales, relatos complementarios y ediciones disponibles.

Son consultas especialmente apropiadas para asistentes generativos porque requieren relacionar varias entidades.

Fuentes técnicas: Open Library API · Wikidata.

Implementación: Jinja.

Solución 3. Convertirse en una fuente bibliográfica reconocida externamente

P2 · Adaptación: 10–20 h iniciales + mantenimiento · Riesgo: medio-alto · 0 €

No crearía una página de Wikipedia sobre la web como maniobra de posicionamiento, ni añadiría enlaces propios indiscriminadamente.

La alternativa útil es desarrollar investigaciones originales que puedan ser citadas de manera independiente por terceros y utilizar Wikipedia y Wikidata como recursos de comprobación bibliográfica.

Wikidata: fuentes · WikiProject Books.

El hecho de que Wikipedia sea una fuente frecuente de las IAs no demuestra que conseguir un enlace desde Wikipedia transfiera automáticamente esa visibilidad.

11. Canal de medición GEO: herramientas gratuitas y repositorios

Problema: sin medición, puedes invertir semanas en modificar miles de páginas y no saber si ha aumentado su aparición en las IAs.

Solución 1. Herramientas oficiales y analítica de referencias

P0 · Adaptación: 2–4 h · Riesgo: bajo · 0 €

Herramienta

	

Qué mide




Bing Webmaster Tools

	

Citas, páginas y temas




Google Search Console

	

Visibilidad y clics generativos




Google Analytics 4

	

Visitas procedentes de asistentes




Cloudflare AI Crawl Control

	

Actividad de rastreadores

ChatGPT añade habitualmente utm_source=chatgpt.com a los enlaces de referencia, según su documentación para editores.

OpenAI Publisher FAQ · Search Console · Bing Webmaster Tools.

Esta combinación proporciona datos reales de plataformas, aunque no cubre todas las menciones sin enlaces.

Solución 2. Instalar un tracker GEO de código abierto

P1 · Adaptación: 3–8 h · Riesgo: medio-alto · Coste condicionado

He localizado estos repositorios:

OneGlanse

ChatGPT, Perplexity, Gemini y Google AI Overviews, entre otros. Trabaja sobre interfaces reales de los productos. Requiere cuentas propias y una clave para el modelo de análisis.

Autohospedado · MIT · Código gratuito; ejecución a coste cero no confirmada

Dmitry-Kov/geo-tracker

Registra menciones, citas y comparativas con otros dominios. Tiene modo manual mediante importación y exportación CSV.

El modo manual es el más interesante para tu presupuesto

geo-aeo-tracker

CLI y servidor MCP para analizar visibilidad y menciones de marca en asistentes.

MIT · Dependencias y coste efectivo de las consultas sin verificar

plutunieer/ai-visibility

Seguimiento de visibilidad mediante GitHub Actions y dashboard estático. Su arquitectura encaja con tu infraestructura.

Las llamadas a proveedores de IA pueden tener coste

awesome-ai-search-visibility

Recopilación de herramientas de código abierto, experimentos e investigaciones sobre GEO.

Directorio para encontrar alternativas nuevas

Repositorios localizados y documentación revisada el 02/12/2026. No he ejecutado sus instalaciones ni confirmado el funcionamiento de todos sus proveedores. 
GitHub
+4

Código abierto no significa consultas gratuitas. Para el requisito de 0 €, seleccionaría el modo manual de GEO Tracker o un desarrollo propio.

Solución 3. Construir un medidor GEO propio en Python

P0 · Adaptación: 4–6 h · Riesgo: bajo · 0 €

Es la opción que más encaja con tu infraestructura.

Tendría un conjunto fijo de consultas, resultados guardados en CSV y un dashboard estático que se regenere semanalmente.

Consultas iniciales:

Consulta

	

Intención




¿Qué libros leer si me gustó El nombre del viento?

	

Similitud




Novedades de novela negra española de 2026

	

Actualidad




Libros de fantasía adulta sin romance

	

Temática




Mejores sagas para empezar a leer fantasía

	

Descubrimiento




Novelas de misterio de menos de 300 páginas

	

Características




Libros de ciencia ficción para principiantes

	

Público




Romantasy autoconclusivo en español

	

Características




Webs para encontrar libros parecidos a otros

	

Recomendación de recursos




Dónde consultar novedades literarias españolas

	

Recomendación de recursos




Qué páginas recomiendan libros por género

	

Recomendación de recursos

Mediría cada consulta en ChatGPT, Gemini, Perplexity, Copilot y Google AI Overviews.

Formato:

csv
fecha,motor,prompt_id,busqueda_activa,mencion,cita,recomienda,url

Script de agregación:

Python
Ejecutar
import csv
from collections import defaultdict


stats = defaultdict(
    lambda: {
        "tests": 0,
        "mentions": 0,
        "citations": 0,
        "recommendations": 0
    }
)


with open("geo_results.csv", encoding="utf-8") as file:
    for row in csv.DictReader(file):
        if row["busqueda_activa"] != "1":
            continue


        engine = stats[row["motor"]]
        engine["tests"] += 1
        engine["mentions"] += int(row["mencion"])
        engine["citations"] += int(row["cita"])
        engine["recommendations"] += int(
            row["recomienda"]
        )


for name, data in stats.items():
    n = data["tests"]


    print(
        name,
        f"Menciones: {data['mentions'] / n:.1%}",
        f"Citas: {data['citations'] / n:.1%}",
        f"Recomendaciones: "
        f"{data['recommendations'] / n:.1%}"
    )

La captura manual evita depender de APIs de pago. La agregación y elaboración de informes sí puede automatizarse.

Fuente científica adicional: Don't Measure Once: Measuring Visibility in AI Search (GEO), publicado el 08/04/2026. 
arXiv

12. Qué páginas crearía primero

No intentaría posicionar únicamente fichas de libros. Crearía cuatro familias editoriales capaces de cubrir las principales intenciones de lectura.

Arquitectura GEO propuesta
Volúmenes iniciales propuestos, no previsiones de resultados.

Empezaría por 110 páginas. No por 10.000.

Los primeros contenidos deberían representar temas que ya están suficientemente cubiertos en tu catálogo, evitando filtros para los que todavía no dispones de datos fiables.

13. Impacto sobre tu infraestructura actual

Con 881 MB desplegados y un crecimiento de 900 libros por noche, añadir nuevas familias de páginas obliga a controlar su tamaño.

Calculadora de tamaño adicional
Estimación del HTML sin comprimir, excluyendo índices de búsqueda e imágenes.
Nuevas páginas
110 — piloto recomendado
500 — ampliación
1.000 — catálogo editorial amplio
10.000 — generación masiva
Tamaño por página

15 KB

5 KB
30 KB
60 KB
Incremento HTML
1,65 MB
Tamaño total estimado
882,65 MB
Margen estimado restante: 117,35 MB.

Para esta estimación he utilizado unidades decimales y no he incluido la ampliación de Pagefind.

La estrategia debe generar únicamente las páginas editoriales afectadas por cambios en los datos. No provocaría una reconstrucción de todo el contenido por actualizar una estadística o añadir una nueva recomendación.

14. Ranking final por impacto y esfuerzo

Las puntuaciones siguientes son una valoración técnica para tu proyecto, no porcentajes de mejora medidos.

Orden

	

Actuación

	

Horas

	

Impacto / 10

	

Prioridad




1

	

Comprobar acceso de rastreadores

	

2–3

	

10

	

P0




2

	

Bing AI Performance

	

1–2

	

9

	

P0




3

	

Informe generativo de Search Console

	

1–2

	

9

	

P0




4

	

IndexNow incremental

	

2–4

	

9

	

P0




5

	

Consolidar URL canónicas

	

3–6

	

9

	

P0




6

	

Mejorar respuestas de las fichas

	

3–5

	

9

	

P0




7

	

Páginas de libros parecidos

	

12–20

	

10

	

P0




8

	

Estadísticas literarias propias

	

8–14

	

9

	

P0




9

	

Medidor GEO independiente

	

4–6

	

8

	

P0




10

	

Guías temáticas combinadas

	

6–12

	

9

	

P0




11

	

Fuentes bibliográficas

	

5–10

	

8

	

P0




12

	

Schema.org

	

4–8

	

6

	

P1




13

	

Identidad y metodología editorial

	

4–8

	

7

	

P1




14

	

Presencia en comunidades

	

Continua

	

7

	

P1




15

	

Identificadores Wikidata

	

5–10

	

5

	

P1




16

	

llms.txt reducido

	

0,5–1

	

2

	

P2




17

	

Markdown adicional masivo

	

3–6 o más

	

1

	

P3

Impacto estimado de las principales actuaciones

Accesibilidad de rastreadores

10

Libros parecidos

10

IndexNow

9

Respuestas directas

9

Estadísticas propias

9

Guías temáticas

9

Medición GEO

8

Comunidades literarias

7

Schema.org

6

Wikidata

5

llms.txt

2

Markdown masivo

1

15. Plan de implantación en cuatro fases

Fase

	

Entregables

	

Esfuerzo




Semana 1

	

Rastreadores, IndexNow, Bing, Search Console, baseline GEO

	

8–14 h




Semana 2

	

Plantilla mejorada, fuentes y primeras comparativas

	

12–20 h




Semana 3

	

Guías temáticas, estadísticas y metodología

	

12–20 h




Semana 4

	

Medición, correcciones y primeras referencias externas

	

4–8 h




Total estimado

	

Primera versión GEO funcional

	

36–62 h

El cálculo presupone reutilización de tus generadores Python actuales, sin una migración tecnológica.

16. Cómo comprobar si GEO está funcionando

No mediría únicamente las visitas desde ChatGPT.

Medición experimental GEO
Consultas diferentes

20

Repeticiones por motor

2

5 plataformas analizadas
200 respuestas por ronda
Citas antes de los cambios
Citas después de los cambios
Tasa inicial
1.0 %
Tasa posterior
4.0 %
Variación: 3.0 puntos porcentuales.
Valores ilustrativos editables. No corresponden a mediciones reales de tu dominio. Se presupone el mismo número de respuestas válidas en ambas rondas.

El experimento debería mantener un grupo de páginas sin cambios y otro mejorado. Repetir las consultas en distintos días, conservar los resultados originales y separar menciones, citas y recomendaciones.

De lo contrario, una subida de visibilidad podría deberse a cambios de los propios motores y no a tus modificaciones.

17. Repositorios que incorporaría al proyecto

Esta sería mi selección definitiva, evitando añadir dependencias innecesarias.

Repositorio

	

Función

	

Decisión




scikit-learn

	

Similitud entre libros

	

Incorporar




DuckDB

	

Estadísticas del catálogo

	

Incorporar




Extruct

	

Contratos de datos estructurados

	

Incorporar




Trafilatura

	

Comprobar extracción de contenido

	

Incorporar




Jinja

	

Plantillas editoriales

	

Reutilizar si ya existe




GEO Tracker

	

Medición manual y CSV

	

Evaluar




OneGlanse

	

Medición mediante interfaces

	

Evaluar




GEO-bench

	

Investigación experimental

	

Consultar




AnswerDotAI/llms-txt

	

Formato llms.txt

	

Opcional




llms-txt-generator

	

Generación automática

	

Opcional




Pywikibot

	

Enriquecimiento bibliográfico

	

Fase posterior




Promptfoo

	

Evaluaciones reproducibles

	

Fase posterior

Conclusión

Tu mayor oportunidad GEO no está en llms.txt, Schema.org ni en publicar más fichas de Amazon. Está en aprovechar el volumen de información bibliográfica que ya tienes para responder preguntas que otras webs no resuelven suficientemente bien.

Si tuviera que concentrar todo el trabajo en tres actuaciones, serían:

Motor de recomendaciones por similitud: convertir el catálogo en respuestas a «qué leer después de X».

Observatorio de novedades literarias: publicar estadísticas originales, actualizadas y citables sobre los libros registrados.

Distribución y medición: IndexNow, Bing AI Performance, Search Console generativo y experimentos controlados con los cinco asistentes.

La combinación permite aspirar a algo más interesante que posicionar fichas individuales: que la web sea reconocida como un recurso especializado para descubrir libros en español.

Alcance de la verificación: he contrastado documentación pública, investigaciones de 2025-2026 y repositorios disponibles. No he modificado ningún servicio ni utilizado la memoria como fuente técnica. No he ejecutado los scripts contra tu infraestructura real, comprobado la indexación efectiva de tu dominio ni instalado los trackers. Las horas, rutas propuestas y puntuaciones son estimaciones de diseño; el incremento de citas deberá validarse con el experimento descrito.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High