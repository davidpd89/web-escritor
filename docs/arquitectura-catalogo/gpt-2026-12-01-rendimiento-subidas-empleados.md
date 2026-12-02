ChatGPT dijo:
Plan de escalabilidad y automatización: de 16.400 a 100.000 libros

Investigación actualizada a 1 de diciembre de 2026. Basada en documentación oficial, repositorios públicos y benchmarks disponibles. Los costes de adaptación que indico son estimaciones de horas de desarrollo, no precios de contratación.

Mi conclusión principal es que no necesitas cambiar de generador web todavía, sino cambiar la arquitectura de publicación.

Actualmente tienes tres procesos acoplados que deberían ser independientes: incorporar datos, comprobar que son correctos y construir la web. A medida que crezca el catálogo, ese acoplamiento provocará más conflictos, tiempos de espera y cargas nocturnas fallidas.

Además, he identificado dos cuellos de botella de alojamiento que conviene resolver antes de alcanzar los 50.000 libros.

Fichas de libro actuales
16.400
Más 1.100 páginas de autor
Cloudflare Static Assets Free
20.000
Archivos por versión del Worker
Ciclo de publicación actual
2–3 h
Según los tiempos que indicas
Objetivo inicial propuesto
15–30 min
Pendiente de medir en tu repositorio

GitHub Pages mantiene un límite de 1 GB para el sitio publicado. Cloudflare Workers Static Assets admite 20.000 archivos por versión en el plan gratuito, contando también CSS, JavaScript, índices de Pagefind y JSON, no solamente páginas HTML. Estás cerca de este segundo límite. 
Cloudflare Workers docs
+1

1. Arquitectura que implantaría
Arquitectura actual
Arquitectura propuesta

En el repositorio conservaría el catálogo, los scripts Python, las plantillas, los tests y los archivos originales de CSS y JavaScript. Sacaría de git todo el HTML generado, los índices derivados, Pagefind, los sitemaps generados y las portadas.

La carga nocturna dejaría de ser una publicación web completa. Pasaría a ser una transacción de datos validada.

Esto permite que un fallo en Lighthouse o en un navegador no obligue a volver a descubrir, clasificar y procesar cientos de libros.

2. Rendimiento de la web: LCP e INP

No cargaría los 16.400 libros completos en el navegador para navegar por una categoría. Aunque filtrar esa cantidad de registros en JavaScript puede ser relativamente rápido, crear miles de elementos HTML, procesar imágenes y recalcular el DOM resulta mucho más costoso.

Google identifica precisamente el tamaño del DOM, el trabajo del hilo principal y la carga tardía del elemento LCP como causas de degradación del rendimiento. 
GitHub
+2

Cambios ordenados por impacto

Cambio

	

Impacto

	

Adaptación




Renderizar inicialmente 24–36 libros

	

Muy alto

	

3–6 h




Eliminar del DOM tarjetas no visibles

	

Muy alto

	

3–5 h




Índices precomputados por faceta

	

Muy alto

	

5–10 h




Separar metadatos de listados y fichas

	

Alto

	

4–8 h




Optimizar portadas WebP

	

Alto

	

3–5 h




Actualizar Pagefind

	

Alto

	

1–3 h




Filtrado propio en Web Worker

	

Medio-alto

	

3–6 h




Virtualización de listas

	

Medio

	

4–8 h




Caché de archivos mediante hash

	

Medio-alto

	

2–4 h

2.1. Aprovechar Pagefind mucho más

Hay una novedad especialmente relevante para tu proyecto: desde Pagefind 1.5, publicado en abril de 2026, las búsquedas se ejecutan automáticamente en un Web Worker. También se redujo aproximadamente un 45 % el tamaño de determinados fragmentos del índice.

No necesitas desarrollar otro motor de búsqueda ni trasladar manualmente Pagefind a un Worker. 
GitHub

Además, Pagefind puede funcionar exclusivamente como motor de filtrado, sin que el usuario introduzca un término de búsqueda.

En las fichas:

HTML
<meta data-pagefind-filter="tipo:libro">
<meta data-pagefind-filter="genero:fantasia">
<meta data-pagefind-filter="edad:adultos">
<meta data-pagefind-filter="formato:ebook">

Y en los listados:

JavaScript
const pagefind = await import(
  "/pagefind/pagefind.js"
);

const resultado = await pagefind.search(null, {
  filters: {
    tipo: "libro",
    genero: "fantasia",
    edad: "adultos",
    formato: "ebook"
  }
});

const libros = await Promise.all(
  resultado.results
    .slice(0, 24)
    .map(r => r.data())
);

console.log(libros);

También permite obtener los recuentos de resultados disponibles para cada faceta y construir condiciones AND, OR y NOT. 
Pagefind

Fuentes y repositorios:

