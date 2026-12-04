## Prompt

Contexto: web estática en español de recomendaciones de libros (generador Python, 17.291 fichas de libro, 808 páginas de autor, sitemap de 18.656 URL), alojada gratis en Cloudflare. Repo personal público en GitHub (plan Free, 20 jobs simultáneos). Carga nocturna automática (GitHub Actions): API de libros → transformar → PR de datos → CI (~34 workflows, ~75 min) → fusión automática → deploy. Textos de libros y autores los redacta ChatGPT desde un Edge local por CDP en un PC Windows doméstico. Hoy la carga falla o se atasca varias veces por semana (cola de Actions saturada, 429 de servicios, conflictos al avanzar main, un libro defectuoso que tumbaba el lote —ya hay cuarentena por libro—, pestañas del navegador cerradas por otro proceso).

Prioridad del dueño: que "libros recomendados" y "autores" funcionen al 100 % (calidad, SEO, conversión a clic de afiliado) antes que editoriales. Hoy: cada ficha tiene sinopsis, categorías, formatos y precio de Amazon, libros relacionados por categoría; cada autor tiene página con bibliografía del catálogo y texto propio para una parte. Hub /recomendaciones con filtros por categoría, público y fecha.

Cuestiona ambas secciones y da para cada punto 3 soluciones REALES probadas en 2025-2026 (webs de libros que lo hacen bien con URL, repos públicos, documentación de Google), con coste (0 €), riesgo y prueba de 1 día:
1) Relacionados de calidad sin API de pago: embeddings locales (sentence-transformers multilingüe, e5, bge-m3) sobre sinopsis + categorías, co-ocurrencia de autor/saga, y cómo evaluar que los relacionados son buenos sin humanos.
2) Qué debe tener una ficha de libro para posicionar en 2026 frente a Amazon, Goodreads, Casa del Libro y blogs (datos únicos, opiniones, para quién es, qué leer después) sin contenido escalado.
3) Página de autor que posiciona por "[autor] libros" y "por dónde empezar con [autor]": estructura, datos de Wikidata/BNE, orden de lectura, schema.org.
4) Hubs de recomendaciones: listas "mejores X de 2026", "si te gustó Y", novedades del mes generadas con datos propios y actualizadas solas; cómo evitar páginas casi duplicadas por filtros.
5) Medir qué ficha/autor/lista genera clics de afiliado y retroalimentar el orden de los listados.
Prioriza por impacto en tráfico y clics. Responde en español, con enlaces a las fuentes.

## Respuesta de GPT (modo High, búsqueda web)

ChatGPT dijo:
Plan de mejora de libros recomendados y autores — diciembre de 2026

Mi conclusión principal: dejaría de priorizar el crecimiento del número de fichas y empezaría a priorizar la utilidad, la interconexión y la conversión de las 17.291 que ya tienes. Hay suficiente catálogo para construir un sistema de descubrimiento literario considerablemente más sofisticado que un buscador de libros por categorías.

No intentaría competir frontalmente con Amazon en precio, con Goodreads en volumen de opiniones ni con Casa del Libro en capacidad comercial. Competiría en ayudar al lector a decidir qué leer, en qué orden y qué libro elegir según sus gustos.

Las referencias se han consultado el 2 de diciembre de 2026. Distingo entre funcionalidades que existen en webs reales, tecnologías documentadas y propuestas que todavía requieren validación sobre tu catálogo. No atribuyo incrementos de tráfico o ventas que no se hayan demostrado.

0. Orden de prioridades
Impacto potencial estimado para tu proyecto · Escala de 1 a 10, no resultados medidos

Medición de clics de afiliado

SEO

7/10

Clics

10/10

Páginas de autor y orden de lectura

SEO

10/10

Clics

9/10

Relacionados semánticos

SEO

8/10

Clics

9/10

Fichas de libro diferenciadas

SEO

9/10

Clics

9/10

Hubs temáticos y listas

SEO

9/10

Clics

8/10

Páginas de editoriales

SEO

4/10

Clics

3/10

Prioridad

	

Actuación

	

Primera prueba

	

Coste adicional




P0

	

Medición de clics a Amazon

	

1 día

	

0 €




P0

	

Autores: sagas y orden de lectura

	

1 día

	

0 €




P0

	

Motor de relacionados semánticos

	

1 día

	

0 €




P1

	

Fichas con información diferencial

	

1 día

	

0 €




P1

	

Hubs temáticos indexables

	

1 día

	

0 €




P2

	

Ranking basado en comportamiento real

	

Tras recoger datos

	

0 €




P3

	

Editoriales

	

Aplazado

	

0 €

Los costes presuponen el equipo doméstico y los servicios gratuitos que ya utilizas. Las pruebas de un día sirven para verificar funcionamiento y calidad técnica, no para medir resultados SEO definitivos.

1. Relacionados de calidad sin API de pago

P0 — Impacto muy alto.

Relacionar libros únicamente por categoría es insuficiente. Dos novelas de fantasía pueden tener públicos, tonos, estructuras y temáticas completamente distintos.

Separaría las recomendaciones en cuatro módulos: libros parecidos, continuación de la saga, otros libros del autor y alternativas de otros autores.

Solución 1.1. Embeddings semánticos locales

Hay tres modelos que merece la pena comparar.

Multilingual E5 Small

384 dimensiones · Modelo inicial recomendado

