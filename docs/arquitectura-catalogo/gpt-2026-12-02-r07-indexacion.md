ChatGPT dijo:
Ronda 7 — Indexación y rastreo a escala

Auditoría técnica a 2 de diciembre de 2026. Presupuesto: 0 €.

Con 18.431 fichas publicadas y un crecimiento de aproximadamente 900 libros por noche, el problema ya no consiste únicamente en conseguir que Google descubra las páginas. Consiste en gestionar un catálogo cuyo ritmo de publicación podría superar la capacidad o la demanda de rastreo que Google le asigna.

La solución pasa por separar cuatro procesos: descubrimiento de URLs, rastreo, selección de páginas indexables y monitorización de resultados.

Google actualizó su documentación sobre gestión del presupuesto de rastreo el 22 de julio de 2026. Identifica como candidatos a una optimización específica los sitios con más de 10.000 páginas que cambian rápidamente y aquellos con muchas URLs descubiertas pero pendientes de indexación. Tu catálogo encaja razonablemente en ese perfil. 
Google for Developers
+1

1. Dimensión del problema
Fichas actuales
18.431
Nuevos libros al mes
27.000
Crecimiento diario
4,9 %
Respecto a las fichas actuales
Presupuesto adicional
0 €
Proyección del catálogo manteniendo 900 fichas nuevas diarias
0
50.000
100.000
150.000
200.000
Hoy
+30 días
+60 días
+90 días
+120 días
+180 días
Hoy: Fichas de libros 18.431
+30 días: Fichas de libros 45.431
+60 días: Fichas de libros 72.431
+90 días: Fichas de libros 99.431
+120 días: Fichas de libros 126.431
+180 días: Fichas de libros 180.431
Proyección matemática, suponiendo una ficha nueva por libro y sin eliminaciones. No representa una previsión de indexación efectiva.

He identificado cinco áreas de intervención. Para cada una planteo exactamente tres soluciones, con referencias, esfuerzo estimado y riesgo.

2. P0 — Sitemaps grandes y fechas de modificación

He consultado directamente tu repositorio público y he encontrado algo importante: ya tienes parte de esta solución implementada.

En scripts/build-sitemap.py, consultado el 02/12/2026, el generador:

Excluye páginas noindex.

Deduplica las URLs mediante canonical.

Extrae lastmod del campo dateModified del JSON-LD.

Omite fechas poco fiables y evita utilizar la fecha de modificación del fichero.

Genera resultados deterministas y dispone de --check.

Produce un único urlset, no un índice de sitemaps.

El sitemap.xml actual del repositorio ocupa 2,86 MB. 
GitHub
+1

Por tanto, no sustituiría tu generador: lo ampliaría.

Tres soluciones posibles

Solución

	

Implementación

	

Esfuerzo

	

Riesgo




A. Sitemaps por mes de incorporación

	

Ampliar tu generador Python siguiendo Django Sitemaps

	

3–5 h

	

Bajo




B. Sitemaps por bloques estables de 5.000–10.000 URLs

	

Adaptar sitemap.js o reproducir su división en Python

	

2–4 h

	

Bajo




C. Sitemap incremental basado en el ETL

	

Alimentar el generador desde los JSON del catálogo y utilizar el generador actual como verificación integral periódica

	

5–9 h

	

Medio

Coste económico de las tres: 0 €.

Documentación oficial: Construir y enviar sitemaps, actualizada el 27/11/2026, y gestión de índices de sitemaps. Google admite hasta 50.000 URLs y 50 MB sin comprimir por sitemap. 
Google for Developers
+1

Implementación recomendada: A

Agrupar por mes de incorporación al catálogo, no por fecha de publicación comercial del libro ni por última modificación.

Arquitectura propuesta de sitemaps

sitemap.xml

Índice maestro registrado en Search Console

sitemap-web.xml

Autor, artículos y secciones

sitemap-libros-historico.xml

Catálogo anterior a la migración

sitemap-libros-2026-12.xml

Altas de diciembre

sitemap-libros-2027-01.xml

Altas de enero

sitemap-libros-2027-02.xml

Altas de febrero

sitemap-novedades.xml

Últimos 7 días, opcional

Con 900 altas diarias, un fichero mensual contendría entre 25.200 y 27.900 fichas. Es una división manejable sin multiplicar innecesariamente el número de ficheros.

El sitemap de novedades, si se utiliza, lo registraría por separado para medir esa cohorte, evitando duplicidades en el índice maestro.