Pagefind — repositorio público.

Pagefind — novedades de la versión 1.5, abril de 2026.

Documentación de filtrado, consultada el 01/12/2026.

Interfaz de filtros facetados, consultada el 01/12/2026.

Adaptaría primero una página de género en paralelo con el motor existente. Solo sustituiría los filtros actuales si mejora el rendimiento y mantiene exactamente los mismos resultados y ordenación.

2.2. Índices propios precomputados

Para navegar sin búsqueda textual, mi alternativa preferida sería un índice invertido generado con Python.

Los 64 fragmentos de catálogo que tienes actualmente cumplen una función de almacenamiento en git. No tienen por qué ser los mismos archivos que descarga el navegador.

Propuesta de estructura:

public/catalog/

manifest.json

Versión, tamaños y hashes

facets.json

Facetas y recuentos iniciales

indexes/genero-fantasia.bin

IDs de fantasía

indexes/edad-adultos.bin

IDs de adultos

indexes/formato-ebook.bin

IDs con edición digital

cards/000.json

Metadatos mínimos de tarjetas

cards/001.json

Siguiente bloque de tarjetas

Cada faceta contiene únicamente los identificadores de los libros que cumplen esa condición. El navegador intersecta los conjuntos y recupera solo los metadatos necesarios para mostrar los resultados de la página actual.

Para 100.000 libros, representar una faceta mediante un mapa de bits sin comprimir ocupa 12.500 bytes. Incluso 100 facetas ocuparían alrededor de 1,25 MB en conjunto, sin compresión.

Puedes empezar con arrays ordenados de IDs y pasar a bitsets posteriormente.

Repositorios útiles:

Repositorio público

	

Utilidad

	

Adaptación




FastBitSet.js

	

Intersección de conjuntos

	

3–5 h




TypedFastBitSet.js

	

Bitsets con arrays tipados

	

4–6 h




Comlink

	

Comunicación con Web Workers

	

2–4 h




TanStack Virtual

	

Virtualización de listados

	

4–8 h




libcatalog

	

Referencia de catálogo bibliográfico facetado

	

3–6 h de estudio

Especialmente interesante es libcatalog, un proyecto que combina generación de catálogos JSON, facetas, Hugo y Pagefind para construir sitios bibliográficos. Es conceptualmente cercano a tu web, aunque no he verificado su rendimiento con 100.000 libros. 
Go Packages
+4

Repositorios consultados el 01/12/2026.

2.3. Presupuestos de rendimiento

Estos serían mis objetivos técnicos iniciales, no mediciones actuales de tu web:

LCP

≤ 2,5 s
Carga del contenido principal · Objetivo p75

INP

≤ 200 ms
Respuesta a interacciones · Objetivo p75

CLS

≤ 0,10
Estabilidad visual · Objetivo p75

Tarjetas iniciales
24–36

JavaScript inicial comprimido
≤ 75 KB

Filtrado con índice en memoria
≤ 50 ms

Portada de listado
20–40 KB

Las portadas visibles al cargar deben tener dimensiones explícitas. La imagen que constituye el LCP no debe usar carga diferida. Las situadas fuera de pantalla sí pueden utilizar loading="lazy".

Utilizaría Lighthouse CI para establecer presupuestos automáticos y Playwright para medir interacciones reales, porque una auditoría de carga aislada no reproduce todo el comportamiento de INP.

Fuentes: Google — optimización de LCP y optimización de INP, consultadas el 01/12/2026.

3. Dejar de regenerar y versionar 17.000 páginas
3.1. Primera fase: sacar el HTML de git

Es el cambio que haría primero. No requiere migrar a Astro, Hugo ni Eleventy.

GitHub admite oficialmente publicar una web estática mediante artefactos generados por Actions, independientemente del generador utilizado. 
GitHub Docs

La estructura del repositorio quedaría aproximadamente así:

Texto sin formato
repository/
├── catalog/
│   ├── 00.json
│   ├── ...
│   └── 63.json
├── templates/
├── scripts/
├── assets/
├── tests/
├── .github/workflows/
└── .gitignore

# Generado, no versionado:
dist/
.cache/site/

En GitHub:

Entrar en Settings → Pages → Build and deployment.

Seleccionar GitHub Actions como origen.

Crear un workflow de construcción y publicación.

Verificar la equivalencia de URLs antes de retirar el HTML versionado.

Eliminar del seguimiento de git únicamente los directorios generados.

Ejemplo de .github/workflows/publish.yml:

YAML

name: Publish static website

on:
  push:
    branches: [main]
  workflow_dispatch:

concurrency:
  group: production-deploy
  cancel-in-progress: false

permissions:
  contents: read

jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 30

    steps:
      - uses: actions/checkout@v6

      - uses: actions/setup-python@v6
        with:
          python-version: "3.12"

      - uses: actions/configure-pages@v5

      - name: Install dependencies
        run: pip install -r requirements.txt

      - name: Build website
        run: python scripts/build_site.py --output dist

      - name: Validate generated website
        run: python scripts/validate_dist.py dist

      - name: Upload website
        uses: actions/upload-pages-artifact@v4
        with:
          path: dist

  deploy:
    needs: build
    runs-on: ubuntu-latest

    permissions:
      contents: read
      pages: write
      id-token: write

    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}

    steps:
      - name: Deploy
        id: deployment
        uses: actions/deploy-pages@v4


Para Cloudflare, añadiría un job dependiente del mismo build, que descargue una copia del mismo artefacto dist mediante actions/upload-artifact y actions/download-artifact y ejecute wrangler deploy.

No construiría una web distinta para cada proveedor.

Verificado: el patrón de publicación y las versiones de las acciones oficiales de Pages están documentados. Los nombres build_site.py, validate_dist.py y sus argumentos son interfaces propuestas: no he comprobado que coincidan con tus scripts reales.

Repositorios y documentación consultados el 01/12/2026:

actions/starter-workflows

actions/upload-pages-artifact

actions/deploy-pages

cloudflare/wrangler-action

Guía oficial de publicación mediante Actions

3.2. Segunda fase: generación incremental con Python

Mantendría un manifiesto de dependencias para cada página.

JSON
{
  "/libros/isbn-9780000000000/": {
    "data_hash": "abc123",
    "template_hash": "def456",
    "dependencies_hash": "ghi789",
    "output": "libros/isbn-9780000000000/index.html"
  }
}

Cada ficha se vuelve a generar solamente cuando cambia alguna entrada que afecta a su HTML.

Cambio detectado

	

Regenerar




Libro nuevo

	

Ficha, autor, listados afectados




Modificación de libro

	

Ficha y dependientes




Eliminación de libro

	

Retirar ficha y actualizar dependientes




Cambio de portada

	

Ficha o tarjetas que contienen su URL




Cambio de plantilla de libro

	

Todas las fichas afectadas




Cambio de CSS externo

	

CSS, y HTML si cambia su URL




Cambio en recomendaciones relacionadas

	

Fichas dependientes




Cambio global de navegación

	

Páginas que utilizan esa navegación

El principio es el mismo que utiliza un sistema de compilación incremental.

Ejemplo mínimo del mecanismo de huellas:

Python
Ejecutar
import hashlib
import json


def fingerprint(*dependencies):
    payload = json.dumps(
        dependencies,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":")
    ).encode("utf-8")


    return hashlib.sha256(payload).hexdigest()




key = fingerprint(
    book,
    template_hash,
    related_books,
    global_settings
)


if old_manifest.get(url) != key or not output.exists():
    output.write_text(
        render_book(book),
        encoding="utf-8"
    )


new_manifest[url] = key

Guardaría dist y el manifiesto en actions/cache, con restauración desde la última compilación compatible. Si falta la caché, se ejecuta una compilación completa.

La capacidad gratuita ordinaria de caché es de 10 GB por repositorio. Desde noviembre de 2025 GitHub permite ampliarla, pero el exceso puede generar costes. 
GitHub
+1

Hay una distinción importante: compilación incremental no significa necesariamente despliegue incremental. GitHub Pages continúa recibiendo el sitio completo como artefacto. El ahorro se produce en la generación y en evitar commits masivos.

3.3. ¿Qué pasa con Pagefind?

Inicialmente seguiría regenerando el índice completo de Pagefind después de actualizar el HTML.

Mediría su duración por separado antes de intentar construir un indexador incremental propio. Pagefind admite combinar varios índices de búsqueda, pero fragmentar el índice prematuramente puede complicar los recuentos, la ordenación y la consistencia. 
Pagefind

No lo optimizaría hasta demostrar que constituye un cuello de botella real.

3.4. ¿Merece la pena migrar a Hugo, Astro o Eleventy?

He encontrado dos benchmarks públicos especialmente útiles, uno de ellos con generación de hasta 500.000 páginas.

El proyecto Hugo Theme Ledger combina Hugo y Pagefind, y publica los siguientes resultados sobre un catálogo sintético:

Tiempo de generación HTML con Hugo
Benchmark público · Resultados en segundos

10.000 registros

23.7 s

25.000 registros

58.3 s

100.000 registros

5.1 min

200.000 registros

10.5 min

Equipo de 8 núcleos, 62 GB de RAM y SSD NVMe. No son mediciones obtenidas en GitHub Actions.

El mismo benchmark registra aproximadamente nueve minutos adicionales de indexación con Pagefind para 100.000 entradas. Es una demostración razonablemente cercana a tu futura escala, aunque no reproduce tus plantillas ni tus datos. 
GitHub
+1