Buen candidato para procesar el catálogo con CPU y realizar actualizaciones incrementales.
Modelo y código

Primera opción

Paraphrase Multilingual MiniLM L12 v2

384 dimensiones

Alternativa ligera para establecer una segunda referencia de calidad y rendimiento.
Modelo y código

BGE-M3

1.024 dimensiones · Hasta 8.192 tokens

Modelo más pesado que probaría como candidato de mayor capacidad semántica.
Modelo y código

Comparación del espacio ocupado por los vectores de 17.291 fichas, en float32 y sin contar el modelo ni los índices.

E5 Small

26.6 MB

MiniLM

26.6 MB

BGE-M3

70.8 MB

No necesitas Pinecone, una base de datos vectorial alojada ni una API externa. Para un catálogo de este tamaño, NumPy o FAISS son suficientes como punto de partida.

FAISS sigue manteniéndose activamente: su repositorio recoge la versión 1.16.0 del 9 de noviembre de 2026. Sentence Transformers también registra actualizaciones durante 2026. 
GitHub
+4

Implementación inicial
Bash
pip install sentence-transformers numpy

Archivo propuesto: scripts/build_book_embeddings.py.

Python
Ejecutar
import json
import numpy as np
from sentence_transformers import SentenceTransformer


MODEL = "intfloat/multilingual-e5-small"


with open("books.json", encoding="utf-8") as f:
    books = json.load(f)


model = SentenceTransformer(MODEL, device="cpu")


def text_for_embedding(book):
    categories = ", ".join(book.get("categories", []))


    return (
        "query: "
        f"{book.get('synopsis', '')}. "
        f"Géneros: {categories}. "
        f"Público: {book.get('audience', '')}. "
        f"Temas: {book.get('themes', '')}"
    )


vectors = model.encode(
    [text_for_embedding(b) for b in books],
    batch_size=32,
    normalize_embeddings=True,
    show_progress_bar=True
)


np.save("book_embeddings.npy", vectors)


with open("embedding_ids.json", "w") as f:
    json.dump([b["id"] for b in books], f)

E5 recomienda el prefijo query: para tareas simétricas de similitud semántica. 
intfloat/multilingual-e5-small at main

Para recuperar los candidatos más cercanos:

Python
Ejecutar
def nearest_books(index, vectors, k=50):
    scores = vectors @ vectors[index]
    scores[index] = -np.inf


    candidates = np.argsort(scores)[-k:][::-1]


    return [
        (int(i), float(scores[i]))
        for i in candidates
    ]

Esto calcula candidatos para un libro. Para el catálogo completo, procesaría las consultas por bloques o utilizaría FAISS.

Coste: 0 € adicionales.

Riesgo: medio. Las sinopsis promocionales, incompletas o repetidas pueden distorsionar los resultados.

Prueba de un día: seleccionar 1.000 obras de diez géneros, comparar los tres modelos y registrar tiempo, memoria y métricas de recuperación.

Fuentes: Sentence Transformers — GitHub, FAISS — GitHub, evaluación comparativa de modelos multilingües de LA Referencia, junio de 2026.

El informe de LA Referencia proporciona una evaluación reciente y reproducible de modelos como E5 y BGE-M3, aunque no específicamente sobre recomendaciones de novelas. 
GitHub

Solución 1.2. Motor híbrido: semántica + taxonomía + relaciones

No dejaría que el embedding decida por sí solo.

La mejor arquitectura para tu catálogo sería combinar similitud textual, género, público, temas y relaciones bibliográficas.

Configurador del ranking híbrido
Pesos iniciales ajustables para el experimento. No son valores validados todavía.

Similitud semántica

65%

Temas compartidos

15%

Género y subgénero

10%

Público objetivo

5%

Grafo bibliográfico

5%

Copiar configuración JSON

El grafo bibliográfico incluiría:

Obras del mismo autor.

Obras de la misma saga.

Precuela y continuación.

Autores con obras temáticamente próximas.

Coocurrencia observada entre lecturas o clics, cuando existan datos suficientes.

La pertenencia a una saga no debe confundirse con similitud temática ni la relación entre autores con coocurrencia real de lectores.

Además, aplicaría filtros obligatorios: excluir otras ediciones de la misma obra, incompatibilidades claras de público y duplicados. Limitaría a dos obras por autor en el módulo de libros parecidos.

Referentes reales:

Web

	

Qué replicar




BookBrowse Read-Alikes

	

Similitudes por trama, personajes, ambientación y lenguaje.




LikeReads

	

Combinación de similitud narrativa y relaciones de lectura.




BookWise — GitHub

	

Arquitectura híbrida de similitud y grafos de lectores.

BookBrowse ya documentaba su enfoque de recomendaciones en abril de 2025 y continúa ofreciendo esta funcionalidad en 2026. El repositorio BookWise contiene una implementación pública de un enfoque híbrido. No he ejecutado ese repositorio ni comprobado sus cifras de rendimiento. 
BookBrowse.com
+3

Coste: 0 €.

Riesgo: medio. Exceso de recomendaciones del mismo autor o concentración en los títulos populares.

Prueba de un día: generar ocho recomendaciones para 500 obras y compararlas con las actuales basadas únicamente en categorías.

Solución 1.3. Evaluador automático de recomendaciones

Puedes medir bastante sin pedir a una persona que revise miles de libros. Lo que no puedes certificar automáticamente es el gusto literario subjetivo.