Ejemplo de generador del índice compatible con Python 3.12:

Python
Ejecutar
from pathlib import Path
import xml.etree.ElementTree as ET


BASE = "https://davidportodiaz.com"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"


def build_sitemap_index(entries, output="sitemap.xml"):
    root = ET.Element("sitemapindex", xmlns=NS)


    for filename, lastmod in sorted(entries):
        sitemap = ET.SubElement(root, "sitemap")
        ET.SubElement(sitemap, "loc").text = (
            f"{BASE}/{filename}"
        )


        if lastmod:
            ET.SubElement(sitemap, "lastmod").text = lastmod


    ET.ElementTree(root).write(
        Path(output),
        encoding="utf-8",
        xml_declaration=True,
    )

El código recibe los nombres y fechas reales de modificación de cada sitemap secundario.

Conservaría el actual collect_urls() y render_xml(). Habría que adaptar parse_existing(), --check, los contratos que lean sitemap.xml y la selección de ficheros del artefacto desplegable.

Cómo garantizar un lastmod real

El ETL debe conservar tres valores persistentes por ficha:

JSON
{
  "first_published_at": "2026-12-02",
  "last_content_modified_at": "2026-12-02",
  "content_hash": "sha256-del-contenido-editorial"
}

Son campos propuestos; no presupongo que existan actualmente.

La fecha editorial solo cambiaría cuando varíe el contenido sustancial: descripción, recomendación, datos bibliográficos relevantes o enlaces editoriales. No por una reconstrucción global, la fecha del workflow o un cambio cosmético.

Google puede utilizar lastmod cuando es fiable. No emplea priority ni changefreq para determinar el rastreo. Tampoco funciona ya el antiguo endpoint de ping de sitemaps. Explicación oficial de Google, 26/06/2023, todavía vigente. 
Google for Developers

Impacto esperado: mejor descubrimiento y diagnóstico por lotes, además de menor reescritura de archivos. Dividir el sitemap, por sí solo, no garantiza más rastreo.

3. P0 — Descubrimiento lento de las nuevas fichas

Publicar una ficha y añadirla al sitemap no debería ser su única vía de descubrimiento. Google necesita encontrar enlaces HTML que conduzcan a ella desde otras páginas del sitio.

Tres soluciones posibles

Solución

	

Repositorio de referencia

	

Esfuerzo

	

Riesgo




A. Novedades enlazadas desde la portada y archivo diario paginado

	

Pelican

	

3–5 h

	

Bajo




B. Feed RSS o Atom de incorporación reciente

	

jekyll-feed

	

1–2 h

	

Bajo




C. Enlazado automático entre libros relacionados, autores y géneros

	

Pelican

	

5–10 h

	

Medio

Pelican publicó su versión 4.12.0 el 20/04/2026 y permite generar archivos cronológicos, feeds y paginaciones. Utilizaría sus patrones sin migrar tu generador Python. 
GitHub
+1

Documentación oficial: enlaces rastreables de Google y formatos de sitemap y feeds, consultados el 02/12/2026.

Solución A — Sistema de novedades rastreable

Esta sería una de mis primeras modificaciones.

Página principal

20–30 libros recientes + enlace a todas las novedades

/recomendaciones/novedades/

Últimas incorporaciones + archivo por fecha

2 diciembre

900 fichas

1 diciembre

900 fichas

30 noviembre

900 fichas

Paginación HTML

9 páginas de 100 libros por jornada

Fichas individuales de libros

Cada enlace debe estar disponible en el HTML generado, sin depender de Pagefind ni de que el visitante utilice el buscador.

No cargaría 900 enlaces diarios en la portada. Generaría páginas ligeras de 100 fichas, con enlaces directos a las restantes páginas de esa jornada.

Solución B — Feed Atom automático

Google admite RSS 2.0 y Atom 1.0 como mecanismos de descubrimiento de URLs recientes. 
Google for Developers

Crearía dos recursos:

/recomendaciones/feed.xml: últimas 100 incorporaciones para lectores.

/recomendaciones/feed-indexacion.xml: últimas 2.700 incorporaciones, aproximadamente tres noches de carga.

En la cabecera HTML:

HTML
<link rel="alternate"
      type="application/atom+xml"
      title="Novedades literarias"
      href="/recomendaciones/feed.xml">

Registraría el segundo feed en Search Console.