Generador

	

Ventajas para tu web

	

Migración estimada

	

Elección




Python actual

	

Control completo y contratos existentes

	

6–12 h de optimización inicial

	

Primera opción




Hugo

	

Generación masiva rápida

	

20–40 h

	

Segunda opción




Astro

	

Componentes y compilación incremental experimental

	

30–55 h

	

Si rediseñas la web




Eleventy

	

Buen equilibrio entre simplicidad y flexibilidad

	

20–35 h

	

Alternativa




Zola

	

Generador compilado en Rust

	

25–45 h

	

Baja prioridad

Astro dispone actualmente de una opción experimental particularmente interesante:

JavaScript
import { defineConfig } from "astro/config";

export default defineConfig({
  experimental: {
    incrementalBuild: true
  }
});

Permite asociar cada ruta generada a un cacheKey, evitando reconstruirla cuando no cambian sus datos ni las dependencias de código. También puede aprovechar el digest de las Content Collections. 
Docs

Sin embargo, implementar el equivalente en tu generador Python probablemente resulte más barato que migrar todo el catálogo.

Repositorios que estudiaría:

Repositorio

	

Qué aprovechar




gohugoio/hugo

	

Generación masiva




withastro/astro

	

Caché y generación incremental




11ty/eleventy

	

Generación desde datos




renesugar/hugo-theme-ledger

	

Benchmark de Hugo + Pagefind




lazarv/ssg-bench

	

Comparativas hasta 500.000 páginas




reatlat/ssg-benchmarks

	

Comparativas reproducibles

Fuentes consultadas el 01/12/2026: los repositorios anteriores, rendimiento de Eleventy y compilación incremental de Astro.

3.5. El verdadero problema de llegar a 100.000 páginas

Aunque Python o Hugo generen las páginas en pocos minutos, todavía tienes que alojarlas.

Simulador de crecimiento del catálogo
Estimaciones de almacenamiento, ajustables según tus archivos reales.

Libros

100.000

HTML medio por ficha

25 KB

Portadas por libro, peso total

40 KB

Índices y datos derivados por libro

5 KB

HTML

2.50 GB

Portadas

4.00 GB

Índices

0.50 GB

Capacidad de referencia: 10 GB de R2 Standard
Almacenamiento total estimado
7.00 GB
GitHub Pages: HTML + índices
Supera 1 GB
R2: almacenamiento total
Dentro de 10 GB
Static Assets: solo fichas
Supera 20.000
No incluye páginas de autor, otros listados, archivos compartidos, versiones de respaldo ni operaciones mensuales de lectura y escritura.

Para seguir creciendo sin migraciones constantes, plantearía dos alternativas:

A. Cloudflare R2 como alojamiento de HTML estático. El generador Python escribe las fichas y sube únicamente los objetos modificados. Cloudflare sirve el contenido mediante un dominio propio, reglas de caché y, cuando sea necesario, un Worker de enrutamiento. Esta alternativa elimina el techo de 20.000 archivos de Static Assets para las fichas alojadas en R2.

B. Distribuir el sitio entre varios Workers Static Assets. Un Worker por fragmento del catálogo y un enrutador central. Conservas la entrega de archivos estáticos, pero introduces más complejidad operativa y coordinación entre despliegues.

Elegiría A, siempre que las métricas de almacenamiento y tráfico permitan mantener el coste cero.

Cloudflare proporciona un ejemplo oficial de R2 con Cache API, publicado en 2026, y documenta cómo configurar la caché de un bucket R2. En particular, el HTML y JSON requieren configurar explícitamente las reglas de caché si se usa el dominio público del bucket. 
Cloudflare Cache (CDN) docs

La resolución de rutas terminadas en /, los redireccionamientos y la respuesta 404 deben reproducir el comportamiento del sitio actual.

4. Portadas: eliminar definitivamente los repositorios rotatorios

Cloudflare R2 Standard es la mejor opción de las que planteas.

Estos son los límites vigentes encontrados en la documentación:

Servicio

	

Capacidad gratuita

	

Valoración




Cloudflare R2

	

10 GB-mes, 1 millón de operaciones A y 10 millones B al mes

	

Excelente




Cloudflare Images

	

5.000 transformaciones únicas/mes

	

Insuficiente como solución integral




Workers KV

	

1 GB, 100.000 lecturas/día y 1.000 escrituras/día

	

Poco adecuado




GitHub Pages

	

1 GB por sitio publicado

	

Problema actual




jsDelivr

	

CDN de archivos alojados en otros servicios

	

No resuelve el almacenamiento




Open Library

	

Portadas existentes accesibles por API

	

Fuente complementaria

Fuentes oficiales:

R2 Pricing, consultada el 01/12/2026. 
Cloudflare R2 docs

