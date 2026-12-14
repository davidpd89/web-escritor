# Ronda GPT 4 (ficha-libro), 14/12/2026 · ChatGPT Instant, puerto 9263

## Pregunta
Soy el desarrollador de un sitio estatico en espanol (afiliado Amazon) con 25.000 fichas de libro. Quiero criticar y mejorar la FICHA DE LIBRO (diseno + UX + SEO) antes de implementar. Estado REAL de una ficha en produccion (https://davidportodiaz.com/recomendaciones/libros/<slug>-<isbn13>/):
- <title>: "Sangre roja y poder azul · Antonio Liz Vazquez" (sin nombre del sitio). meta description: "Sangre roja y poder azul: (El reinado de Alfonso XIII, 1902-1931), de Antonio Liz Vazquez: tapa blanda, 280 paginas. Antes de elegirlo: para quien es." canonical correcto, og:type=book, og:image alojada en otro dominio (github.io), un solo h1 (titulo completo con subtitulo "Titulo: (Subtitulo)").
- Orden en pantalla: migas > portada (enlace a Amazon) > eyebrow fecha > h1 > autor (p) > linea "Editorial · N paginas" (texto plano, sin enlace aunque exista pagina de editorial) > enlace "Mas del autor" (va a /autores/#q=Nombre, una busqueda con hash, no a pagina de autor) > valoraciones > seccion "Formatos y precios en Amazon" con 4 formatos (los que no tienen precio dicen "Buscar") > bloque "Antes de elegir este libro" (Para quien es / Que formato elegir / Con que otros libros compararlo: texto generado, con enlaces a 2 libros) > "Sinopsis de la editorial" (cuando no hay sinopsis real repite plantilla: titulo, autor, edicion, paginas, genero) > etiquetas de genero (enlaces) > details "Mas datos de la edicion" (edicion, ISBN, idioma) > details metodologia/afiliacion > panel de Telegram/Discord > carrusel "Tambien te puede interesar".
- JSON-LD: Book (name, alternateName, description, author Person, image, bookEdition, publisher Organization con url a pagina de editorial solo si existe, inLanguage, numberOfPages, bookFormat, genre, keywords, sameAs a Amazon, isbn, datePublished, isPartOf BookSeries si hay saga, offers Offer con price/priceCurrency/url/seller) + WebPage + BreadcrumbList. No hay AggregateRating (no tenemos reseñas propias), no hay availability/itemCondition en Offer, ni priceValidUntil.
- Problema detectado: algunos titulos traen un espacio antes de ":" ("A bordo de si misma :los relatos...") y titulos con la editorial entre parentesis "(INCIPIT EDITORES)" en alt/aria/alternateName.
- Movil 390 px: portada a 32vw junto al texto; hay huecos.
Pide: (1) critica concreta ordenada por impacto en SEO y conversion, citando documentacion oficial (Google Search Central: Product/Book/Offer structured data, merchant listings, rich results requirements; schema.org/Book y Offer) y 3-4 paginas/repos de referencia reales (Goodreads, Casa del Libro, Penguin Libros, Open Library, bookshop.org, Fantastic Fiction) con lo que hacen mejor; (2) que propiedades de Offer son recomendadas (availability, priceValidUntil, itemCondition) para un enlace de afiliado que NO vende directamente, y si conviene marcar Book+Offer o solo Book sin Offer para no incumplir las directrices de Google; (3) jerarquia visual titulo>autor>tipo y contraste, WCAG 2.2 AA; (4) normalizacion de titulos (espacio antes de ':' y similares); (5) enlaces internos autor/editorial/saga y como evitar la busqueda con hash; (6) lista de cambios concretos priorizados, grandes y faciles primero. Responde en espanol, conciso.

## Respuesta (sin editar; la verificación está en el informe final)
ChatGPT dijo:
Auditoría de la ficha de libro: SEO, UX y conversión
Con 25.000 fichas, priorizaría los cambios transversales de plantilla, la calidad de los datos y el enlazado interno antes que añadir nuevos módulos o propiedades de datos estructurados.
La estructura actual tiene una buena base: canonical, H1 único, datos bibliográficos, migas de pan, recomendaciones relacionadas y contenido orientado a resolver dudas de compra. Sin embargo, detecto cinco problemas principales:
Desaprovechamiento del enlazado interno de autores y editoriales.
Exceso de opciones de compra sin precio confirmado.
Sinopsis de relleno que no aportan información.
Jerarquía visual y comercial mejorable.
Normalización insuficiente de los datos bibliográficos de origen.
1. Crítica ordenada por impacto
Prioridad
	
Problema
	
Solución
	
Impacto esperado
P0
	
Autor sin enlace directo
	
Convertir el nombre en enlace a su ficha
	
SEO alto
P0
	
Editorial en texto plano
	
Enlazar a su página cuando exista
	
SEO alto
P0
	
Sinopsis de relleno
	
Eliminar el bloque cuando no haya sinopsis real
	
Calidad alta
P0
	
Cuatro formatos sin precio necesariamente disponible
	
Destacar la edición correspondiente al ISBN
	
Conversión alta
P0
	
Títulos contaminados
	
Normalización centralizada antes de generar HTML
	
SEO y calidad altos
P1
	
Jerarquía visual dispersa
	
Compactar cabecera y adelantar CTA
	
Conversión alta
P1
	
Metadescripción mecánica
	
Generarla según los datos disponibles
	
CTR potencial
P1
	
Ofertas sin datos completos
	
Validación condicional del JSON-LD
	
SEO técnico
P1
	
Recomendaciones en carrusel
	
Mostrar libros relacionados en cuadrícula
	
Navegación interna
P2
	
Imagen en dominio externo
	
Unificar dominio si resulta viable
	
Rendimiento y control
P2
	
Telegram y Discord
	
Desplazar al final
	
Menos distracciones
Los impactos son estimaciones cualitativas, no incrementos de tráfico o ventas demostrados.
2. Book, Product y Offer: qué marcado utilizar
Aquí hay una distinción importante: un catálogo de afiliación no es una tienda electrónica, pero sí puede describir productos y ofertas de terceros.
Google diferencia dos experiencias:
Marcado
	
Aplicable a tu web
Book
	
Sí
Book + Offer
	
Sí, con ofertas reales
Product para product snippets
	
Potencialmente sí
Product para merchant listings
	
No, al no vender directamente
AggregateRating
	
No con los datos actuales
Google especifica que las fichas de comerciantes requieren que el usuario pueda comprar en el propio sitio, no simplemente acceder a otra tienda. Los fragmentos de producto tienen requisitos diferentes. 
Google for Developers
+1
Propiedades de Offer
Propiedad
	
Decisión
price
	
Incluir si está confirmado
priceCurrency
	
Incluir siempre: EUR
url
	
URL de la oferta concreta
seller
	
Vendedor real, no tu web
availability
	
Incluir únicamente si se conoce
itemCondition
	
Incluir si está confirmada
priceValidUntil
	
Solo si existe fecha real de caducidad
shippingDetails
	
Omitir
hasMerchantReturnPolicy
	
Omitir
No deduzcas InStock de la existencia de un precio. Tampoco inventes una fecha de caducidad a 24 horas, siete días o un mes. La fecha de actualización de tus datos no equivale a la vigencia de la oferta. 
Google for Developers
+1
Estrategia que implementaría
Todas las fichas: Book + WebPage + BreadcrumbList.
Fichas con oferta exacta y precio actualizado: añadir Offer y considerar el tipo combinado ["Book", "Product"] para optar a fragmentos de producto.
Fichas sin precio confirmado: únicamente Book, sin Offer.
Ejemplo de marcado para una edición con precio confirmado (datos ilustrativos):
JSON
{
  "@context": "https://schema.org",
  "@type": ["Book", "Product"],
  "name": "Título del libro",
  "isbn": "ISBN-13",
  "offers": {
    "@type": "Offer",
    "price": 19.95,
    "priceCurrency": "EUR",
    "url": "https://www.amazon.es/dp/ASIN",
    "seller": {
      "@type": "Organization",
      "name": "Amazon.es"
    },
    "itemCondition": "https://schema.org/NewCondition"
  }
}
Cada ISBN identifica una edición. No agrupes bajo el ISBN de tapa blanda las ofertas de Kindle, audiolibro o tapa dura correspondientes a otras ediciones.
Fuentes oficiales consultadas el 14/12/2026:
Google: Product snippets · Google: Merchant listings · Schema.org: Offer.
Importante: el marcado Book es válido semánticamente, pero no activa por sí solo un resultado enriquecido de libros. Google Book Actions funciona mediante un sistema específico de feeds y proveedores. No dedicaría recursos a implementarlo ahora.
También sustituiría sameAs hacia Amazon por identificadores bibliográficos equivalentes cuando estén disponibles. La URL comercial ya tiene su lugar en Offer.url.
Google: Book Actions · Schema.org: Book. Consultados el 14/12/2026.
3. Rediseño visual de la ficha
La ficha debe responder en pocos segundos a cuatro preguntas: qué libro es, quién lo escribe, qué edición estoy viendo y dónde puedo comprarlo.
Esta sería mi propuesta para móvil de 390 px, utilizando los datos del ejemplo y sin inventar precios.
Inicio › Libros › Historia
NOVEDAD · 14 DIC 2026
Sangre roja y poder azul
El reinado de Alfonso XIII, 1902–1931
Antonio Liz Vázquez
Tapa blanda · 280 páginas
Cyan Proyectos Editoriales
Consultar precio en Amazon
Enlace de afiliado · Tapa blanda
Otros formatos
Antes de elegir este libro
¿Para quién es?
Orientación sobre el público y el contenido del libro.
¿Con qué otros libros compararlo?
Lecturas afines con diferencias concretas.
Sinopsis de la editorial
Solo cuando exista una sinopsis auténtica.
Historia
Historia de España
Datos de la edición
Libros relacionados
Libro relacionado 1
Libro relacionado 2
Libro relacionado 3
Maqueta conceptual. No representa una captura de producción ni precios comprobados.
Jerarquía tipográfica y WCAG 2.2 AA
Elemento
	
Escritorio
	
Móvil
H1
	
32–36 px
	
23–26 px
Subtítulo
	
20 px
	
16 px
Autor
	
18–20 px
	
16–18 px
Formato y editorial
	
15–16 px
	
14–15 px
Texto editorial
	
17 px
	
16 px
H2
	
24 px
	
21 px
CTA
	
16 px
	
16 px
Son tamaños recomendados de diseño, no mínimos exigidos por WCAG.
En fondo blanco utilizaría:
Título
#172033
16,3:1
Texto principal
#334155
10,4:1
Metadatos
#64748B
4,8:1
Enlaces
#1D4ED8
6,7:1
WCAG 2.2 AA establece contraste mínimo de 4,5:1 para texto normal, 3:1 para texto grande y determinados elementos de interfaz, objetivos táctiles de 24 × 24 CSS px como mínimo con excepciones, y adaptación a 320 CSS px sin desplazamiento horizontal indebido.
Para el CTA utilizaría 48 px de altura y para los enlaces de navegación, áreas táctiles de 44 px cuando sea posible.
Fuente: W3C — WCAG 2.2, recomendación del 12/12/2024, consultada el 14/12/2026. 
W3C
Eliminar los huecos en móvil
El CTA debe ocupar ambas columnas, no quedar debajo del texto junto a la portada.
CSS
.book-hero {
  display: grid;
  grid-template-columns: minmax(0, 112px) minmax(0, 1fr);
  gap: 12px 16px;
  align-items: start;
}
.book-cover {
  width: 100%;
  height: auto;
  display: block;
}
.book-heading {
  min-width: 0;
  overflow-wrap: anywhere;
}
.book-heading h1 {
  margin: 0;
  font-size: clamp(1.375rem, 5.8vw, 1.625rem);
  line-height: 1.18;
}
.book-buy {
  grid-column: 1 / -1;
}
.book-buy a {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 48px;
}
@media (min-width: 768px) {
  .book-hero {
    grid-template-columns: 220px minmax(0, 1fr);
    gap: 24px;
  }
  .book-buy {
    grid-column: 2;
  }
}
Eliminaría también alturas fijas, márgenes verticales redundantes y justify-content: space-between en la columna de información.
4. Referencias reales: qué copiar de cada competidor
He localizado tres referencias directamente aplicables a tu catálogo, incluida una ficha del mismo libro.
Referencia
	
Qué hace mejor
	
Qué incorporaría
Casa del Libro: Sangre roja, poder azul
	
Estado comercial, formato y lanzamiento diferenciados
	
CTA según disponibilidad y ficha técnica ordenada
Open Library: Pride and Prejudice
	
Separación entre obra y ediciones
	
Agrupación de formatos e ISBN relacionados
Fantastic Fiction: Mistborn
	
Orden de lectura, numeración y recopilatorios
	
Navegación entre volúmenes de una saga
Consultadas el 14/12/2026. 
casadellibro
+2
Tu ventaja competitiva debería ser el bloque «Antes de elegir este libro». Las grandes librerías suelen resolver bien la transacción; tú puedes resolver mejor la decisión de lectura.
Potenciaría especialmente las comparaciones entre libros, el público recomendado y el orden de lectura. Son contenidos que aportan utilidad adicional frente a reproducir información comercial. Google menciona expresamente las comparaciones y la navegación de productos como ejemplos de valor añadido en sitios de afiliación. 
Google for Developers
5. Normalización de títulos y metadatos
La limpieza debe realizarse en Python antes de generar cualquier HTML, no mediante JavaScript después de cargar la página.
Original
	
Normalizado
A bordo de sí misma :los relatos…
	
A bordo de sí misma: los relatos…
Título: (Subtítulo)
	
Título: Subtítulo
Título (INCIPIT EDITORES)
	
Título
Título : Subtítulo
	
Título: Subtítulo
Título (Edición ilustrada)
	
Conservar
Título (Volumen 2)
	
Conservar
No eliminaría todos los paréntesis mediante una expresión regular genérica.
Python
Ejecutar
import re
import unicodedata
def normalize_title(raw, publisher_aliases=()):
    title = unicodedata.normalize("NFC", raw or "")
    title = re.sub(r"\s+", " ", title).strip()
    # Eliminar únicamente sellos conocidos al final.
    aliases = {
        x.strip().casefold()
        for x in publisher_aliases if x
    }
    match = re.search(r"\s*\(([^()]*)\)$", title)
    if match and match.group(1).strip().casefold() in aliases:
        title = title[:match.start()].rstrip()
    # Normalizar los dos puntos, salvo horas y ratios.
    title = re.sub(
        r"\s*:\s*",
        lambda m: ":" if (
            m.start() > 0
            and m.end() < len(title)
            and title[m.start()-1].isdigit()
            and title[m.end()].isdigit()
        ) else ": ",
        title
    )
    # Eliminar paréntesis redundantes del subtítulo.
    title = re.sub(r": \(([^()]*)\)$", r": \1", title)
    return title.strip()
Aplicar el resultado a H1, title, Open Graph, alt, aria-label, JSON-LD, Pagefind, tarjetas y enlaces internos.
Conservaría raw_title para trazabilidad. No regeneraría los slugs de las 25.000 fichas: mantendría las URL actuales aunque cambie el título visible.
Title y meta description
Tu title actual no está mal. La ausencia del nombre del sitio no constituye por sí misma un problema SEO.
Probaría dos variantes:
Variante A · Identificación bibliográfica
davidportodiaz.com › recomendaciones › libros
Sangre roja y poder azul — Antonio Liz Vázquez
El reinado de Alfonso XIII (1902-1931), de Antonio Liz Vázquez. Tapa blanda, 280 páginas. Consulta la edición y libros relacionados.
Variante B · Intención de compra
davidportodiaz.com › recomendaciones › libros
Sangre roja y poder azul: libro, formatos y precio
Consulta los formatos y precios de Sangre roja y poder azul, de Antonio Liz Vázquez, y descubre otras lecturas sobre historia de España.
Elegiría A como variante predeterminada. Reservaría B para un experimento con fichas que dispongan de precios confirmados.
No añadiría «Opiniones», «Reseña» o «Resumen» si la ficha no contiene realmente esos elementos.
Google: generación de títulos en resultados, consultado el 14/12/2026.
6. Enlazado interno: autor, editorial y saga
Eliminaría el enlace redundante «Más del autor» y convertiría el propio nombre del autor en enlace.
Las siguientes rutas son propuestas; deben adaptarse a las URL reales que ya genera tu web.
HTML
<a href="/recomendaciones/autores/antonio-liz-vazquez/">
  Antonio Liz Vázquez
</a>
<a href="/recomendaciones/editoriales/cyan-proyectos-editoriales/">
  Cyan Proyectos Editoriales
</a>
<a href="/recomendaciones/sagas/nacidos-de-la-bruma/">
  Nacidos de la bruma
</a>
Google recomienda enlaces HTML con href resoluble y desaconseja utilizar fragmentos para cargar contenidos diferentes. 
Google for Developers
+2
Resolución durante el build
Python
Ejecutar
from urllib.parse import urlencode
def resolve_entity_link(entity_id, name, index, section):
    entity = index.get(entity_id)
    if entity and entity.get("url"):
        return entity["url"]
    return (
        f"/recomendaciones/{section}/?"
        + urlencode({"q": name})
    )
El fallback con ?q= sirve para búsquedas de usuario, pero no sustituye una página de autor indexable. La búsqueda deberá leer ese parámetro y no depender exclusivamente del hash.
Para autores y editoriales sin ficha propia, generaría páginas estáticas cuando dispongan de suficiente catálogo o información diferenciada.
Añadiría también:
Hasta cuatro libros del mismo autor.
Navegación anterior/siguiente en sagas.
Número de volumen y orden de lectura.
Otras ediciones de la misma obra.
Entre cuatro y seis lecturas afines mediante enlaces HTML visibles.
Evitaría generar miles de páginas de editorial vacías o con una descripción genérica.
7. Cambios adicionales de alto rendimiento
Elemento
	
Cambio
Sinopsis inexistente
	
No renderizar el módulo
Valoraciones inexistentes
	
No renderizar estrellas vacías
Formato sin precio
	
«Consultar en Amazon»
Formato no confirmado
	
No mostrarlo como disponible
Portada
	
Imagen con dimensiones explícitas y carga prioritaria si es el LCP
OG image
	
Mantener dominio externo si funciona correctamente
Enlaces comerciales
	
rel="sponsored"
JSON-LD alternateName
	
Solo títulos alternativos reales
JSON-LD bookFormat
	
Usar enumeraciones de Schema.org
JSON-LD @id
	
Identificadores estables para libro, autor y editorial
Carrusel
	
Cuadrícula estática con enlaces rastreables
Telegram/Discord
	
Después de las recomendaciones
No migraría las imágenes de dominio únicamente por SEO. Primero comprobaría disponibilidad, rastreabilidad, caché y rendimiento.
8. Plan de implementación priorizado
Checklist de implementación
0/15
P0 · Inmediato
Enlazar directamente autores existentes
Esfuerzo bajo · SEO
Enlazar editoriales existentes
Esfuerzo bajo · SEO
Eliminar sinopsis ficticias y valoraciones vacías
Esfuerzo bajo · Calidad
Normalizar títulos y metadatos
Esfuerzo bajo · SEO
Mostrar un CTA principal por ISBN
Esfuerzo bajo · Conversión
Corregir generación condicional de Offer
Esfuerzo bajo · Datos
P1 · Segunda fase
Rediseñar cabecera móvil y escritorio
Esfuerzo medio · UX
Mejorar title y meta description
Esfuerzo bajo · CTR
Sustituir carrusel por cuadrícula
Esfuerzo bajo · SEO
Añadir libros del mismo autor
Esfuerzo medio · Navegación
Agrupar ediciones por obra
Esfuerzo alto · UX
Añadir orden de lectura de sagas
Esfuerzo medio · SEO
P2 · Optimización
Generar nuevas fichas de editorial útiles
Esfuerzo medio · SEO
Optimizar infraestructura de portadas
Esfuerzo medio · Rendimiento
Experimentar con Book + Product
Esfuerzo medio · Rich results
Copiar plan de implementación
9. Validación antes de desplegar las 25.000 fichas
Empezaría con una muestra estratificada de 200 fichas: novedades, libros antiguos, sagas, varios formatos, títulos largos, autores múltiples, fichas sin sinopsis y fichas sin precio.
Control
	
Herramienta
	
Objetivo
JSON-LD
	
Schema Markup Validator
	
Cero errores semánticos
Resultados enriquecidos
	
Rich Results Test
	
Cero errores de tipos compatibles
Accesibilidad
	
axe-core
	
Cero infracciones detectadas graves
Responsive
	
Playwright
	
320, 390, 768 y 1440 px
Rendimiento
	
Lighthouse
	
Sin regresiones
Enlaces internos
	
Test Python durante build
	
Cero destinos inexistentes
Conversión
	
Eventos de analítica
	
CTR hacia Amazon
SEO
	
Search Console
	
Impresiones, CTR e indexación
Tests de regresión imprescindibles
Python
Ejecutar
def test_normalize_title():
    assert normalize_title("Libro :subtítulo") == "Libro: subtítulo"
    assert normalize_title("Libro: (Subtítulo)") == "Libro: Subtítulo"
    assert normalize_title(
        "Libro (INCIPIT EDITORES)",
        ["Incipit Editores"]
    ) == "Libro"
    assert normalize_title("Libro (Volumen 2)") == "Libro (Volumen 2)"
    assert normalize_title("A las 12:30") == "A las 12:30"
Añadiría comprobaciones automáticas de coherencia entre ISBN, formato, precio visible, oferta estructurada y destino comercial.
Conclusión: no convertiría la ficha en una imitación de Amazon o Casa del Libro. La convertiría en una ficha bibliográfica orientada a decidir qué leer y, después, dónde comprarlo.
El mayor retorno potencial está en enlazar entidades existentes, eliminar contenido de relleno, simplificar la compra y enriquecer las relaciones entre libros. El marcado estructurado es complementario.
Estado de verificación: documentación oficial y tres referencias externas consultadas el 14/12/2026. El diagnóstico de tu producción parte de la descripción facilitada; no he inspeccionado directamente su DOM, CSS ni métricas reales. Los fragmentos de código y la maqueta son propuestas pendientes de probar en tu repositorio. No he modificado ningún servicio externo.
ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta
Instant