El feed sería complementario al sitemap, no un sustituto.

Solución C — Enlazado interno contextual

Cada ficha debería contener enlaces HTML a otros libros realmente relacionados:

3–5 libros del mismo género o temática.

Otros títulos del mismo autor.

Otros volúmenes de la saga.

Ediciones alternativas, cuando corresponda.

Página principal de su categoría.

El beneficio potencial no es únicamente SEO: mejora la navegación y aumenta las posibilidades de que el lector encuentre su siguiente libro.

4. P1 — Notificación automática a buscadores: IndexNow

IndexNow merece la pena, especialmente porque su implantación es barata.

Google no figura entre los participantes de IndexNow. Sí participan Bing, Yandex y otros motores. Una notificación se comparte entre los participantes, por lo que no necesitas realizar un envío independiente a cada buscador. 
indexnow.org
+1

El protocolo admite hasta 10.000 URLs por petición. Tus 900 fichas nuevas caben holgadamente en un único envío. 
indexnow.org

Tres soluciones posibles

Solución

	

Repositorio

	

Esfuerzo

	

Riesgo




A. GitHub Action con filtrado por lastmod

	

bojieyang/indexnow-action

	

30–60 min

	

Bajo




B. Action implementada en Python

	

jakob-bagterp/index-now-submit-sitemap-urls-action

	

1–2 h

	

Bajo




C. Envío directo del delta generado por el ETL

	

indexnowkit — GitHub Action, como referencia

	

2–3 h

	

Bajo

Referencias verificadas el 02/12/2026: protocolo oficial IndexNow y automatización con GitHub Actions, artículo actualizado el 25/11/2026.

Solución A — Implantación rápida

Publicar el fichero de identificación de IndexNow en el dominio principal, configurar INDEXNOW_KEY y añadir este paso después del despliegue satisfactorio en producción:

YAML
- name: Notify IndexNow
  uses: bojieyang/indexnow-action@v3
  continue-on-error: true
  with:
    sitemap-location: https://davidportodiaz.com/sitemap.xml
    key: ${{ secrets.INDEXNOW_KEY }}
    since: 2
    since-unit: day

La versión v3 admite índices de sitemaps, RSS y Atom, además de filtrado temporal. He comprobado esos parámetros en el repositorio. 
GitHub
+1

Solución C — La que utilizaría a largo plazo

Tu ETL conoce qué libros incorpora. Es más eficiente aprovechar esa información que descargar y recorrer todo el sitemap.

Crearía un manifiesto de URLs añadidas, modificadas o eliminadas desde el último despliegue satisfactorio.

Python
Ejecutar
# scripts/notify-indexnow.py
import json
import os
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path


HOST = "davidportodiaz.com"
KEY = os.environ["INDEXNOW_KEY"]


manifest = json.loads(
    Path("changed-urls.json").read_text()
)


urls = sorted({
    url for url in manifest
    if urlsplit(url).netloc == HOST
    and urlsplit(url).scheme == "https"
})


for start in range(0, len(urls), 10_000):
    batch = urls[start:start + 10_000]


    payload = {
        "host": HOST,
        "key": KEY,
        "keyLocation": f"https://{HOST}/{KEY}.txt",
        "urlList": batch,
    }


    request = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

No necesita instalar ninguna dependencia Python.

El proceso ideal sería:

1

ETL nocturno

Detectar altas, modificaciones y bajas

2

Manifiesto de cambios

changed-urls.json

3

Merge y despliegue

Publicación real en el dominio principal

4

Verificación HTTP

Comprobar el despliegue y una muestra de URLs

5

IndexNow

Enviar únicamente los cambios

6

Registro del envío

Guardar el resultado asociado al despliegue

Si falla el envío, conservaría el delta pendiente para reintentarlo de forma independiente, sin repetir la carga nocturna, la CI ni el despliegue.

Un HTTP 200 confirma la recepción, no la indexación efectiva.

5. P0 — Google Search Console y diagnóstico de indexación

Aquí conviene distinguir cuatro herramientas que suelen confundirse.

Herramienta

	

Descubre URLs

	

Solicita rastreo

	

Consulta estado




Sitemap API

	

Sí

	

Indirectamente

	

Estado del sitemap




URL Inspection API

	

No

	

No

	

Sí




Solicitar indexación manual

	

Sí

	

Sí

	

—




Google Indexing API

	

Solo contenido compatible

	

Solo contenido compatible

	