Cloudflare Images Pricing, actualizada el 19/10/2026. 
Cloudflare Images docs

Workers KV Limits, actualizada el 30/10/2026. 
Cloudflare Workers KV docs

Documentación jsDelivr, consultada el 01/12/2026.

Open Library Covers API, consultada el 01/12/2026.

4.1. Capacidad de R2 según el peso de las portadas
Almacenamiento de 100.000 portadas

20 KB por portada

2 GB

40 KB por portada

4 GB

60 KB por portada

6 GB

80 KB por portada

8 GB

100 KB por portada

10 GB

Una imagen por libro. Si guardas dos resoluciones, debes sumar el peso de ambas.

Con una media de 40 KB por imagen podrías almacenar 100.000 portadas en aproximadamente 4 GB.

4.2. Cómo implementarlo

Crearía un bucket R2 llamado book-covers, conectado a un subdominio propio como portadas.tudominio.es.

Utilizaría Pillow para generar WebP durante la carga nocturna y rclone para subir los archivos.

Python
Ejecutar
from PIL import Image, ImageOps


def optimize_cover(source, destination):
    with Image.open(source) as image:
        image = ImageOps.exif_transpose(image)
        image.thumbnail((360, 540))


        image.convert("RGB").save(
            destination,
            "WEBP",
            quality=78,
            method=6
        )

Estructura propuesta de objetos:

Texto sin formato
book-covers/
├── 0a/
│   └── isbn-978XXXXXXXXXX-a9c2.webp
├── 0b/
├── ...
└── ff/

El sufijo de hash permite cambiar una portada sin problemas de invalidación de caché. Si la imagen no cambia, su URL tampoco.

Configuración del cliente rclone mediante variables de entorno:

Bash
export RCLONE_CONFIG_R2_TYPE=s3
export RCLONE_CONFIG_R2_PROVIDER=Cloudflare
export RCLONE_CONFIG_R2_ACCESS_KEY_ID="$R2_ACCESS_KEY"
export RCLONE_CONFIG_R2_SECRET_ACCESS_KEY="$R2_SECRET_KEY"
export RCLONE_CONFIG_R2_ENDPOINT="https://${ACCOUNT_ID}.r2.cloudflarestorage.com"

Subida:

Bash
rclone copy ./covers-new r2:book-covers \
  --transfers 16 \
  --checkers 16

Emplearía copy, no sync, para que la ausencia de una portada en una carga incremental no elimine objetos previamente publicados.

En HTML:

HTML
<img
  src="https://portadas.tudominio.es/0a/libro-a9c2.webp"
  width="180"
  height="270"
  loading="lazy"
  decoding="async"
  alt="Portada del libro"
>

Documentación de referencia: rclone S3 y Cloudflare R2 y configuración de buckets públicos, consultadas el 01/12/2026. El código de optimización es una propuesta no ejecutada contra tus imágenes.

4.3. Automatizar también el mantenimiento de imágenes

El proceso nocturno se encargaría de detectar imágenes nuevas o modificadas, optimizarlas, calcular su hash, subirlas a R2, comprobar que existe el objeto y registrar su URL antes de abrir la PR de datos.

Las portadas que fallen se reintentan de forma independiente. No deben bloquear una carga completa de libros.

Para Open Library puedes consultar directamente por ISBN:

Texto sin formato
https://covers.openlibrary.org/b/isbn/ISBN-M.jpg?default=false

Por ejemplo, sustituyendo ISBN por el identificador de la edición correspondiente. Utilizaría esta API como fuente alternativa de imágenes existentes, no como almacenamiento principal.

Coste estimado de migración de portadas: 5–10 horas, incluyendo la automatización y la verificación de URLs antiguas.

5. QA: el cambio que más horas te ahorrará cada noche

No eliminaría controles. Cambiaría dónde, cuándo y sobre qué datos se ejecutan.

Actualmente estás utilizando un navegador para comprobar propiedades que, en muchos casos, pueden verificarse directamente mediante Python o JavaScript.

5.1. Cuatro niveles de comprobación

Nivel 1 — Contratos de datos

Cada carga · Obligatorio · Objetivo: 1–3 minutos

Validar todos los libros nuevos y modificados, duplicados, referencias, URLs y estructura.

Nivel 2 — Integración diferencial

Cada PR · Obligatorio · Objetivo: 3–6 minutos

Paridad de filtros, dependencias, rutas afectadas e integridad de índices.

Nivel 3 — Navegador

Cada PR · Obligatorio · Objetivo: 5–10 minutos

Playwright y Lighthouse sobre páginas representativas y funcionalidades críticas.

Nivel 4 — Auditoría exhaustiva

Programada e independiente de las cargas

Auditorías por fragmentos, enlaces externos, navegadores adicionales y regresiones históricas.

