# Ronda GPT 5 (catalogo-movil), 14/12/2026 · ChatGPT Instant, puerto 9263

## Pregunta
Ronda 3: critica del CATALOGO MOVIL de un sitio de recomendaciones de libros en espanol (davidportodiaz.com/recomendaciones/). Estado real medido hoy a 390x844: 25.127 libros publicados (23.258 visibles por defecto; 1.869 con fecha futura ocultos en la vista «publicados»), 262 paginas estaticas de 96 libros, filtros por tipo de libro, genero, formato, fecha, paginas, precio, valoracion, orden (mas recientes, mas antiguos, paginas, precio por formato). Un indice JSON compacto (2,5 MB sin comprimir, nombre indice-catalogo.json, Cache-Control max-age=0 must-revalidate) permite filtrar sin bajar paginas: buscar «quijote» pasa de 4,5-6,6 s y 11,8 MB (261 paginas HTML) a 1,1 s y 1,6 MB (17 paginas HTML: una por resultado mostrado); genero/formato/fecha/orden ya iban en 150-380 ms. La tarjeta tiene jerarquia titulo > autor en seminegrita > tipo tenue > genero como etiqueta; las tarjetas no usan line-clamp (resiliencia al 200 % de texto, no se recorta texto). Primera carga: 670 KB, 51 peticiones, filtros listos en 0,3-2,7 s.
Pide critica CONCRETA y verificable (no generica): (1) que hacen mejor, con URL real, catalogos con filtros de decenas de miles de items en movil: Open Library search, Goodreads, Casa del Libro, Bookshop.org, Fantastic Fiction, Anna's Archive/Libgen UI, Wallapop, Vinted; (2) librerias/repos reales para busqueda en cliente sobre 25.000 registros (Pagefind, MiniSearch, FlexSearch, Orama, Fuse, lunr, sql.js-httpvfs, DuckDB-WASM, Algolia/Typesense/Meilisearch alternativas gratis): tamano del indice, latencia, soporte de acentos y espanol, y cual encaja con hosting estatico GitHub Pages sin servidor; con la deuda actual (una pagina HTML por resultado mostrado al buscar), como evitarla incluyendo en el indice el HTML minimo de la tarjeta o paginando el propio JSON; (3) cache: versionado por hash del indice con max-age largo + immutable, compresion brotli, particion por letra o por anio para cargar solo lo necesario; (4) accesibilidad movil WCAG 2.2: anuncio de resultados con aria-live, foco, objetivos tactiles; (5) lista priorizada de 5 cambios grandes y faciles. Responde en espanol, conciso, con enlaces reales que puedas verificar.

## Respuesta (sin editar; la verificación está en el informe final)
ChatGPT dijo:
1. Diagnóstico del catálogo móvil
Con los datos medidos a 390 × 844 px, el catálogo ha mejorado sustancialmente. El problema principal ya no parece ser la velocidad de filtrado, sino la arquitectura de recuperación y representación de los resultados.
Indicador
	
Antes
	
Ahora
	
Mejora
Búsqueda «quijote»
	
4,5–6,6 s
	
1,1 s
	
76–83 %
Transferencia durante búsqueda
	
11,8 MB
	
1,6 MB
	
86,4 %
Peticiones HTML durante búsqueda
	
261
	
17
	
93,5 %
Sin embargo, descargar 17 documentos HTML para representar 17 resultados sigue siendo una deuda técnica importante. Es el equivalente estático al problema N+1 de las bases de datos.
Mi diagnóstico inicial:
P0: eliminar la dependencia del HTML de otras páginas para construir resultados.
P0: evitar la revalidación sistemática del índice mediante versionado por contenido.
P1: reducir la densidad visual de los filtros en móvil.
P1: mejorar la búsqueda textual, especialmente acentos, erratas y relevancia.
P2: optimizar las 51 peticiones iniciales según su impacto real en la ruta crítica.
No cambiaría la jerarquía tipográfica de las tarjetas ni recuperaría line-clamp. La decisión de permitir que el texto crezca es adecuada para accesibilidad.
2. Qué copiar de otros catálogos
No copiaría un catálogo entero. Combinaría patrones de búsqueda bibliográfica con la ergonomía móvil de los marketplaces.
Catálogo
	