Notificaciones

¿Sirve Google Indexing API para fichas de libros?

No. La documentación oficial vigente sigue indicando que está destinada a páginas de empleo y retransmisiones en directo con los datos estructurados correspondientes.

No existe una API oficial equivalente para solicitar automáticamente la indexación individual de tus 900 fichas de libros cada noche.

Fuente: Google Indexing API, consultada el 02/12/2026. 
Google for Developers

Tres soluciones posibles

Solución

	

Repositorio

	

Esfuerzo

	

Riesgo




A. Automatizar el registro y seguimiento de sitemaps

	

google-api-python-client

	

1–2 h

	

Bajo




B. Inspección automática de URLs por cohortes

	

GatienBoquet/export-search-console

	

3–5 h

	

Bajo




C. Monitor permanente con SQLite y seguimiento histórico

	

onlymoein/google-search-console-mcp

	

5–8 h

	

Medio

Los tres repositorios se han consultado el 02/12/2026. El tercero incorpora auditorías persistentes con SQLite y distribución del trabajo entre varios días para gestionar la cuota. 
GitHub

Solución A — Search Console Sitemaps API

Preparación:

Activar Search Console API en Google Cloud Console.

Crear una cuenta de servicio.

Añadirla con los permisos necesarios a la propiedad de Search Console.

Configurar sus credenciales en GitHub Actions.

Registrar el índice maestro de sitemaps.

Bash
pip install google-api-python-client google-auth
Python
Ejecutar
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build


credentials = Credentials.from_service_account_file(
    "credentials.json",
    scopes=[
        "https://www.googleapis.com/auth/webmasters"
    ],
)


service = build(
    "searchconsole", "v1",
    credentials=credentials,
)


service.sitemaps().submit(
    siteUrl="sc-domain:davidportodiaz.com",
    feedpath="https://davidportodiaz.com/sitemap.xml",
).execute()

API oficial: Sitemaps: submit.

No reenviaría compulsivamente el sitemap maestro cada noche. Una vez registrado, Google vuelve a consultarlo. Automatizaría el seguimiento y el registro de nuevos recursos cuando realmente sea necesario.

Solución B — Inspección automática de URLs

Google mantiene una cuota de 2.000 inspecciones diarias por propiedad y 600 por minuto, según la documentación actualizada el 28/08/2025. 
Google for Developers

Tu volumen permite obtener una muestra representativa diariamente sin inspeccionar el catálogo completo.

Distribución propuesta de la cuota diaria
Simulación de presupuesto de inspecciones

Inspecciones diarias

2000

Publicadas hace 1 día

400

Publicadas hace 7 días

500

Publicadas hace 14 días

400

Publicadas hace 30 días

300

Históricas pendientes

300

Reserva y errores

100

La clave es medir el retraso real por antigüedad de publicación.

Código de inspección, reutilizando el cliente anterior:

Python
Ejecutar
def inspect_url(url):
    response = service.urlInspection().index().inspect(
        body={
            "inspectionUrl": url,
            "siteUrl": "sc-domain:davidportodiaz.com",
            "languageCode": "es-ES",
        }
    ).execute()


    result = response["inspectionResult"][
        "indexStatusResult"
    ]


    return {
        "url": url,
        "verdict": result.get("verdict"),
        "coverage": result.get("coverageState"),
        "last_crawl": result.get("lastCrawlTime"),
        "google_canonical": result.get("googleCanonical"),
        "user_canonical": result.get("userCanonical"),
        "robots": result.get("robotsTxtState"),
        "fetch": result.get("pageFetchState"),
        "indexing": result.get("indexingState"),
    }

Documentación: URL Inspection API y cuotas oficiales.

Indicadores que guardaría diariamente

Indicador

	

Utilidad




Indexadas a las 24 horas

	

Velocidad inicial




Indexadas a los 7 días

	

Descubrimiento y rastreo




Indexadas a los 14 días

	

Rendimiento del catálogo reciente




Indexadas a los 30 días

	

Capacidad de consolidación




Descubiertas sin rastrear

	

Retraso de rastreo




Rastreadas sin indexar

	

Posible problema de calidad, duplicación u otros factores




Canonical diferente

	

Conflictos entre URLs




Sin rastrear durante 30 días

	

Acumulación de pendientes

Estos datos permitirían dejar de tomar decisiones a ciegas sobre la carga de 900 libros por noche.