5.2. Reparar la QA de paridad de filtros que tarda 35 minutos

Esta sería mi intervención inmediata.

Separaría la lógica de selección de libros de la representación HTML:

JavaScript
export function filterBooks(books, filters) {
  return books.filter(book =>
    Object.entries(filters).every(
      ([key, selected]) =>
        selected.length === 0 ||
        selected.some(value =>
          [].concat(book[key] ?? []).includes(value)
        )
    )
  );
}

Después comprobaría la paridad en tres niveles:

Motor Python frente a motor JavaScript, sin navegador.

Índices generados frente a resultados esperados del catálogo.

Playwright sobre una muestra de interacciones y combinaciones.

El ejemplo presupone OR dentro de cada faceta y AND entre facetas. Debes adaptarlo a la semántica real de tus filtros actuales.

Para explorar automáticamente combinaciones de filtros utilizaría Hypothesis, que permite generar casos y reducir un fallo complejo a un ejemplo mínimo reproducible. 
GitHub

5.3. Muestreo estratificado y rotatorio

Para las pruebas costosas en navegador, empezaría con esta distribución:

Grupo

	

Muestra inicial




Fichas nuevas

	

30




Fichas modificadas

	

20




Páginas de autor

	

15




Géneros y subgéneros

	

20




Edades y formatos

	

20




Casos extremos

	

15




Búsqueda y navegación

	

10




Total orientativo

	

130

Incluiría siempre los filtros de mayor volumen, los que no devuelven resultados, los libros con múltiples formatos, los autores con muchos títulos y los casos históricamente problemáticos.

La selección de la muestra debe ser reproducible mediante una semilla y guardar los IDs comprobados.

Dividiendo el catálogo en 64 grupos de auditoría, puedes ejecutar ocho cada noche y recorrerlo entero en ocho días, sin bloquear la incorporación de nuevos libros.

5.4. Paralelizar Playwright

Playwright dispone de sharding nativo y combinación de informes. 
Playwright

YAML
strategy:
  fail-fast: false
  matrix:
    shard: [1, 2, 3, 4]

steps:
  - uses: actions/checkout@v6

  - run: npm ci

  - run: npx playwright install --with-deps chromium

  - run: |
      npx playwright test \
        --shard=${{ matrix.shard }}/4

En el workflow real añadiría la descarga del artefacto web y el arranque del servidor local antes de ejecutar Playwright.

Con cuatro fragmentos, una prueba de 35 minutos perfectamente divisible tendría un mínimo teórico de 8,75 minutos, más el tiempo de preparación y los desequilibrios entre fragmentos. La mejora real debe medirse.

Fuentes: Playwright Sharding, Playwright CI y Lychee, consultadas el 01/12/2026.

6. Empleados automáticos: qué incorporaría

Tienes suficientes agentes revisando código. Lo que falta es una capa de coordinación determinista entre ellos.

No confiaría a un modelo de IA decisiones que un script puede tomar con mayor precisión y menor coste.

6.1. Merge Queue de GitHub: sí, pero depende del propietario

La respuesta exacta es:

GitHub Merge Queue está disponible gratuitamente para repositorios públicos pertenecientes a organizaciones. No basta con tener un repositorio público bajo una cuenta personal. 
GitHub Docs

Si tu repositorio pertenece a tu cuenta personal, puedes transferirlo a una organización gratuita o utilizar una alternativa como Mergify.

La cola nativa construye grupos de integración sobre el estado actualizado de la rama principal. Evita gran parte de los ciclos manuales de actualización de ramas, aunque sigue ejecutando las comprobaciones necesarias sobre el grupo integrado.

Configuración de los workflows:

YAML
on:
  pull_request:
    branches: [main]

  merge_group:
    types: [checks_requested]

Y en la configuración de GitHub:

Texto sin formato
Settings
  → Branches / Rulesets
  → Main
  → Require merge queue

El publicador puede utilizar:

Bash
gh pr merge "$PR_NUMBER" --auto

Cuando la rama exige una cola, GitHub CLI puede incorporar la PR a ella sin especificar una estrategia de fusión. 
Take GitHub to the command line

Mi configuración inicial sería:

Parámetro

	

Valor




Concurrencia de builds

	

2




Máximo de PR por grupo de fusión

	

3




Timeout de checks

	

20 min




Fusionar solo PR sin fallos

	

Sí

Son valores propuestos. Los ajustaría después de medir el comportamiento de tu catálogo.

Fuente: GitHub — Managing a merge queue, consultada el 01/12/2026.

6.2. Una novedad de GitHub Actions de mayo de 2026

Desde el 7 de mayo de 2026, GitHub permite ampliar las colas de concurrencia de Actions.