Utilizaría tres fuentes de evaluación: relaciones bibliográficas verificadas, conjuntos de libros similares independientes del algoritmo y métricas de comportamiento real.

Una fuente externa disponible es UCSD Book Graph, que contiene relaciones entre obras, sagas e interacciones históricas de Goodreads. Es un conjunto anterior a 2025, por lo que su cobertura de novedades españolas será limitada. Lo utilizaría para evaluar una muestra, no como motor principal. 
Books

Métrica

	

Objetivo inicial propuesto




Ediciones duplicadas entre relacionados

	

0 %




Enlaces rotos

	

0 %




Incompatibilidad evidente de público

	

0 %




Acierto de la siguiente entrega conocida

	

100 %




NDCG@10 frente al sistema actual

	

+15 % relativo




Recall@10 sobre pares externos conocidos

	

Superior al sistema actual




Obras elegibles con 6 relacionados válidos

	

≥95 %




Concentración por autor en el módulo similar

	

Máximo 2 de 8

El evaluador debe mantener separadas las pruebas de similitud y las de continuación de saga. Si utilizas el género como dato de entrada, comprobar únicamente que coincide el género no demuestra que la recomendación haya mejorado.

Código básico de evaluación:

Python
Ejecutar
from sklearn.metrics import ndcg_score


def evaluate_ranking(relevance, scores):
    return ndcg_score(
        [relevance],
        [scores],
        k=10
    )

Instalación:

Bash
pip install scikit-learn

Sentence Transformers incorpora evaluadores de recuperación con NDCG, MRR, precisión y recall. 
Sentence Transformers documentation

Coste: 0 €.

Riesgo: medio. Un evaluador circular puede aprobar recomendaciones mediocres.

Prueba de un día: cruzar ISBN y obras con referencias externas disponibles, construir casos positivos y negativos, comparar los tres modelos y el sistema actual.

Arquitectura recomendada
Todo se precalcula. La web entrega HTML estático y no ejecuta modelos cuando llega un visitante.

El proceso de embeddings debe quedar fuera del flujo nocturno crítico. Si falla, se conserva el último JSON válido.

2. Qué debe tener una ficha de libro para posicionar en 2026

P0/P1 — Impacto muy alto.

Una ficha con portada, sinopsis, ISBN, precio y enlace a Amazon es fácilmente sustituible por la propia ficha de Amazon.

Tu ventaja debe ser la información que permite decidir antes de comprar.

Solución 2.1. Perfil de lectura de cada obra

Referente: The StoryGraph

Clasifica obras por ritmo, tono, género y características de lectura, además de los datos bibliográficos tradicionales.

Ejemplo de ficha publicada en 2025

The StoryGraph
+1

Incorporaría estos campos a tu JSON, siempre que se puedan fundamentar:

JSON
{
  "perfil_lectura": {
    "publico": "adultos",
    "ritmo": "no_verificado",
    "tono": [],
    "temas": [],
    "tipo_historia": null,
    "complejidad": null,
    "lectura_independiente": null,
    "requiere_lectura_previa": null,
    "advertencias_contenido": [],
    "evidencias": []
  }
}

Cada libro debería responder preguntas como: ¿es autoconclusivo?, ¿para qué tipo de lector está pensado?, ¿necesito leer otro antes?, ¿qué elementos narrativos contiene?, ¿qué alternativa puedo leer después?

No publicaría los atributos desconocidos ni inferiría el ritmo de una novela a partir de una sinopsis insuficiente.

Coste: 0 €.

Riesgo: alto si ChatGPT inventa atributos para completar todos los campos.

Prueba de un día: generar perfiles para 100 fichas existentes, con evidencia por atributo y un test que suprima automáticamente campos no fundamentados.

Solución 2.2. Comparativa de ediciones y datos exclusivos del catálogo

Este es un aspecto donde tu catálogo puede aportar algo que muchas páginas bibliográficas resuelven mal.

Cada obra debe tener una identidad independiente de sus ISBN.

Ejemplo conceptual de ficha
El imperio final

Brandon Sanderson

Fantasía épica · Nacidos de la bruma, 1

Primer volumen de su saga.

Elige tu edición

Tapa blanda

Para lectura habitual

Consultar edición 

Tapa dura

Para conservar o coleccionar

Consultar edición 

Libro electrónico

Para lectura digital

Consultar edición 

Orden de lectura

1. El imperio final

2. El pozo de la ascensión

3. El héroe de las eras

Maqueta de estructura; no representa precios ni disponibilidad comprobados.

Los datos diferenciales que puedes calcular automáticamente incluyen número de ediciones disponibles, diferencias de páginas, formatos, editorial, traducción cuando conste, año original frente a año de edición y alternativas de compra.

Schema.org contempla expresamente las relaciones workExample y exampleOfWork para distinguir una obra de sus ediciones. 
Schema.org Property

Coste: 0 €.

Riesgo: alto si la deduplicación confunde traducciones, versiones abreviadas, recopilaciones o adaptaciones.

Prueba de un día: agrupar 200 obras con múltiples ISBN, generar comparativas y comprobar que las fichas individuales mantienen sus datos correctos.

Fuentes: Schema.org Book, workExample, modelo bibliográfico de Wikidata. Consultadas el 02/12/2026.

