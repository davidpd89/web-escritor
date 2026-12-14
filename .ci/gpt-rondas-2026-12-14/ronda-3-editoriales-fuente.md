# Ronda GPT 3 (editoriales-fuente), 14/12/2026 · ChatGPT Instant, puerto 9263

## Pregunta
Contexto: web estatica en espanol con catalogo de 25.000 libros (cada uno con ISBN-13, editorial como texto libre, 3.351 nombres distintos de editorial, muchos son sellos como "Penguin Bolsillo", "Booket", "Alfaguara", "Planeta Comic"). Solo 125 editoriales tienen pagina propia. Quiero una FUENTE PUBLICA Y REUTILIZABLE (API o dump con licencia abierta) que me permita, sin inventar datos: (1) resolver cada nombre de editorial a una entidad canonica (nombre oficial, grupo editorial matriz, pais, web oficial, id estable), (2) agrupar sellos bajo su grupo, (3) enlazar cada editorial con sus libros del catalogo por ISBN (prefijo de editor del ISBN) y no solo por el nombre.
Investiga y dime, con URLs reales verificables y licencia: Wikidata (propiedades de editorial, grupo, ISBN publisher prefix si existe, consultas SPARQL utiles, limites de uso), Open Library publishers (ojo: ya descartamos Open Library para autores), la Agencia Espanola del ISBN (isbn.cultura.gob.es / ISBN espana, hay datos abiertos o dataset en datos.gob.es de editores?), el rango de prefijos de la agencia internacional ISBN (RangeMessage.xml de isbn-international.org: da grupo de registro, no editor), y repos GitHub utiles (por ejemplo listados de editoriales por prefijo ISBN). Para cada fuente: que campos da, cobertura para Espana/Latam, licencia, forma de consulta en lote (por ejemplo SPARQL con VALUES de nombres, o descarga completa), y un ejemplo minimo de consulta o URL. Recomienda UNA combinacion concreta y como validar que un emparejamiento nombre->entidad es correcto sin falsos positivos (por ejemplo exigir coincidencia exacta normalizada o prefijo ISBN consistente). Responde en espanol, conciso, con codigo de ejemplo.

## Respuesta (sin editar; la verificación está en el informe final)
ChatGPT dijo:
1. Qué necesitas realmente
Para un catálogo de 25.000 libros con 3.351 denominaciones editoriales, conviene separar cuatro entidades que no siempre coinciden:
Grupo editorial: Penguin Random House, Grupo Planeta.
Editorial o entidad jurídica: responsable de la edición.
Sello editorial: Alfaguara, Booket, Penguin Bolsillo.
Registrante ISBN: titular de uno o varios prefijos de publicación.
La relación no es necesariamente 1:1. Un grupo puede tener numerosos prefijos ISBN y varios sellos pueden compartir registrante. Por tanto, el prefijo ISBN sirve para identificar al registrante, pero no garantiza por sí solo la identificación del sello.
2. Comparativa de fuentes
Fuentes consultadas el 14/12/2026. La cobertura indicada es cualitativa: no he medido todavía las coincidencias contra tus 3.351 nombres.
Fuente
	
Datos disponibles
	
Licencia
	
Utilidad
Wikidata
	
Entidad, alias, grupo, país, web, prefijos ISBN
	
CC0
	
Muy alta
Open Library
	
ISBN, editorial textual, ID de edición
	
CC0
	
Complementaria
Agencia Española del ISBN
	
Editorial, prefijos, producción editorial
	
Licencia abierta no confirmada
	
Muy alta para contrastar
Global Register of Publishers
	
Registrante, prefijos, país, contacto
	
Licencia abierta no confirmada
	
Muy alta para contrastar
RangeMessage.xml
	
Segmentación del ISBN
	
Uso público, no licencia abierta
	
Esencial
BNE
	
Registros bibliográficos, ISBN y editorial
	
CC BY 4.0 en datasets identificados
	
Alta para España
3. Wikidata: fuente principal de entidades canónicas
Existe exactamente la propiedad que buscas: P3035 — ISBN publisher prefix. Admite editoriales, sellos, grupos y otras entidades registrantes. Su propia documentación reconoce que la cobertura es incompleta. 
Wikidata
Propiedad
	