Antes, cuando había una ejecución activa y otra pendiente, una tercera podía sustituir a la pendiente. Ahora puedes conservar hasta 100 ejecuciones pendientes mediante queue: max. 
GitHub Changelog
+1

Para las cargas nocturnas:

YAML
concurrency:
  group: catalogue-import
  cancel-in-progress: false
  queue: max

Esto resulta especialmente útil si tienes varios disparadores nocturnos, quieres ejecutar todas las cargas y no deseas que una nueva descarte otra que estaba esperando.

Para el despliegue usaría una estrategia distinta: publicar el estado más reciente validado de main, evitando acumular despliegues obsoletos.

Fuente: GitHub Changelog — Larger concurrency queues, 07/05/2026.

6.3. Herramientas y bots que adoptaría

Empleado

	

Herramienta

	

Adaptación




Gestor de fusiones

	

GitHub Merge Queue

	

2–4 h




Alternativa de fusiones

	

Mergify

	

2–4 h




Actualizador de dependencias

	

Renovate

	

1–2 h




Generador de PR

	

create-pull-request

	

1–3 h




Identidad de empleados

	

create-github-app-token

	

2–3 h




Supervisor de ejecuciones

	

GitHub CLI

	

2–4 h




Detector de enlaces rotos

	

Lychee

	

1–3 h




Generador de casos de prueba

	

Hypothesis

	

3–6 h




Auditor de rendimiento

	

Lighthouse CI

	

2–4 h




Reparador de conflictos mediante agentes

	

MergeLoop

	

4–8 h

Renovate tiene aplicación alojada gratuita, Mergify ofrece una modalidad gratuita para proyectos de código abierto y MergeLoop anuncia gratuidad para repositorios públicos. Este último lo probaría primero en un repositorio auxiliar; no lo considero imprescindible. 
GitHub
+2

Repositorios y modalidades consultados el 01/12/2026.

6.4. Supervisor y autorreparación de fallos

El supervisor debería clasificar automáticamente cada fallo antes de decidir qué hacer.

Tipo de fallo

	

Acción automática




Timeout de red o runner

	

Reintentar una vez




Flake de navegador

	

Reintentar el test y registrar incidencia




Libro inválido

	

Aislar el ID y continuar




Fallo que no identifica libro

	

Bisección automática




Regresión de filtros

	

Abrir PR correctiva




Fallo de enlace externo

	

Añadir a cola de revisión




Conflicto de JSON

	

Fusionar por ID, volver a validar




Fallo de despliegue

	

Reintentar el artefacto validado




Regresión generalizada

	

Mantener última versión publicada




Cuota de almacenamiento próxima

	

Ejecutar limpieza y compactación controladas

GitHub CLI ya permite repetir exclusivamente los trabajos fallidos:

Bash
gh run rerun "$RUN_ID" --failed

Playwright dispone de detección de tests inestables y reintentos:

TypeScript
export default defineConfig({
  retries: 1,
  reporter: [["json", {
    outputFile: "test-results.json"
  }]]
});

Usaría el informe para distinguir un fallo reproducible de uno que desaparece al repetir la prueba.

No enviaría automáticamente cualquier fallo al agente de IA. Primero agotaría las reparaciones deterministas. Después, el agente recibe un informe estructurado que contiene el test afectado, el commit, los IDs implicados y la diferencia entre el resultado esperado y el obtenido.

Fuentes: GitHub CLI — rerun, Playwright — retries, consultadas el 01/12/2026.

6.5. La herramienta propia que sí desarrollaría: un coordinador de publicación

Un fichero scripts/publisher.py que controle el estado de cada lote.

Texto sin formato
DISCOVERED
    ↓
VALIDATED
    ↓
PR_OPEN
    ↓
QA_PASSED
    ↓
QUEUED
    ↓
MERGED
    ↓
BUILT
    ↓
DEPLOYED

Estados adicionales:

Texto sin formato
RETRY_PENDING
QUARANTINED
REPAIR_PENDING
DEPLOY_FAILED

Cada ejecución registra:

JSON
{
  "batch_id": "2026-12-01-night-01",
  "state": "QA_PASSED",
  "books_total": 500,
  "books_valid": 497,
  "books_quarantined": 3,
  "retry_count": 0,
  "pr": 1234,
  "source_commit": "abc123"
}

Así evitas perder 497 libros válidos porque fallen tres registros o porque una auditoría de navegador supere su timeout.

Si necesitas que la PR creada por un empleado dispare los workflows posteriores automáticamente, emplearía una GitHub App propia y sus tokens de instalación. El repositorio de create-pull-request documenta específicamente este patrón. 
GitHub
+1

7. Las 10 acciones prioritarias

Esta es la lista que entregaría a tus agentes de programación, ordenada por impacto, urgencia y dependencia técnica.

Progreso del plan
0/10
Trabajo pendiente estimado
46–91 h