Patrón que aprovecharía
	
Aplicación a tu web
Open Library
	
Búsqueda por campos y facetas
	
Buscar título, autor, ISBN y editorial desde un único campo.
Goodreads
	
Descubrimiento centrado en la obra
	
Dar prioridad a coincidencias de título y autor frente a ediciones secundarias.
Casa del Libro
	
Navegación comercial por categorías
	
Accesos rápidos a novedades, géneros y precios.
Bookshop.org
	
Descubrimiento editorial
	
Colecciones temáticas como alternativa al filtrado tradicional.
Fantastic Fiction
	
Navegación bibliográfica
	
Facilitar el salto entre libros, autores y sagas.
Anna’s Archive / LibGen
	
Búsqueda bibliográfica densa
	
Coincidencias por campos y orden por relevancia.
Wallapop
	
Separación entre filtros y orden
	
Evitar mostrar todos los controles simultáneamente.
Vinted
	
Persistencia de búsquedas
	
Recuperar filtros anteriores sin obligar a configurarlos de nuevo.
Verificación: la documentación de Open Library confirma la búsqueda multifaceta y por ISBN; Vinted confirma la recuperación de filtros anteriores y Wallapop documenta la separación entre filtrado y ordenación. Los demás son referentes propuestos, pendientes de inspección visual directa a 390 px. No atribuyo a estas webs mediciones de rendimiento que no he realizado.
Fuentes oficiales consultadas el 14/12/2026: Open Library, Vinted y Wallapop. 
Vinted
+2
Propuesta concreta de interfaz móvil
Prototipo funcional · 390 px · Datos de ejemplo
Catálogo de libros
Título, autor o ISBN
 Filtros
Más recientes 
Publicados
Próximamente
23.258 libros
96 por página
Título del libro
Nombre del autor
Novela · Tapa blanda
Fantasía
Título de una novela con un nombre más largo
Nombre de la autora
Novela · Tapa blanda
Narrativa
La versión móvil debería reservar la parte superior para búsqueda, filtros, ordenación y número de resultados. Los filtros activos aparecerían como etiquetas eliminables. Los ocho grupos de filtros quedarían dentro de un panel desplegable, con un botón inferior «Ver X libros».
Conservaría las 262 páginas estáticas para navegación directa e indexación, pero mostraría los resultados dinámicos en bloques iniciales de 24 libros.
3. Motores de búsqueda para 25.127 libros
No necesitas un servidor de búsqueda para este volumen. El catálogo todavía tiene un tamaño perfectamente manejable mediante JavaScript y archivos estáticos.
He contrastado los repositorios y documentación disponibles a 14/12/2026. Los tamaños relativos y las latencias de la tabla son estimaciones arquitectónicas, no resultados de pruebas sobre tus 25.127 registros.
Motor
	
Tamaño del índice
	
Latencia esperable
	
Español y acentos
	
GitHub Pages
Pagefind
	
Fragmentado
	
Baja en caliente
	
Multilingüe
	
Sí
MiniSearch
	
Medio
	
Baja
	
Normalización configurable
	
Sí
FlexSearch
	
Variable
	
Muy baja
	
Codificadores configurables
	
Sí
Orama
	
Medio
	
Baja
	
Tokenización multilingüe
	
Sí
Fuse.js
	
Datos e índice auxiliar
	
Media-alta
	
Normalización configurable
	
Sí
Lunr
	
Medio-alto
	
Baja
	
Extensión española
	
Sí
sql.js-httpvfs
	
SQLite + WASM
	
Depende de peticiones HTTP
	
FTS y tokenización SQL
	
Sí, con soporte Range
DuckDB-WASM
	
Datos + WASM pesado
	