No eliminaría ni redirigiría masivamente fichas de ISBN que ya reciben tráfico. Primero estudiaría qué ediciones tienen demanda propia.

Solución 2.3. Recomendaciones explicadas y opiniones reales

Referente: BookBrowse

Combina reseñas, contexto adicional de la obra, fragmentos, guías y recomendaciones relacionadas.

Web y metodología

Su edición del 18 de noviembre de 2026 incluía reseñas y artículos complementarios sobre 16 títulos. 
BookBrowse.com

Añadiría dos mecanismos distintos:

Módulo

	

Generación




Para quién es

	

Datos contrastados




Qué tipo de historia cuenta

	

Datos contrastados




Qué lo diferencia de otros libros

	

Comparación de características




Qué leer después

	

Motor híbrido




Reseña personal

	

Solo cuando exista una lectura real




Opiniones de lectores

	

Aportaciones reales




Valoración de utilidad

	

Votos de visitantes

Evitaría convertir automáticamente 17.291 sinopsis en supuestas reseñas. Es más útil ofrecer una recomendación fundamentada que simular una experiencia de lectura.

Google mantiene documentación específica sobre contenido útil y reseñas de calidad, incluida la aportación de información original y comparaciones que ayuden a tomar decisiones. 
Google for Developers
+2

Coste: 0 €.

Riesgo: alto si se introduce texto repetitivo o valoraciones ficticias.

Prueba de un día: mejorar 100 fichas que ya reciben impresiones en Search Console y comprobar su diferenciación frente a las anteriores.

Fuentes: Google: reseñas de calidad y contenido útil. Documentación vigente consultada el 02/12/2026.

Estructura definitiva de una ficha

Título, autor, portada y saga

Identificación

Para quién es este libro

Decisión

Formatos y enlaces de compra

Conversión

De qué trata, sin spoilers

Información

Temas y perfil de lectura

Diferenciación

Orden de lectura y continuación

SEO + navegación

Libros parecidos y sus motivos

Descubrimiento

Datos bibliográficos y ediciones

Consultas específicas

Opiniones y preguntas reales

Contenido propio

No establecería una longitud mínima de texto para todas las fichas. Un libro infantil ilustrado, un ensayo histórico y el cuarto volumen de una saga necesitan información diferente.

3. Páginas de autor que posicionen

P0 — Probablemente la mayor oportunidad SEO inmediata.

Tienes 808 páginas de autor. En lugar de competir exclusivamente por 17.291 títulos, puedes captar búsquedas que llevan al visitante a varias obras de una misma persona.

Un visitante interesado en un autor puede terminar comprando un libro distinto del que buscaba inicialmente.

Solución 3.1. Convertir las páginas de autor en guías de lectura

Fantastic Fiction

Organiza bibliografías por sagas, próximos lanzamientos, obras independientes y otros datos del autor.

Ejemplo: Brandon Sanderson

Web oficial de Brandon Sanderson

Dedica una página a responder directamente por dónde empezar y qué orden seguir.

Where do I start?

Penguin Libros España

Su artículo sobre el vigésimo aniversario de Elantris, de 2025, aborda también la entrada al universo del Cosmere.

Ejemplo editorial español

Fantastic Fiction
+2

Propuesta de estructura:

Texto sin formato
H1: Brandon Sanderson: libros y orden de lectura

    Quién es Brandon Sanderson
    Por dónde empezar a leer a Brandon Sanderson
    Libros de Brandon Sanderson en orden
        Nacidos de la bruma
        El Archivo de las Tormentas
        Otras sagas
        Novelas independientes
    Últimos libros y próximos lanzamientos
    Bibliografía cronológica
    Autores parecidos a Brandon Sanderson

Tres puntos de entrada por autor como máximo, explicando por qué son adecuados para lectores distintos.

La biografía debe ser breve. El orden de lectura, las sagas y las recomendaciones iniciales deben ocupar la parte más visible.

Coste: 0 €.

Riesgo: medio. Confundir orden cronológico interno, orden de publicación y orden recomendado.

Prueba de un día: transformar 30 páginas de autores con sagas. Verificar todas las referencias bibliográficas y los enlaces internos.

Solución 3.2. Identidad de autores con Wikidata, BNE y VIAF

No usaría ChatGPT para generar fechas de nacimiento, nacionalidades, identificadores bibliográficos o seudónimos sin datos contrastados.

Crearía una caché local de autoridades.

Dato

	

Wikidata




Identificador único

	

QID




Fecha de nacimiento

	

P569




Fecha de fallecimiento

	

P570




País de ciudadanía

	

P27




VIAF

	

P214




Identificador BNE

	

P950




Web oficial

	

P856




Seudónimo

	

P742




Género

	

P136

Wikidata ofrece acceso a entidades JSON mediante identificadores persistentes. La BNE dispone también de datos enlazados con un modelo que distingue obras, ediciones y autores. 
Wikidata
+2

Ejemplo reproducible con Python:

Python
Ejecutar
import requests


def search_author(name):
    response = requests.get(
        "https://www.wikidata.org/w/api.php",
        params={
            "action": "wbsearchentities",
            "search": name,
            "language": "es",
            "format": "json",
            "type": "item",
            "limit": 10
        },
        timeout=30
    )
    response.raise_for_status()
    return response.json()["search"]