6. P0 — Duplicados entre GitHub Pages y Cloudflare

El dominio piloto.davidportodiaz.com no debería competir en Google con davidportodiaz.com.

Si su función es servir como espejo operativo y plataforma de pruebas, no necesita posicionamiento independiente.

Tres soluciones posibles

Solución

	

Repositorio o implementación

	

Esfuerzo

	

Riesgo




A. Cabecera X-Robots-Tag: noindex en el espejo

	

Cloudflare Workers SDK y ejemplo oficial de cabeceras

	

15–45 min

	

Muy bajo




B. Canonical entre dominios hacia producción

	

Adaptar tu generador actual y las plantillas HTML

	

1–3 h

	

Bajo




C. Redirección permanente 301 del espejo a producción

	

Workers SDK y Cloudflare Single Redirects

	

30–60 min

	

Alto para la función de espejo

Documentación oficial actual:

Canonicalización de Google, actualizada el 10/07/2026.

Cloudflare Static Assets Headers, actualizada el 12/11/2026.

Cloudflare Single Redirects, actualizada el 30/10/2026.

Comparación de comportamiento

Método

	

Evita indexar el espejo

	

Conserva acceso al espejo

	

Consolida señales SEO




Noindex

	

Sí

	

Sí

	

No necesariamente




Canonical

	

Habitualmente

	

Sí

	

Sí, si Google lo acepta




Redirección 301

	

Sí, tras procesarse

	

No

	

Sí




Robots.txt con bloqueo total

	

No garantiza exclusión

	

Sí

	

No

Solución A — La elegida para tu arquitectura

Añadir al artefacto específico de Cloudflare el fichero _headers:

Texto sin formato
https://piloto.davidportodiaz.com/*
  X-Robots-Tag: noindex

Esto permite que Cloudflare sirva normalmente el contenido sin que se mantenga una segunda versión indexable del catálogo.

Si algún Worker procesa y devuelve directamente las respuestas, añadir la cabecera en ese Worker:

JavaScript
export default {
  async fetch(request, env) {
    const response = await env.ASSETS.fetch(request);

    const headers = new Headers(response.headers);

    if (
      new URL(request.url).hostname ===
      "piloto.davidportodiaz.com"
    ) {
      headers.set("X-Robots-Tag", "noindex");
    }

    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers,
    });
  },
};

Este fragmento es un ejemplo de integración, no un sustituto del código de enrutamiento existente entre tus Workers.

Cloudflare documenta que _headers se aplica a respuestas de archivos estáticos; las respuestas generadas directamente por el Worker requieren añadir la cabecera mediante código. 
Cloudflare Workers docs

Qué haría con canonical y robots.txt

En producción:

HTML
<link rel="canonical"
      href="https://davidportodiaz.com/RUTA-CANONICA">

En el espejo, conservaría la referencia al dominio principal si ya viene incorporada en el HTML, pero utilizaría noindex como mecanismo efectivo de exclusión. No confiaría en esa combinación para consolidar señales SEO.

Mantendría accesible el espejo al rastreador para que pueda detectar la cabecera.

Google explica que bloquear una URL mediante robots.txt puede impedir que detecte el noindex, sin garantizar que la URL desaparezca de sus resultados. 
Search Console Help
+1

No añadiría hreflang: tu catálogo solo dispone de una versión lingüística. Mantendría lang="es" en el HTML.

Comprobación
Bash
curl -sI https://piloto.davidportodiaz.com/ \
  | grep -i x-robots-tag

curl -sI https://davidportodiaz.com/ \
  | grep -i x-robots-tag

Resultado esperado:

Dominio

	

Resultado




piloto.davidportodiaz.com

	

X-Robots-Tag: noindex




davidportodiaz.com

	

Sin cabecera noindex

También comprobaría fichas individuales y cualquier hostname alternativo workers.dev que permita acceder al mismo contenido.

7. P0 — Presupuesto de rastreo y calidad del catálogo

El riesgo más importante a medio plazo es que Google descubra las fichas, las rastree y decida no indexar una proporción considerable.

Una ficha de 52 KB no tiene necesariamente más valor editorial que una de 12 KB. Tampoco un catálogo de 100.000 libros tiene por qué recibir más tráfico que uno de 20.000 bien diferenciados.

Google recomienda contenido útil y específico para las personas, y reducir las URLs redundantes que compiten por recursos de rastreo. 
Google for Developers
+1

Tres soluciones posibles