Campo
P3035
	
Prefijo editorial ISBN
P749
	
Organización matriz
P127
	
Propietario
P355
	
Filial
P17
	
País
P856
	
Web oficial
P1448
	
Nombre oficial
P31
	
Tipo de entidad
P213
	
ISNI
P214
	
VIAF
P950
	
Identificador BNE
QID
	
Identificador estable de Wikidata
Consulta 1: descargar todas las entidades con prefijo ISBN
Ejecutar en Wikidata Query Service.
sparql
SELECT DISTINCT ?entity ?entityLabel ?prefix
       ?officialName ?parent ?parentLabel
       ?countryLabel ?website
WHERE {
  ?entity wdt:P3035 ?prefix.
  OPTIONAL { ?entity wdt:P1448 ?officialName. }
  OPTIONAL { ?entity wdt:P749 ?parent. }
  OPTIONAL { ?entity wdt:P17 ?country. }
  OPTIONAL { ?entity wdt:P856 ?website. }
  SERVICE wikibase:label {
    bd:serviceParam wikibase:language "es,en".
  }
}
Consulta 2: resolver nombres y alias por lotes
sparql
SELECT DISTINCT ?name ?entity ?entityLabel
       ?prefix ?parent ?parentLabel ?typeLabel
WHERE {
  VALUES ?name {
    "Penguin Bolsillo"
    "Booket"
    "Alfaguara"
    "Planeta Cómic"
  }
  VALUES ?lang { "es" "en" }
  BIND(STRLANG(?name, ?lang) AS ?term)
  ?entity (rdfs:label|skos:altLabel) ?term.
  OPTIONAL { ?entity wdt:P3035 ?prefix. }
  OPTIONAL { ?entity wdt:P749 ?parent. }
  OPTIONAL { ?entity wdt:P31 ?type. }
  SERVICE wikibase:label {
    bd:serviceParam wikibase:language "es,en".
  }
}
Esta consulta devuelve candidatos, no emparejamientos definitivos.
Descarga automatizada desde Python
Python
Ejecutar
import requests
response = requests.get(
    "https://query.wikidata.org/sparql",
    params={"query": sparql, "format": "json"},
    headers={
        "User-Agent": "EditorialCatalog/1.0 (CONTACT_EMAIL)",
        "Accept": "application/sparql-results+json",
    },
    timeout=90,
)
response.raise_for_status()
rows = response.json()["results"]["bindings"]
Sustituye sparql por cualquiera de las consultas anteriores y CONTACT_EMAIL por tu correo.
Cobertura: útil para grandes grupos y editoriales conocidas de España y Latinoamérica. No asumiría una buena cobertura de pequeñas editoriales, autoedición o sellos recientes sin medirla.
Procesamiento en lote: empezaría con bloques de 50 nombres, secuenciales y con caché local. El servicio documenta 60 segundos máximos por consulta, 60 segundos de procesamiento por minuto y cinco consultas simultáneas por IP. 
MediaWiki
Fuentes oficiales:
Propiedad P3035.
Manual del servicio SPARQL.
Descargas completas de Wikidata.
Licencia de Wikidata.
Consulta documental: 14/12/2026.
4. Open Library: ISBN y editorial, pero no entidades editoriales
Aunque ya descartaste Open Library para autores, tiene cierta utilidad para este problema concreto.
Sus registros de edición contienen ISBN y nombres de editoriales. Sin embargo, no he encontrado un registro canónico de editoriales equivalente al que ofrece para autores.
Campo
	
Disponible
ISBN-13
	
Sí
Nombre editorial
	
Sí
ID estable de edición
	
Sí
ID canónico de editorial
	
No identificado
Grupo matriz
	
No sistemático
Web editorial
	
No sistemático
Prefijo editorial
	
Derivable del ISBN
Licencia: CC0 1.0 para los datos del catálogo. La documentación lo confirma expresamente desde, al menos, julio de 2021. 
Open Library
Consulta de ejemplo:
https://openlibrary.org/isbn/9780140328721.json
Para procesamiento masivo, ofrece un dump mensual de ediciones de aproximadamente 9,2 GB comprimidos. 
Open Library
Bash
curl -L \
  https://openlibrary.org/data/ol_dump_editions_latest.txt.gz \
  -o editions.txt.gz