def fetch_author(qid):
    response = requests.get(
        "https://www.wikidata.org/wiki/"
        f"Special:EntityData/{qid}.json",
        timeout=30
    )
    response.raise_for_status()
    return response.json()["entities"][qid]

No seleccionaría automáticamente el primer resultado. Resolvería coincidencias por nombre, profesión y obras conocidas; los casos ambiguos quedarían pendientes.

Recursos exactos:

Wikidata: acceso a datos.

Datos enlazados de la Biblioteca Nacional.

SPARQL de la BNE.

Ontología bibliográfica de la BNE.

Coste: 0 €.

Riesgo: medio. Homónimos, nombres artísticos y registros incompletos.

Prueba de un día: resolver 100 autores y almacenar sus identificadores. No publicar los casos ambiguos como coincidencias seguras.

Solución 3.3. Grafo de sagas, obras y datos estructurados

Crearía una entidad intermedia entre autor y edición: la obra.

Ejemplo de relación: un autor escribe una saga con varias obras. Una obra puede tener varios ISBN.

El JSON interno debería distinguir:

JSON
{
  "author_id": "autor-slug",
  "series_id": "saga-slug",
  "work_id": "obra-slug",
  "series_position": 1,
  "original_publication_year": null,
  "recommended_reading_position": 1,
  "edition_ids": [],
  "sources": []
}

Para la página pública utilizaría WebPage, Person, Book, ItemList y BreadcrumbList.

Ejemplo simplificado de JSON-LD generado desde el catálogo:

JSON
{
  "@context": "https://schema.org",
  "@type": "WebPage",
  "mainEntity": {
    "@type": "Person",
    "@id": "#autor",
    "name": "NOMBRE_AUTOR",
    "sameAs": [
      "URL_AUTORIDAD_VERIFICADA"
    ]
  },
  "hasPart": {
    "@type": "ItemList",
    "name": "Orden de lectura",
    "itemListElement": [
      {
        "@type": "ListItem",
        "position": 1,
        "item": {
          "@type": "Book",
          "name": "TITULO_OBRA",
          "url": "URL_FICHA",
          "author": {
            "@id": "#autor"
          }
        }
      }
    ]
  }
}

No aplicaría ProfilePage como si los 808 escritores fueran miembros de tu web. La documentación de Google reserva ese resultado para perfiles de personas u organizaciones vinculadas al sitio.

Tampoco asumiría que el marcado Book concede automáticamente acceso a las funciones de compra de libros de Google. Son mecanismos distintos. 
Google for Developers
+2

Coste: 0 €.

Riesgo: bajo para el marcado; medio para la exactitud bibliográfica.

Prueba de un día: generar los datos estructurados para 30 autores y validar las páginas mediante:

Schema Markup Validator · Google Rich Results Test.

El primero comprueba el vocabulario de Schema.org; el segundo, las funciones enriquecidas compatibles con Google.

4. Hubs de recomendaciones automáticos

P1 — Impacto alto en búsquedas genéricas.

Tu hub /recomendaciones debería ser una puerta de entrada a una red de guías literarias, no solo un buscador filtrable.

Solución 4.1. Listas anuales por género

Lectores.app

Selección de 48 libros publicados en español durante 2026, agrupados por género.

Mejores libros de 2026

Publicación: noviembre de 2026.

Vogue España

Agrupa recomendaciones y lanzamientos literarios del año, ordenados por publicación.

Selección de libros de 2026

Consultada el 02/12/2026.
Lectores
+1

Crearía inicialmente entre 10 y 20 hubs anuales, como:

Texto sin formato
/recomendaciones/fantasia/
/recomendaciones/fantasia/2026/
/recomendaciones/romantasy/2026/
/recomendaciones/novela-negra/2026/
/recomendaciones/romantica/2026/
/recomendaciones/ciencia-ficcion/2026/

Cada uno tendría un criterio de selección explícito, entre 12 y 30 obras distintas, motivos individuales, fecha de actualización real y enlaces a autores y fichas.

Si no dispones de valoraciones propias o criterios suficientes para establecer qué libros son mejores, utilizaría títulos como «Libros de fantasía recomendados de 2026» o «Novedades de fantasía de 2026». No inventaría un ranking de calidad.

Coste: 0 €.

Riesgo: medio. Listas anuales dominadas por reediciones de libros antiguos.

Prueba de un día: generar diez hubs piloto, diferenciando fecha de primera publicación en español, fecha original y fecha de cada edición.

Solución 4.2. Hubs «Si te gustó X»

Es una aplicación directa del motor semántico del apartado 1.

BookBrowse ya ofrece este tipo de descubrimiento para miles de libros y autores. En abril de 2025 publicó una explicación de su enfoque, que continúa activo en diciembre de 2026. 
BookBrowse.com
+1

BookBrowse Read-Alikes

Libros parecidos a Dune
Ejemplo de hub editorial

Fundación

Isaac Asimov

Imperios, política galáctica y planificación histórica.

Hyperion

Dan Simmons

Civilizaciones interestelares, religión y conflictos a gran escala.

La mano izquierda de la oscuridad

Ursula K. Le Guin

Antropología, sistemas sociales y política en otros mundos.

Ejemplo conceptual de presentación, no resultado calculado del catálogo.

Cada recomendación debería explicar una semejanza concreta y una diferencia relevante. No basta con afirmar que ambos libros son ciencia ficción.