Arranque más costoso
	
Funciones SQL
	
Sí
Algolia
	
Remoto
	
Depende de red
	
Nativo
	
Servicio externo
Typesense
	
Remoto
	
Depende de red
	
Configurable
	
Servidor externo
Meilisearch
	
Remoto
	
Depende de red
	
Nativo
	
Servidor externo
MiniSearch, FlexSearch, Pagefind, Orama, Fuse y las soluciones SQL disponen de implementaciones para navegador. 
GitHub
+6
Algolia dispone de opciones gratuitas sujetas al consumo; Typesense y Meilisearch pueden autohospedarse sin coste de licencia en sus versiones abiertas. No he verificado sus cuotas comerciales actuales.
Mi elección para este proyecto
1. JSON actual optimizado
Primera intervención. Menor complejidad y riesgo.
Recomendado
2. MiniSearch
Para incorporar relevancia, prefijos, ponderación de campos y tolerancia a erratas.
3. Pagefind
Para búsquedas generales por el contenido completo de las fichas y otras páginas.
4. FlexSearch
Alternativa si MiniSearch no supera las pruebas de rendimiento en móviles modestos.
Descartaría DuckDB y SQLite para esta fase. También evitaría contratar o mantener un servidor externo mientras los filtros actuales respondan en 150–380 ms.
El benchmark publicado por FlexSearch favorece considerablemente su propio motor, pero no utilizaría esos resultados como predicción de latencia de tu catálogo: el corpus, los dispositivos y las configuraciones son distintos. 
GitHub
4. Eliminar las 17 peticiones HTML
Hay dos soluciones razonables.
A. Índice JSON autocontenido — recomendada
Añadir al índice los campos necesarios para representar cada tarjeta, pero no el HTML completo.
Ejemplo de estructura propuesta:
JSON
{
  "v": 2,
  "books": [
    {
      "i": "9780000000000",
      "t": "Don Quijote de la Mancha",
      "a": "Miguel de Cervantes",
      "u": "/recomendaciones/libros/ejemplo/",
      "c": "/portadas/ejemplo.webp",
      "g": 12,
      "f": 2,
      "p": 864,
      "pr": 1495
    }
  ]
}
Los géneros, formatos, tipos y editoriales repetidos pueden almacenarse en diccionarios numéricos. El precio se guarda en céntimos.
El HTML de cada tarjeta se genera mediante un único elemento <template> compartido por todos los resultados.
JavaScript
function renderResults(results, page = 1) {
  const size = 24;
  const start = (page - 1) * size;
  const fragment = document.createDocumentFragment();
  for (const book of results.slice(start, start + size)) {
    const card = template.content.cloneNode(true);
    card.querySelector(".title").textContent = book.t;
    card.querySelector(".author").textContent = book.a;
    card.querySelector("a").href = book.u;
    const image = card.querySelector("img");
    image.src = book.c;
    image.loading = "lazy";
    image.decoding = "async";
    fragment.append(card);
  }
  resultsContainer.replaceChildren(fragment);
}
Ventaja: cero peticiones HTML adicionales al buscar o filtrar. Solo se descargan las portadas necesarias.
B. Índice ligero + bloques JSON de tarjetas
Mantener los campos de filtrado en el índice principal y distribuir los datos de representación en bloques de 256–512 libros.
Texto sin formato
catalogo/
  manifest.json
  index.a82f71.json
  cards/
    000.9b21ac.json
    001.c82a01.json
    002.a918bc.json