Solución

	

Repositorio de referencia

	

Esfuerzo

	

Riesgo




A. Auditoría local de enlaces, canonicals, metadatos y páginas huérfanas

	

Crawlyx

	

2–4 h

	

Bajo




B. Eliminar espacios de rastreo redundantes: facetas, parámetros y variantes de URL

	

Pagefind y tu generador

	

2–4 h

	

Bajo




C. Contrato de calidad editorial previo a declarar una ficha indexable

	

Crawlforge, como referencia de arquitectura de reglas, y tus contratos Python

	

5–10 h

	

Medio

Crawlforge se describe como prealfa desde mayo de 2026. Lo utilizaría como referencia de código, no como dependencia crítica.

Documentación: gestión de facetas de Google y creación de contenido útil, consultadas el 02/12/2026.

Solución A — Auditoría SEO mediante los HTML locales

Aprovecharía que tienes todo el HTML generado para verificar:

Canonicals incorrectos, duplicados o inexistentes.

Fichas sin enlaces internos entrantes.

URLs del sitemap que devuelven errores o redirecciones.

Títulos y descripciones repetidos.

Conflictos entre canonical, robots y sitemap.

La auditoría principal se realizaría contra el artefacto local. Solo una muestra necesitaría peticiones HTTP contra producción.

Así evitarías introducir otro rastreo de 18.000 páginas en una CI que ya tarda demasiado.

Solución B — Separar Pagefind del SEO

Tus 18.834 fragmentos de Pagefind sirven para la búsqueda interna, no representan 18.834 páginas que deban posicionarse.

El buscador puede mantener su navegación por fragmentos de URL #, pero los libros deben contar con sus propias URLs HTML y enlaces rastreables.

Comprobaría si existen variantes innecesarias por:

Ordenación y filtros.

Parámetros de seguimiento.

Diferencias entre /index.html, / y extensiones .html.

Combinaciones automáticas de género, edad y formato.

Recursos técnicos y rutas alternativas de los Workers.

No bloquearía indiscriminadamente los recursos necesarios para renderizar la página.

Solución C — Contrato de calidad SEO

Propuesta de configuración para integrar en tus contratos de catálogo:

YAML
seo_indexability:
  required:
    canonical_valid: true
    canonical_host: davidportodiaz.com
    unique_title: true
    bibliographic_data_valid: true
    editorial_content_present: true
    internal_inbound_links_min: 1

  check:
    duplicate_content: true
    duplicate_edition: true
    orphan_page: true
    canonical_conflict: true
    lastmod_reliable: true
    published_url_exists: true

  exclude_from_sitemap:
    - noindex
    - redirect
    - invalid_canonical
    - incomplete_editorial_content

  notification:
    indexnow_only_changed_urls: true
    only_after_successful_deployment: true

No son campos de una herramienta externa: es una propuesta para tus propios contratos.

No aplicaría un mínimo arbitrario de palabras a todas las fichas. Una recomendación breve, precisa y diferenciada puede aportar más que varios párrafos genéricos.

La decisión de dejar una ficha como noindex por falta de calidad debería calibrarse primero mediante una muestra, evitando desindexar masivamente contenido que ya funciona.

8. Comparativa de todos los mecanismos
Impacto potencial sobre el descubrimiento e indexación en Google
Estimación técnica cualitativa para tu arquitectura, no resultados medidos.

Canonicalización y eliminación de duplicados

Muy alto

Enlazado interno y novedades

Muy alto

Calidad y diferenciación editorial

Muy alto

Sitemaps segmentados y lastmod fiable

Alto

Optimización del rastreo de URLs

Alto

RSS / Atom

Medio

Inspección de Search Console

Diagnóstico

IndexNow

Sin efecto directo

Google Indexing API para libros

No aplicable
9. Arquitectura final recomendada

Mantendría el sistema SEO separado de la CI pesada que valida el código y los datos.

ETL nocturno Python

900 nuevos libros + modificaciones

HTML

Fichas y novedades

Manifiesto SEO

Altas, bajas, hash y lastmod

Sitemaps

Índice maestro y archivos mensuales

Atom / RSS

Incorporaciones recientes

Contratos SEO locales + despliegue

GitHub Pages

Dominio canónico indexable

Cloudflare

Espejo operativo noindex

IndexNow

Envío del delta publicado

Search Console

Monitor de indexación

Organizaría el código nuevo así:

Texto sin formato
scripts/
  build-sitemap.py          # Existente, ampliar
  build-book-feeds.py       # Nuevo
  build-book-archives.py    # Nuevo
  build-seo-manifest.py     # Nuevo
  check-seo-contracts.py    # Nuevo o integrar
  notify-indexnow.py        # Nuevo
  inspect-google-index.py   # Nuevo

.github/workflows/
  seo-post-deploy.yml
  seo-index-monitor.yml

data/seo/
  url-manifest.json
  indexing-cohorts.json
  indexing-summary.json

Son nombres de ficheros propuestos, no modificaciones realizadas.

El workflow seo-post-deploy debe ejecutarse tras un despliegue satisfactorio, mientras que seo-index-monitor puede hacerlo independientemente una vez al día.

Documentación: Workflows personalizados para GitHub Pages.

10. Recomendación ordenada por impacto/esfuerzo
Plan de implantación
0 / 10
Trabajo pendiente estimado
33,5 h

1. Noindex del espejo Cloudflare

P0 · Impacto: Alto

0,5 h

2. IndexNow automático

P1 · Impacto: Alto en Bing

1 h

3. Search Console y registro del sitemap

P0 · Impacto: Medio

1,5 h

4. Feed Atom/RSS

P1 · Impacto: Medio

1,5 h

5. Novedades HTML y archivos diarios

P0 · Impacto: Muy alto

4 h

6. Sitemaps mensuales e índice maestro

P0 · Impacto: Alto

4 h

7. Inspección por cohortes

P0 · Impacto: Muy alto en diagnóstico

4 h

8. Auditoría SEO local y facetas

P0 · Impacto: Alto

3 h

9. Enlazado contextual entre libros

P1 · Impacto: Alto

7 h

10. Contratos de calidad editorial

P1 · Impacto: Alto

7 h

Coste económico recurrente

0 €

Copiar plan de implantación
11. Cómo saber si las mejoras funcionan

No fijaría como objetivo inmediato conseguir 900 indexaciones diarias sin conocer antes la situación de partida.

Mediría durante cuatro semanas:

Métrica

	

Situación inicial

	

Objetivo experimental




Tiempo mediano hasta primer rastreo

	

Por medir

	

Reducir un 50 %




Indexación a los 7 días

	

Por medir

	

Aumentar




Indexación a los 30 días

	

Por medir

	

Aumentar




Canonicals incorrectos

	

Por medir

	

0




Fichas huérfanas

	

Por medir

	

0




URLs nuevas ausentes del sitemap

	

Por medir

	

0




URLs modificadas notificadas a IndexNow

	

Por medir

	

100 %




URLs del espejo indexadas

	

Por medir

	

Tendencia hacia 0

No son resultados garantizados, sino objetivos operativos para evaluar las modificaciones.

12. Veredicto

Tecnología

	

Decisión




IndexNow

	

Implantar




Search Console URL Inspection API

	

Implantar




Search Console Sitemaps API

	

Implantar




Sitemaps mensuales

	

Implantar




Sitemap index

	

Implantar




Lastmod basado en cambios reales

	

Reforzar implementación existente




RSS/Atom

	

Implantar




Novedades desde la home

	

Prioritario




Enlazado entre libros

	

Implantar




Google Indexing API

	

Descartar




Ping antiguo de Google

	

Descartar




Noindex del espejo

	

Prioritario




Hreflang

	

Innecesario




Bloqueo completo del espejo mediante robots.txt

	

Descartar




Nueva plataforma SEO de pago

	

Innecesaria

Verificación y limitaciones de esta auditoría: he consultado el repositorio público davidpd89/web-escritor, su generador de sitemaps, el tamaño del sitemap versionado, repositorios externos y documentación oficial actual. No he podido recuperar directamente el robots.txt ni el sitemap servido desde producción mediante la consulta web. Tampoco he accedido a tus estadísticas privadas de Search Console. Los fragmentos de código están contrastados con la documentación, pero no se han ejecutado contra tu infraestructura. Los tiempos de adaptación son estimaciones.

No he publicado ni modificado nada en GitHub ni en ningún servicio externo.

Mi prioridad sería conseguir que Google descubra cada ficha por tres caminos independientes: sitemap, archivo HTML de novedades y enlazado contextual. Después, medir mediante Search Console cuántas decide indexar realmente. IndexNow completa la arquitectura para Bing sin añadir apenas coste ni carga computacional.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High