Empezaría por 50 títulos con demanda demostrada en Search Console. No generaría automáticamente 17.291 páginas adicionales de «libros parecidos a».

Coste: 0 €.

Riesgo: alto si estos hubs reproducen exactamente los mismos relacionados que la ficha original.

Prueba de un día: generar 20 hubs a partir de obras con demanda y comprobar que contienen una selección y explicación sustancialmente diferentes.

Solución 4.3. Novedades mensuales y calendario editorial

Lecturalia

Ordena novedades según las fechas conocidas de publicación, incluyendo lanzamientos futuros.

Novedades editoriales

BookBrowse

Calendario mensual con títulos, editoriales y fechas de publicación.

Novedades de diciembre de 2026

Lecturalia
+1

Separaría tres conceptos que suelen mezclarse en catálogos automáticos.

Sección

	

Criterio




Novedades editoriales

	

Fecha real de publicación




Próximos lanzamientos

	

Fecha futura confirmada




Añadidos al catálogo

	

Fecha de incorporación a tu web

URLs:

Texto sin formato
/recomendaciones/novedades/
/recomendaciones/novedades/2026/12/
/recomendaciones/novedades/2026/11/
/recomendaciones/proximos-lanzamientos/

El generador puede actualizar estas páginas leyendo el catálogo local, sin acceder a ChatGPT ni depender de nuevas consultas externas.

Python
Ejecutar
from datetime import date


def releases_in_month(books, year, month):
    results = []


    for book in books:
        raw = book.get("publication_date")


        if not raw:
            continue


        try:
            published = date.fromisoformat(raw)
        except ValueError:
            continue


        if (published.year, published.month) == (year, month):
            results.append(book)


    return sorted(
        results,
        key=lambda b: b["publication_date"],
        reverse=True
    )

La función debe recibir ediciones españolas pertinentes y pasar después por un agrupador de obras. Las fechas incompletas necesitan tratamiento aparte.

Coste: 0 €.

Riesgo: medio. Fechas de publicación importadas erróneamente o reediciones presentadas como primeras publicaciones.

Prueba de un día: generar los últimos seis meses y comprobar duplicados, fechas y enlaces.

Cómo evitar miles de páginas casi duplicadas

La distinción fundamental es entre hubs editoriales y combinaciones de filtros.

Tipo de URL

	

Indexable




/recomendaciones/

	

Sí




/recomendaciones/fantasia/

	

Sí




/recomendaciones/fantasia/2026/

	

Sí, si aporta valor




/recomendaciones/novedades/2026/12/

	

Sí




/recomendaciones/libros-parecidos-a/dune/

	

Sí, si aporta valor




/recomendaciones/#genero=fantasia

	

Sin URL indexable independiente




Combinaciones arbitrarias de filtros

	

No




Ordenaciones por precio

	

No




Resultados vacíos

	

No




Paginación necesaria para descubrir fichas

	

Rastreable

Google actualizó su documentación sobre navegación por facetas durante 2025-2026. También mantiene instrucciones específicas para paginación con URLs diferenciadas y enlaces rastreables. 
Google for Developers
+1

Implementaría una lista explícita de hubs autorizados:

YAML
indexable_hubs:
  - slug: fantasia
    genre: fantasia
    min_works: 20

  - slug: romantasy/2026
    genre: romantasy
    year: 2026
    min_works: 12

  - slug: novela-negra/2026
    genre: novela-negra
    year: 2026
    min_works: 12

quality_gates:
  max_near_duplicate_overlap: 0.80
  require_unique_selection_reason: true
  require_valid_internal_links: true
  require_distinct_works: true

El 80 % de coincidencia es un umbral experimental propio, no una cifra recomendada por Google. Compararía también la intención de cada página: dos listas pueden compartir libros y seguir siendo útiles si responden preguntas diferentes.

Fuentes: Google: navegación por facetas y Google: paginación. Consultadas el 02/12/2026.

5. Medir clics de afiliado y retroalimentar el catálogo

P0 — Lo implementaría antes que las demás mejoras.

Actualmente, sin atribución por página, posición, formato y módulo, es difícil saber qué cambios generan dinero y cuáles simplemente aumentan el tráfico.

Solución 5.1. Google Analytics 4 con eventos personalizados

GA4 permite detectar clics salientes automáticamente, pero añadiría un evento propio para identificar exactamente qué elemento ha generado cada clic. 
Analytics Help

Datos del evento:

Campo

	

Ejemplo




event_name

	

affiliate_click




page_type

	

author




page_id

	

brandon-sanderson




work_id

	

el-imperio-final




isbn

	

ISBN de la edición




module

	

por_donde_empezar




position

	

1




format

	

paperback




merchant

	

amazon

El visitante debe poder seguir utilizando el enlace aunque Analytics falle.

JavaScript
document.addEventListener("click", event => {
  const link = event.target.closest("a[data-affiliate]");

  if (!link || typeof window.gtag !== "function") {
    return;
  }

  window.gtag("event", "affiliate_click", {
    page_type: document.body.dataset.pageType,
    page_id: document.body.dataset.pageId,
    work_id: link.dataset.workId,
    isbn: link.dataset.isbn,
    module: link.dataset.module,
    position: Number(link.dataset.position || 0),
    book_format: link.dataset.format,
    merchant: "amazon"
  });
});

Pasos:

Activar GA4 y la medición de clics salientes.

Incorporar los atributos data-* al generador.