Se puede recorrer sin descomprimirlo entero:
Python
Ejecutar
import gzip
import json
with gzip.open("editions.txt.gz", "rt") as f:
    for line in f:
        record = json.loads(line.split("\t", 4)[4])
        for isbn in record.get("isbn_13", []):
            if isbn in catalog_isbns:
                print(isbn, record.get("publishers", []))
Cobertura: internacional, incluida España y Latinoamérica, pero irregular. El nombre editorial sigue siendo texto libre.
No lo utilizaría como fuente principal. Sirve para contrastar coincidencias ISBN-editorial y descubrir variantes de nombres.
Documentación: API · Dumps · Licencia. Consultada el 14/12/2026.
5. Agencia Española del ISBN: existe un dataset en datos.gob.es
Este es uno de los hallazgos más relevantes de la búsqueda.
Base de datos de Editoriales
Ministerio de Cultura
Creación: 17/10/2011 · Actualización declarada: diaria
Ficha oficial en datos.gob.es
Incluye editoriales españolas activas e inactivas desde 1972, autores-editores y otras entidades que publican libros.
Permite buscar por nombre, tipo de editor, provincia, localidad, año de alta y, especialmente, prefijo ISBN. También permite consultar su producción editorial. 
datos.gob.es
+2
Acceso directo:
Buscador oficial de editoriales.
Buscador oficial de libros por ISBN.
Ayuda de búsqueda por prefijo.
El problema: el dataset tiene una única distribución XHTML. No ofrece CSV, JSON, XML descargable ni una API pública documentada. Tampoco he podido confirmar una licencia abierta específica para reutilizar íntegramente sus datos.
Además, en una respuesta oficial del 20/07/2026, el Ministerio confirma que la titularidad y gestión de los datos corresponde a la Agencia Española del ISBN. 
datos.gob.es
Por tanto, es una excelente fuente de verificación, pero no la incorporaría como dependencia automática de producción hasta conseguir un dump reutilizable.
Contacto para solicitarlo: agencia@agenciaisbn.es.
Solicitaría exclusivamente estos campos: identificador de editor, denominación, prefijos ISBN, país, web, estado y fecha de actualización.
6. International ISBN Agency: dos recursos diferentes
A. RangeMessage.xml
Descarga oficial directa:
https://www.isbn-international.org/export_rangemessage.xml
Documentación de la estructura XML.
Permite descomponer correctamente cualquier ISBN perteneciente a un rango definido.
Ejemplo de estructura ISBN-13
978
84
376
0494
7
EAN
Grupo
Registrante
Publicación
Control
Prefijo editorial extraído
978-84-376
La longitud del segmento registrante es variable.
El XML proporciona tanto los grupos de registro como las reglas de longitud del registrante. Lo que no contiene es la correspondencia entre ese registrante y su nombre editorial.
Cobertura mundial. Descarga completa mediante HTTP GET. Disponible para uso público, aunque no bajo una licencia abierta de redistribución. 
International ISBN Agency
Bash
curl -L \
  https://www.isbn-international.org/export_rangemessage.xml \
  -o RangeMessage.xml