1. Eliminar HTML y archivos generados de las PR

P0 · 4–8 h · Riesgo bajo

Elimina conflictos masivos y desacopla datos de publicación.

2. Refactorizar la QA de paridad de filtros

P0 · 4–8 h · Riesgo medio

Sustituye pruebas exhaustivas en navegador por comprobaciones de datos.

3. Migrar portadas a R2

P0 · 5–10 h · Riesgo bajo

Elimina la rotación de repositorios y reduce el peso de imágenes.

4. Preparar alojamiento de HTML escalable

P0 · 6–12 h · Riesgo medio-alto

Evita que el límite de archivos bloquee el crecimiento.

5. Activar Merge Queue y colas de concurrencia

P1 · 2–4 h · Riesgo bajo

Reduce actualizaciones de ramas y cargas pendientes descartadas.

6. Implantar QA estratificada y sharding

P1 · 4–7 h · Riesgo bajo

Mantiene controlado el tiempo de CI pese al crecimiento.

7. Reducir el DOM inicial de los listados

P1 · 4–8 h · Riesgo medio

Mejora la respuesta del navegador y la carga inicial.

8. Actualizar Pagefind y precomputar facetas

P1 · 5–10 h · Riesgo medio

Reduce datos descargados y trabajo de filtrado.

9. Implementar generación incremental Python

P2 · 6–12 h · Riesgo medio

Reconstruye páginas afectadas en lugar del catálogo completo.

10. Desarrollar supervisor y coordinador

P2 · 6–12 h · Riesgo medio

Automatiza reintentos, cuarentenas, reparaciones y publicación.

Copiar plan completo para los agentes
8. Resultado esperado

Estos son los objetivos que fijaría para evaluar el éxito de la transformación. No representan mejoras ya comprobadas en tu repositorio.

Indicador

	

Actualmente

	

Objetivo




Ciclo nocturno completo

	

120–180 min

	

15–30 min




QA de paridad

	

Más de 35 min

	

1–5 min




HTML generado en git

	

Sí

	

No




Portadas en repos rotatorios

	

Sí

	

No




Bloqueo del lote por un libro inválido

	

Posible

	

No




Auditoría exhaustiva

	

Acoplada

	

Independiente




Tarjetas iniciales en listados

	

Sin medir

	

24–36




Escalabilidad prevista

	

Próxima al límite de alojamiento

	

100.000 libros, según espacio y tráfico

Reducción objetivo del ciclo nocturno
Escenario central: 150 minutos frente a 25 minutos

Actualmente

150 min

Arquitectura propuesta

25 min

Reducción objetivo
83 %
Tiempo recuperado por carga
125 min
9. Primera orden que daría a tus agentes

Antes de permitirles modificar toda la arquitectura, les encargaría instrumentar el pipeline existente para obtener mediciones reales.

Bash
# Peso del sitio generado
du -sh dist/

# Número total de archivos
find dist -type f | wc -l

# Número de páginas HTML
find dist -name '*.html' | wc -l

# Peso del índice de búsqueda
du -sh dist/pagefind/

# Tiempo y memoria del generador
/usr/bin/time -v python scripts/build_site.py

También extraería del historial de Actions la duración de cada job para localizar el camino crítico.

Con esa información, los empleados deberían atacar primero la QA de paridad, desacoplar el HTML de las PR y migrar las portadas. Después podrán medir si realmente merece la pena desarrollar la compilación incremental.

Mi decisión final de arquitectura sería:

Texto sin formato
DATOS          → JSON fragmentado en Git
GENERADOR      → Python incremental
BÚSQUEDA       → Pagefind 1.5 o superior
FILTROS        → Índices precomputados
PORTADAS       → WebP + Cloudflare R2
HTML           → Artefactos de Actions / R2
CI             → QA diferencial + Playwright
FUSIONES       → GitHub Merge Queue
DEPENDENCIAS   → Renovate
AUTORREPARACIÓN → Supervisor + agentes
AUDITORÍA      → Programada e independiente

No introduciría una base de datos, un servidor permanente ni otro framework de frontend todavía.

Grado de verificación: he contrastado la documentación y los repositorios públicos mediante búsquedas actuales, sin recurrir a la memoria para determinar sus capacidades. No he inspeccionado ni ejecutado tu repositorio concreto. Las estimaciones de tiempo, los nombres de scripts, los tamaños de las muestras y los objetivos de rendimiento son decisiones técnicas propuestas, pendientes de validar mediante las mediciones anteriores. El coste cero de R2 dependerá del almacenamiento y las operaciones efectivamente consumidos.

El objetivo no debería ser tener más empleados automáticos. Debería ser que cada empleado tenga menos ocasiones de intervenir porque la propia arquitectura resuelve los fallos previsibles.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High