Registrar como dimensiones personalizadas las de baja cardinalidad: tipo de página, módulo y formato.

Consultar los identificadores individuales mediante exportación de eventos o informes adecuados.

Marcar affiliate_click como evento clave si interesa utilizarlo como objetivo.

Comprobar los eventos mediante DebugView.

No sumaría los clics salientes automáticos y los eventos affiliate_click: representan potencialmente la misma interacción.

Coste: 0 €.

Riesgo: bajo. Bloqueadores y pérdidas de atribución.

Prueba de un día: simular 30 clics en fichas, autores, relacionados y hubs y comprobar sus parámetros.

Fuentes: GA4: clics salientes, DebugView y Analytics Data API. Vigentes a 02/12/2026.

Solución 5.2. Cloudflare Workers + D1

Es la alternativa que utilizaría para tener una fuente de métricas propia e independiente de Google Analytics.

La documentación de D1 actualizada el 30 de octubre de 2026 indica 100.000 filas escritas gratuitamente al día. Para un volumen moderado de clics, es una opción viable. 
Cloudflare D1 docs

Crear la base de datos:

Bash
npx wrangler d1 create affiliate-analytics

Tabla inicial:

SQL
CREATE TABLE affiliate_events (
    id INTEGER PRIMARY KEY,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    event_type TEXT NOT NULL,
    page_id TEXT NOT NULL,
    page_type TEXT NOT NULL,
    work_id TEXT,
    module TEXT,
    position INTEGER
);

CREATE INDEX idx_events_date
ON affiliate_events(created_at);

Desde el navegador se enviaría el evento a un Worker, manteniendo el enlace directo a Amazon:

JavaScript
const payload = {
  event_type: "affiliate_click",
  page_id: document.body.dataset.pageId,
  page_type: document.body.dataset.pageType,
  work_id: link.dataset.workId,
  module: link.dataset.module,
  position: Number(link.dataset.position || 0)
};

navigator.sendBeacon(
  "/api/affiliate-event",
  JSON.stringify(payload)
);

El Worker almacenaría los eventos mediante consultas preparadas. El endpoint de medición sería independiente del alojamiento de las páginas.

Añadiría impresiones de página y exposición de recomendaciones, agregadas por lote cuando sea posible. Sin denominador, solo puedes saber qué libros reciben más clics, no cuáles convierten mejor.

Coste: 0 € dentro del volumen gratuito.

Riesgo: medio. Eventos duplicados, bots, consumo de escrituras y divergencias con las cifras de Amazon.

Prueba de un día: crear una base de prueba, generar 1.000 eventos sintéticos y contrastar los resultados SQL.

Fuentes: Cloudflare D1: precios, actualizada el 30/10/2026; límites de D1, actualizada el 30/11/2026.

Solución 5.3. Unir Search Console y conversiones para ordenar mejor

Combinaría tres conjuntos de datos:

Search Console: impresiones y clics procedentes de Google.

GA4 o D1: visitas, exposición de elementos y clics de afiliación.

Amazon: resultados comerciales agregados que permita desglosar el informe disponible.

La API de Search Console permite extraer rendimiento por página, consulta, país y dispositivo. La Analytics Data API permite automatizar informes de eventos. GA4 también puede exportar a BigQuery Sandbox gratuitamente. 
Google for Developers
+2

El resultado debería ser un informe diario parecido al siguiente.

Cuadro de mando de afiliación
Datos simulados
Visitas
5.450
Clics de afiliación
372
Clics por 100 visitas
6,83
Sección con mayor tasa
Autores
Clics de afiliación por cada 100 visitas

Autores

9.6

Libros

6.4

Listas temáticas

5.7

Novedades

4.2

Editoriales

1.8

No utilizaría el CTR bruto para reordenar recomendaciones. Un libro con dos clics y dos impresiones no debería superar automáticamente a otro con cien clics y mil impresiones.

Aplicaría suavizado bayesiano y limitaría el peso comercial en las recomendaciones.

Simulador de CTR suavizado
Impresiones del libro
Clics de afiliación
CTR de referencia del módulo

5%

CTR bruto
12.00%
CTR suavizado
8.50%
Ejemplo con una referencia equivalente a 100 impresiones previas.

Fórmula inicial:

Python
Ejecutar
def smoothed_ctr(clicks, impressions, prior=0.05):
    return (clicks + 100 * prior) / (impressions + 100)

Para comparar recomendaciones utilizaría impresiones y clics atribuibles al mismo elemento, corrigiendo en lo posible las diferencias de posición.

Una vez normalizada la señal de comportamiento:

Python
Ejecutar
final_score = (
    0.80 * relevance_score
    + 0.15 * behavior_score
    + 0.05 * freshness_score
)

La relevancia debe continuar siendo el criterio dominante. De lo contrario, acabarías recomendando siempre los libros más populares.

Coste: 0 €.

Riesgo: medio. Sesgo de posición, muestras pequeñas y confundir clics de afiliación con compras efectivas.

Prueba de un día: generar el informe con datos sintéticos o datos históricos disponibles. La validación comercial real necesitará acumular tráfico.

6. Qué desarrollaría en GitHub

Crearía estos componentes dentro del generador Python existente, adaptando las rutas a la estructura real del repositorio.