B. Global Register of Publishers (GRP)
Este sí contiene la correspondencia entre prefijo y editorial.
https://grp.isbn-international.org/
Ejemplo de consulta por prefijo:
https://grp.isbn-international.org/search/piid_solr?keys=978-84-376
La agencia declara más de un millón de prefijos y editores registrados, con revisiones al menos anuales.
Proporciona:
Nombre del registrante y prefijos ISBN.
País y agencia de registro.
Dirección y datos de contacto.
Web oficial, cuando está disponible.
La cobertura es mundial, incluyendo España y Latinoamérica, según los datos suministrados por cada agencia nacional. 
International ISBN Agency
+2
No he localizado una API pública documentada, un dump oficial abierto ni una licencia abierta del conjunto de datos.
Hay que tener especial cuidado con su buscador: puede devolver coincidencias parciales de prefijos. Debes exigir igualdad exacta del prefijo devuelto.
Documentación consultada el 14/12/2026: búsquedas y campos disponibles.
7. Repositorios públicos de GitHub
xlcnd/isbnlib
Python · LGPL-3.0
Validación, normalización y segmentación ISBN. Cobertura internacional. No contiene un directorio completo de editoriales. 
GitHub
+1
mneia-gr/mneia-isbn
Incluye un mapa estático de prefijos y nombres editoriales. El propio desarrollador reconoce que es incompleto. Licencia de los datos y cobertura española sin confirmar. 
GitHub
takatoh/ISBNRanges
Ruby · Datos actualizados el 10/08/2026
Rangos de registro y registrantes derivados del XML internacional. No proporciona nombres editoriales. Licencia del código sin confirmar. 
GitHub
phiresky/isbn-visualization
Proyecto que procesa datos de registrantes y prefijos ISBN. Utiliza un dataset denominado isbngrp_records, fechado en septiembre de 2024. Interesante técnicamente, pero no he confirmado una licencia abierta de esos datos. 
phiresky/isbn-visualization · GitHot
Repositorios consultados el 14/12/2026.
Resultado: no he encontrado un repositorio con una tabla completa de editoriales españolas y latinoamericanas, prefijos, grupos empresariales y licencia abierta verificable.
Para tu infraestructura Python utilizaría isbnlib.
Bash
pip install isbnlib
Python
Ejecutar
from isbnlib import canonical, is_isbn13, mask
def publisher_prefix(value):
    isbn = canonical(value)
    if not is_isbn13(isbn):
        return None
    parts = mask(isbn).split("-")
    if len(parts) != 5:
        return None
    return "-".join(parts[:3])
Conviene contrastar la segmentación con el XML actualizado. Existe una incidencia documentada del 16/08/2025 sobre una segmentación incorrecta. 
GitHub
8. BNE: la alternativa abierta española que incorporaría
La Biblioteca Nacional de España ofrece la descarga íntegra de su catálogo bibliográfico y registros de autoridad.
Licencia CC0 confirmada para los ficheros del catálogo automatizado. Actualización el primer martes de cada mes. 
Biblioteca Nacional de España
Descarga oficial de ficheros completos.
Dataset de monografías modernas.
Documentación del catálogo bibliográfico.
La BNE permite obtener parejas ISBN-editorial mediante los campos MARC21:
Campo
	
Contenido
020$a
	
ISBN
260$b
	
Editorial
264$b
	
Entidad editora, distribuidora, etc.
260$a / 264$a
	
Lugar de publicación
001
	
Identificador del registro
Ejemplo de procesamiento con pymarc:
Bash
pip install pymarc
Python
Ejecutar
from pymarc import MARCReader
with open("catalogo.mrc", "rb") as f:
    for record in MARCReader(f):
        if record is None:
            continue
        for field in record.get_fields("020"):
            isbn = canonical(field.get("a", ""))
            if isbn not in catalog_isbns:
                continue
            for pub in record.get_fields("260", "264"):
                if pub.tag == "264" and pub.indicator2 != "1":
                    continue
                print(isbn, pub.get("b"))
Cobertura especialmente interesante para España, aunque no garantiza incluir todos tus próximos lanzamientos. Para Latinoamérica es complementaria.
Fuente oficial consultada el 14/12/2026; documentación de descarga publicada aproximadamente en junio de 2026.
9. Combinación concreta que recomiendo
Wikidata + BNE + RangeMessage.xml + tu propio catálogo.
No incorporaría inicialmente Open Library ni descargaría sus 9,2 GB. Primero mediría cuánto resuelven Wikidata y BNE.
Tu catálogo
25.000 ISBN
3.351 nombres
RangeMessage
Extracción de prefijos
Validación estructural
Índice local nombre + prefijo ISBN
Wikidata
QID, alias, grupos, web
BNE
Contraste ISBN-editorial
Motor de resolución de entidades
Nombre + tipo + prefijo + evidencias
Confirmados
JSON de producción
Pendientes
Contraste GRP / ISBN España
P0. Construir un índice inverso de tu catálogo
Antes de realizar miles de consultas externas, extrae las relaciones que ya existen en tus datos.
Python
Ejecutar
from collections import defaultdict, Counter
index = defaultdict(Counter)
for book in books:
    prefix = publisher_prefix(book["isbn"])
    if prefix:
        index[prefix][book["editorial"]] += 1