Cada resultado identifica su bloque. Se agrupan las peticiones por bloque y se reutilizan los bloques descargados.
Ventaja: menor descarga inicial. Inconveniente: una búsqueda dispersa puede necesitar numerosos bloques.
Elegiría A inicialmente. Con 2,5 MB actuales sin comprimir, mediría cuánto añade realmente la información de representación antes de introducir una segunda capa de fragmentación.
Peticiones HTML adicionales por búsqueda
Ejemplo «quijote» · histórico medido y objetivo arquitectónico
Sistema original
261
Sistema actual
17
JSON autocontenido
0
El cero es un objetivo de diseño, no una medición en producción.
5. Búsqueda en español: MiniSearch
Una vez eliminada la descarga de HTML, probaría este motor contra tu implementación actual.
JavaScript
import MiniSearch from "./vendor/minisearch.js";
const normalize = text =>
  text.toLocaleLowerCase("es")
    .normalize("NFC")
    .replace(/[áéíóúü]/g, c => ({
      á: "a", é: "e", í: "i",
      ó: "o", ú: "u", ü: "u"
    })[c]);
const search = new MiniSearch({
  idField: "i",
  fields: ["t", "a", "i"],
  processTerm: normalize,
  searchOptions: {
    boost: { t: 4, a: 2, i: 8 },
    prefix: true,
    fuzzy: term => term.length >= 5 ? 0.2 : false
  }
});
search.addAll(books);
const matches = search.search("quijote");
He decidido conservar la ñ como letra diferenciada. Eliminar indiscriminadamente todas las marcas diacríticas convertiría «año» en «ano», algo poco conveniente para un catálogo español.
Casos de prueba obligatorios:
Consulta
	
Resultado esperado
garcia marquez
	
García Márquez
quijtoe
	
Quijote
tolkien
	
Coincidencias por autor
cien años
	
Coincidencias por título
ISBN completo
	
Edición exacta
harry pot
	
Harry Potter
GARCÍA
	
Igual que garcía
Para el ISBN implementaría además una búsqueda exacta mediante Map, normalizando guiones y espacios. No aplicaría tolerancia a erratas a los identificadores.
MiniSearch permite serializar el índice y reconstruirlo en el navegador, además de personalizar la normalización, relevancia y búsqueda aproximada. 
GitHub
El código es una propuesta de integración, todavía no ejecutada contra tus datos. Si la construcción del índice produce tareas largas, trasladaría esa operación a un Web Worker o generaría el índice durante el build.
6. Caché: versionado, Brotli y fragmentación
6.1. Versionado por hash de contenido
Tu cabecera actual no significa que el navegador descargue siempre los 2,5 MB. Puede reutilizar el archivo tras una respuesta 304, pero sigue necesitando consultar al servidor.
Cloudflare documenta precisamente ese comportamiento como configuración predeterminada de Workers Static Assets.
Fuente: Cloudflare Workers Static Assets — Headers, actualizada el 12/11/2026. 
Cloudflare Workers docs
Generaría el nombre del índice durante el build de Python:
Python
Ejecutar
import hashlib
import json
from pathlib import Path
payload = json.dumps(
    catalog,
    ensure_ascii=False,
    separators=(",", ":")
).encode("utf-8")
digest = hashlib.sha256(payload).hexdigest()[:16]
filename = f"indice-catalogo.{digest}.json"
Path(output_dir, filename).write_bytes(payload)
El generador HTML incluiría directamente el nombre resultante:
HTML
<link rel="preload"
      href="/catalog-data/immutable/indice-catalogo.HASH.json"
      as="fetch"
      crossorigin="anonymous">