Texto sin formato
scripts/
    build_work_registry.py
    build_author_entities.py
    build_series_graph.py
    build_book_embeddings.py
    build_related_books.py
    evaluate_recommendations.py
    build_recommendation_hubs.py
    validate_content_quality.py
    fetch_search_console.py
    fetch_affiliate_metrics.py
    build_performance_report.py

data/
    works.json
    authors_authorities.json
    series.json
    related_books.json
    recommendation_hubs.yaml
    ranking_metrics.json

tests/
    test_work_deduplication.py
    test_author_identity.py
    test_series_order.py
    test_related_books.py
    test_hubs_uniqueness.py
    test_affiliate_tracking.py
    test_structured_data.py
    test_content_quality.py
Integración sin empeorar la carga nocturna
La generación de la web continúa aunque falle el enriquecimiento de autores, embeddings o métricas.

Con los problemas de fiabilidad que describes, no crearía once workflows nuevos para once scripts.

Agruparía las mejoras en dos flujos independientes: enriquecimiento del catálogo y análisis del rendimiento. El generador principal consumiría sus últimos resultados válidos.

Reglas técnicas del diseño:

Embeddings incrementales mediante hash de contenido.

Wikidata y BNE con caché persistente.

Recalcular únicamente relaciones afectadas cuando sea viable, con reconstrucción periódica completa.

Ninguna dependencia obligatoria de ChatGPT, Edge o CDP para generar relacionados.

No sustituir artefactos válidos por archivos vacíos o incompletos.

Mantener la cuarentena por libro.

Publicar cambios agrupados, evitando una nueva PR por cada autor o cada lista.

7. Plan de ejecución en diez jornadas
Checklist de implementación
0/10 completados

Día 1 · Medición GA4 y eventos

P0

Día 2 · Identidad de obras e ISBN

P0

Día 3 · Embeddings E5 y caché

P0

Día 4 · Ranking híbrido y evaluación

P0

Día 5 · Orden de lectura y sagas

P0

Día 6 · Wikidata y BNE

P1

Día 7 · Nueva plantilla de autores

P0

Día 8 · Nueva plantilla de libros

P1

Día 9 · Hubs anuales y mensuales

P1

Día 10 · Informe y ranking por rendimiento

P1
Copiar checklist

Son jornadas de implementación y experimentación inicial, no una estimación garantizada de despliegue completo.

8. Indicadores para saber si realmente funciona

Indicador

	

Frecuencia

	

Prioridad




Clics de afiliación por 100 visitas

	

Diaria

	

P0




Clics de Google por tipo de página

	

Semanal

	

P0




Rendimiento de autores

	

Semanal

	

P0




Éxito y duración de carga nocturna

	

Diaria

	

P0




URLs indexadas por sección

	

Semanal

	

P0




Errores de orden de sagas

	

Cada build

	

P0




Calidad de relacionados

	

Cada actualización

	

P0




Clics por módulo de recomendación

	

Semanal

	

P1




Hubs con tráfico orgánico

	

Mensual

	

P1




Obras duplicadas

	

Cada build

	

P0




Ingresos por 1.000 visitas

	

Mensual

	

P0

Para valorar las modificaciones SEO utilizaría grupos comparables de páginas modificadas y sin modificar, con ventanas de 28 y 56 días. No atribuiría una subida de tráfico a una mejora basándome únicamente en lo ocurrido el día siguiente.

9. Qué está verificado y qué falta comprobar

Las webs, repositorios, modelos y documentación enlazados se han localizado y contrastado mediante búsqueda actual. Hay ejemplos operativos de 2025 y 2026, además de tecnologías anteriores que continúan vigentes.

No he realizado una auditoría directa del código de tu repositorio en esta respuesta, ejecutado los modelos sobre tus 17.291 fichas ni comprobado la implementación actual de Analytics. Por tanto, los scripts requieren adaptación a tu esquema real, y sus tiempos de ejecución, pesos, umbrales y mejoras de tráfico están pendientes de validación. Tampoco existen datos públicos suficientes para atribuir un aumento concreto de ventas a cada práctica observada en las webs competidoras.

10. Mi recomendación final

La dirección que seguiría para davidportodiaz.com sería transformar el catálogo en un motor de descubrimiento literario en español, con estas cinco ventajas:

Competidor

	

Su fortaleza

	

Tu oportunidad




Amazon

	

Compra y disponibilidad

	

Ayudar a elegir antes de comprar




Goodreads

	

Comunidad y opiniones

	

Guías precisas en español




Casa del Libro

	

Catálogo comercial

	

Comparación de obras y ediciones




Blogs literarios

	

Selecciones editoriales

	

Cobertura y actualización automática




Fantastic Fiction

	

Bibliografías y sagas

	

Orden de lectura con ediciones españolas




The StoryGraph

	

Perfil de lectura

	

Descubrimiento público y navegación SEO

Aplazaría las editoriales. Reduciría temporalmente el esfuerzo dedicado a ampliar el catálogo y lo invertiría en mejorar las fichas existentes.

Sobre todo, eliminaría la dependencia de ChatGPT para aquellas tareas que pueden resolverse mediante datos, código, grafos y modelos locales. Reservaría la generación de texto para las aportaciones que realmente necesitan redacción.

El salto cualitativo no consiste en pasar de 17.291 a 30.000 fichas. Consiste en conseguir que cada una de las 17.291 conduzca al lector hacia una decisión de lectura o de compra mejor fundamentada.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High