Esto permite detectar variantes ortográficas, prefijos compartidos, sellos relacionados y posibles errores del catálogo.
No implica que dos nombres con el mismo prefijo sean la misma entidad.
P1. Validar emparejamientos sin falsos positivos
Aplicaría estas reglas conservadoras:
Evidencia
	
Decisión
Nombre exacto + prefijo exacto + entidad única y compatible
	
Aceptar
Alias documentado + prefijo exacto + entidad compatible
	
Aceptar
Nombre exacto sin prefijo confirmado
	
Revisar
Prefijo compartido por varios sellos
	
Mantener separados
Nombre parecido sin evidencia adicional
	
Revisar
País o prefijo contradictorio
	
Revisar
Grupo matriz explícito en una fuente
	
Vincular
Grupo matriz inferido solo por ISBN
	
No vincular
Normalización conservadora:
Python
Ejecutar
import unicodedata
import re
def normalize(name):
    name = unicodedata.normalize("NFKC", name)
    name = name.casefold()
    return re.sub(r"\s+", " ", name).strip()
No eliminaría automáticamente palabras como «Editorial», «Ediciones», «Libros» o «Bolsillo». Pueden distinguir entidades diferentes.
Tampoco utilizaría similitud difusa o IA generativa para aceptar automáticamente una identidad. Solo para generar candidatos.
P2. Crear tu propio registro de autoridades editoriales
Separaría los datos en cuatro archivos:
Archivo
	
Función
publishers.json
	
Entidades editoriales canónicas
publisher_aliases.json
	
Variantes verificadas
publisher_prefixes.json
	
Relaciones registrante-prefijo
publisher_groups.json
	
Relaciones empresariales
Ejemplo de esquema, deliberadamente sin datos inventados:
JSON
{
  "id": null,
  "canonical_name": null,
  "entity_type": null,
  "wikidata_id": null,
  "isni": null,
  "country": null,
  "official_website": null,
  "parent_id": null,
  "aliases": [],
  "isbn_prefixes": [],
  "evidence": [],
  "status": "pending",
  "verified_at": null
}
Cada libro conservaría su editorial original, añadiendo tres referencias independientes:
JSON
{
  "publisher_id": null,
  "isbn_registrant_id": null,
  "publisher_group_id": null
}
Así puedes crear páginas de sellos, editoriales y grupos sin mezclar sus catálogos ni perder la denominación original.
10. Criterios de calidad antes de generar páginas
Mediría estos indicadores en cada ejecución:
Porcentaje de los 25.000 ISBN con prefijo extraído.
Porcentaje de los 3.351 nombres resueltos.
Porcentaje de libros vinculados a una entidad confirmada.
Número de grupos y sellos identificados.
Número de conflictos entre nombre y prefijo.
Número de entidades pendientes de revisión.
Priorizaría por número de libros afectados, no alfabéticamente. Resolver una editorial con 800 títulos aporta más que resolver 100 editoriales con un único título.
Conclusión
La mejor fuente abierta para construir las entidades es Wikidata (CC0). La mejor fuente abierta complementaria para contrastar ISBN y editorial en España es BNE (CC0 en sus dumps bibliográficos). La mejor fuente oficial para confirmar registrantes es Global Register of Publishers.
No necesitas encontrar una base de datos perfecta: puedes construir tu propio registro de autoridades editoriales, reproducible y trazable, utilizando esas fuentes.
Estado de verificación: he contrastado la documentación oficial, las propiedades, los datasets, las licencias indicadas y los repositorios públicos. No he ejecutado las consultas SPARQL ni los scripts contra los servicios, ni descargado los dumps completos. El código está verificado documentalmente, no mediante ejecución. Para comprobarlo, empezaría con una muestra de 100 ISBN y 50 nombres editoriales, mediría cobertura y revisaría manualmente todas las coincidencias antes de escalar.
No he publicado ni modificado nada en ningún servicio externo.
ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta
Instant