Utilizaría preload únicamente si las mediciones demuestran que no perjudica la carga de las primeras tarjetas. De lo contrario, descargaría el índice después de la representación inicial.
En Cloudflare Workers Static Assets, añadir al archivo _headers:
Texto sin formato
/catalog-data/immutable/*
  Cache-Control: public, max-age=31536000, immutable
Los HTML y manifiestos que apuntan a estos archivos deben seguir revalidándose. También conservaría temporalmente las versiones anteriores del índice para evitar errores durante despliegues.
Fuente: MDN — Cache-Control, consultada el 14/12/2026. 
MDN
GitHub Pages: el versionado por hash funciona igualmente, pero no confiaría en que _headers permita configurar la caché allí. GitHub confirmó en julio de 2023 que no admitía cabeceras personalizadas; no he confirmado un cambio posterior. Discusión oficial de GitHub.
6.2. Compresión Brotli
Para los 2,5 MB actuales, esta sería la sensibilidad del tamaño transferido según la compresión conseguida:
Simulador de compresión · No es un benchmark real
JSON original
2,50 MB
JSON comprimido
0.50 MB
Reducción por compresión
80 %
40 %
65 %
90 %
Ahorro estimado: 2.00 MB por descarga completa.
Comprobación real en PowerShell o terminal:
Bash
curl -s -D - -o /dev/null \
  -H "Accept-Encoding: br" \
  "URL_REAL_DEL_INDICE"
En Windows, utiliza curl.exe y sustituye /dev/null por NUL.
Debe aparecer:
HTTP
Content-Encoding: br
Cache-Control: public, max-age=31536000, immutable
Para medir la compresión local antes de desplegar:
Bash
brotli -q 11 -k indice-catalogo.json
gzip -9 -k indice-catalogo.json
No publicaría simplemente un .json.br esperando que el navegador lo descomprima automáticamente: necesita las cabeceras correspondientes o una descompresión explícita.
Sin verificar: la compresión que está aplicando actualmente tu dominio y el porcentaje real de reducción del índice.
6.3. ¿Particionar por letra o por año?
Partición
	
Valor para tu catálogo
Letra inicial del título
	
Bajo. Falla para búsquedas por autor o palabras interiores.
Año de publicación
	
Medio. Útil cuando se selecciona una fecha concreta.
Género
	
Medio. Complica búsquedas multigénero.
Publicados / próximos
	
Alto. Coincide con dos vistas diferenciadas.
Bloques de identificadores
	
Alto para recuperar tarjetas bajo demanda.
Términos del índice invertido
	
Alto para búsquedas textuales fragmentadas.
Empezaría separando los 1.869 próximos lanzamientos, siempre que se mantenga correctamente la transición automática a publicados.
Representan el 7,44 % del catálogo. No es un ahorro enorme, pero permite evitar su carga en la vista predeterminada.
No fragmentaría por letra ni año hasta demostrar que el JSON autocontenido resulta demasiado pesado. Pagefind ya ofrece una arquitectura de búsqueda fragmentada si posteriormente necesitas dar ese salto.
7. Accesibilidad móvil WCAG 2.2
Fuentes: documentación W3C actualizada el 11/02/2026, tamaño mínimo de objetivos y mensajes de estado. 
W3C
+2
Criterio
	
Aplicación concreta
4.1.3 AA
	
Anunciar el número de resultados sin mover el foco.
2.5.8 AA
	
Objetivos de 24 × 24 CSS px o separación equivalente, según excepciones.
2.5.5 AAA
	
Adoptar 44 × 44 px como objetivo de diseño.
2.4.11 AA
	
Ningún control enfocado completamente oculto por barras fijas.
2.4.3 A
	
Orden de foco coherente y restauración al cerrar filtros.
1.4.4 AA
	
Texto ampliable al 200 %.
1.4.10 AA
	
Reflujo a 320 CSS px sin desplazamiento horizontal injustificado.
Anuncio de resultados
HTML
<p id="catalog-status"
   role="status"
   aria-live="polite"
   aria-atomic="true">
  23.258 libros disponibles
</p>
JavaScript
function announceResults(count) {
  const number = count.toLocaleString("es-ES");
  document.querySelector("#catalog-status").textContent =
    count === 0
      ? "No se han encontrado libros"
      : `${number} ${count === 1 ? "libro encontrado" : "libros encontrados"}`;
}
Actualizar después de un debounce de 200–300 ms, no en cada pulsación. No colocar aria-live sobre el listado completo.
Panel de filtros y foco
Utilizaría un <dialog> nativo abierto mediante showModal(), con cierre por Escape, devolución del foco al botón «Filtros» y un botón explícito para aplicar los cambios.
CSS
.filter-button,
.sort-button,
.remove-filter,
.apply-filters {
  min-height: 44px;
  min-width: 44px;
}
:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 3px;
}
html {
  scroll-padding-top: 80px;
  scroll-padding-bottom: 80px;
}
.book-title,
.book-author {
  overflow-wrap: anywhere;
}
Los 80 px deben ajustarse a la altura real de las barras fijas. Mantendría tu decisión de no truncar títulos ni autores.
8. Los cinco cambios prioritarios
P0
1. Eliminar las peticiones HTML de búsqueda
JSON autocontenido y plantilla de tarjeta compartida.
Esfuerzo estimado: 3–6 horas · Impacto muy alto
Aceptación: 0 peticiones HTML adicionales al buscar o filtrar.
P0
2. Hash de contenido + caché immutable + Brotli
Modificar el generador y las cabeceras de despliegue.
Esfuerzo estimado: 1–3 horas · Impacto alto
Aceptación: reutilización del índice sin revalidación en navegación normal mientras siga vigente.
P1
3. Panel móvil de filtros y estado persistente
Separar búsqueda, filtros y orden. Guardar los filtros en URLSearchParams y recuperar el estado al volver desde una ficha.
Esfuerzo estimado: 3–5 horas · Impacto alto
Aceptación: volver atrás conserva filtros, página y posición de desplazamiento.
P1
4. Representar inicialmente 24 tarjetas
Mantener la paginación HTML estática y añadir bloques dinámicos de resultados con «Mostrar más».
Esfuerzo estimado: 1–3 horas · Impacto medio-alto
Aceptación: menor número de nodos y portadas descargadas inicialmente, sin pérdida de enlaces estáticos.
P1
5. Búsqueda tolerante y accesibilidad
Comparar MiniSearch con el motor actual, añadir anuncios de resultados y comprobar foco y objetivos táctiles.
Esfuerzo estimado: 3–6 horas · Impacto alto
Aceptación: pruebas de tildes, erratas, ISBN, teclado y lector de pantalla superadas.
9. Objetivos medibles para la siguiente ronda
Métrica
	
Actual
	
Objetivo propuesto
Búsqueda «quijote» en frío
	
1.100 ms
	
≤ 700 ms
Búsqueda en caliente
	
Sin medir
	
≤ 150 ms
HTML adicional por búsqueda
	
17 peticiones
	
0
Transferencia durante búsqueda
	
1,6 MB
	
≤ 700 KB
Primera carga
	
670 KB
	
≤ 500 KB
Peticiones iniciales
	
51
	
≤ 35
Filtros disponibles
	
300–2.700 ms
	
≤ 1.000 ms
INP percentil 75
	
Sin medir
	
≤ 200 ms
Tarjetas dinámicas iniciales
	
—
	
24
Son presupuestos de rendimiento propuestos, no mejoras garantizadas.
Para comprobarlos, ejecutaría 30 repeticiones por escenario con Playwright a 390 × 844, caché fría y caliente, CPU ralentizada 4× y condiciones de red constantes. Registraría p50, p95, bytes transferidos, tiempo de parseo, tiempo de búsqueda, representación y peticiones por tipo de recurso.
También compararía el tamaño comprimido de tres variantes sobre los mismos 25.127 registros: JSON actual, JSON autocontenido y MiniSearch serializado. Sin esa prueba no sería riguroso dar cifras exactas de tamaño o latencia por biblioteca.
Conclusión: no reescribiría el catálogo ni migraría todavía a otro motor. Primero eliminaría la dependencia de las páginas HTML, optimizaría la caché y simplificaría la interfaz móvil. Después decidiría si MiniSearch aporta suficiente valor frente al buscador existente.
Alcance de la verificación: he contrastado documentación oficial y repositorios públicos, pero no he ejecutado benchmarks sobre tu índice real ni inspeccionado visualmente todos los catálogos competidores. Los tiempos de implementación, los 24 resultados iniciales y los presupuestos de rendimiento son decisiones propuestas por mí. No se ha modificado ni publicado nada en servicios externos.
ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta
Instant