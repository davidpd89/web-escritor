ChatGPT dijo:
Ronda 4 — Sacar el HTML generado de Git

Mi recomendación es conservar los scripts Python, introducir una caché de generación por hash y dejar de versionar todos los artefactos generados. No migraría todavía a otro generador de sitios estáticos.

La investigación realizada el 2 de diciembre de 2026 revela una novedad relevante: Astro 7.2 ya incorpora generación estática incremental real entre ejecuciones de CI. No obstante, sigue siendo experimental. Hugo permite compilaciones parciales mediante segmentos, pero requiere gestionar externamente qué páginas han cambiado. Ninguno de los dos justifica por sí solo reescribir un generador Python que ya funciona. 
Docs
+2

Además, conviene separar cuatro operaciones que ahora parecen formar parte de un mismo proceso:

Actualización y validación de los datos del catálogo.

Regeneración del HTML afectado.

Reconstrucción de Pagefind, índices y sitemap.

Publicación del artefacto completo.

Que cambien 900 libros no significa que deban volver a renderizarse los otros 16.400. Tampoco significa que pueda desplegarse exclusivamente el HTML de esos 900 libros: el resultado publicado debe seguir siendo un sitio completo.

1. Diagnóstico de la situación actual
Ficheros versionados
46.359
Peso del sitio publicado
881 MB
Ficheros de Pagefind
18.834
46,8 % del total desplegado
Crecimiento nocturno
~900
Libros nuevos

El HTML y los índices generados se han convertido en una segunda representación de los datos originales. Git está almacenando tanto la información como el resultado de procesarla.

Los efectos son acumulativos: diffs innecesarios, conflictos entre ramas, clones más pesados, regeneraciones repetidas y una CI que dedica recursos a comprobar cambios derivados.

Hay, además, un problema independiente: sacar el HTML de Git no reduce automáticamente el tamaño del sitio desplegado.

Proyección del tamaño del sitio
Estimación manteniendo el crecimiento de 900 libros diarios y 52 KB adicionales por libro.
Tamaño estimado
Referencia GitHub Pages
500 MB
1 mil MB
1,5 mil MB
2 mil MB
2,5 mil MB
Actual
+3 días
+7 días
+14 días
+21 días
+30 días
Actual: Tamaño estimado 881 MB, Referencia GitHub Pages 1 mil MB
+3 días: Tamaño estimado 1 mil MB, Referencia GitHub Pages 1 mil MB
+7 días: Tamaño estimado 1,2 mil MB, Referencia GitHub Pages 1 mil MB
+14 días: Tamaño estimado 1,5 mil MB, Referencia GitHub Pages 1 mil MB
+21 días: Tamaño estimado 1,9 mil MB, Referencia GitHub Pages 1 mil MB
+30 días: Tamaño estimado 2,3 mil MB, Referencia GitHub Pages 1 mil MB
Proyección matemática, no medición real de builds futuros.

Si el crecimiento se mantiene, el catálogo alcanzaría los 100.000 libros en aproximadamente 92 noches, con un tamaño proyectado superior a 5 GB. La arquitectura de compilación debe diseñarse ya para ese volumen, aunque el alojamiento se resuelva por separado.

2. Las tres soluciones posibles

Característica

	

1. Python + caché hash

	

2. Hugo segmentado

	

3. Astro Content Layer




Coste económico

	

0 €

	

0 €

	

0 €




Adaptación estimada

	

12–20 h

	

30–50 h

	

40–65 h




Riesgo de migración

	

Bajo

	

Medio

	

Medio-alto




Renderizado incremental

	

Sí, propio

	

Por segmentos

	

Sí, experimental




Caché entre ejecuciones CI

	

Sí

	

Sí, gestionada externamente

	

Sí, integrada




Paridad exacta del HTML

	

Muy fácil

	

Laboriosa

	

Laboriosa




Evidencia a 100.000 páginas

	

Pendiente de benchmark propio

	

Benchmark público

	

Sin verificar para SSG incremental




Reutilización del código actual

	

Muy alta

	

Media-baja

	

Media-baja




Prioridad

	

P0

	

P2

	

P2

Las horas son estimaciones de ingeniería para tu arquitectura, incluyendo integración, pruebas y despliegue. No son mediciones sobre el repositorio.

Solución 1. Mantener Python y añadir una caché incremental por hash
Recomendada
12–20 horas · Riesgo bajo · 0 €

Es la solución que menos piezas modifica y la que permite mantener exactamente el HTML actual, incluidos los metadatos SEO, los enlaces internos y el marcado de Pagefind.

La idea es sencilla: convertir cada ficha en una unidad de compilación independiente. Si sus datos efectivos y sus dependencias no han cambiado, se reutiliza el HTML anterior.

Repositorios y referencias comprobados:

Proyecto

	

Qué aprovechar

	

Fecha




pydoit/doit

	

Dependencias, hashes y ejecución selectiva de tareas Python

	

Consultado 02/12/2026




Nikola

	

Generador Python con reconstrucción incremental mediante doit

	

Publicación del 17/05/2025




actions/cache

	

Persistencia de resultados entre runners

	

Consultado 02/12/2026




Documentación de doit

	

Gestión de dependencias y archivos de salida

	

Consultado 02/12/2026

Nikola constituye un precedente real de generación estática incremental en Python. No necesitas instalarlo ni migrar a él: interesa su arquitectura de dependencias. 
GitHub
+2

Como referencia adicional, este sitio de Jayanth Katta documenta una arquitectura de páginas generadas desde datos mediante Python y publicadas en GitHub Pages. Es un caso real, aunque no he podido verificar que alcance 100.000 páginas. 
Jayanth Katta

Arquitectura propuesta

Git — fuentes versionadas

Python · plantillas · CSS · JS · 64 JSON · contratos

Planificador incremental

Hash de datos + dependencias + versión del renderizador

Sin cambios

Recuperar HTML de caché

Con cambios

Renderizar con Python

dist/

Ensamblar todas las fichas, índices, sitemap y Pagefind

Contratos y pruebas

Paridad · integridad · SEO · enlaces

GitHub Pages

Artefacto completo

Cloudflare Workers

Artefacto fragmentado
Qué debe seguir versionado

Archivo o directorio

	

Git




Scripts Python

	

Sí




Plantillas HTML originales

	

Sí




CSS y JavaScript fuente

	

Sí




64 fragmentos JSON del catálogo

	

Sí




Tests y contratos

	

Sí




Configuraciones Wrangler

	

Sí




HTML generado de fichas

	

No




Índices y páginas de categorías generados

	

No




Sitemap generado

	

No




Fragmentos Pagefind

	

No




Manifiesto de caché

	

No




Directorio dist/

	

No

Conservaría inicialmente los 64 JSON. Un catálogo de 48 MB ya troceado no justifica introducir otra base de datos o servicio externo durante esta migración.

Cómo funcionaría la regeneración
Simulador de generación incremental
Fichas totales

17.300

Fichas nuevas o modificadas

900

● Reutilizadas
16.400
● Renderizadas
900
Reducción teórica de operaciones de renderizado de fichas
94,80%
No incluye Pagefind, transferencia de caché, páginas agregadas ni pruebas.

El ahorro no depende únicamente de cuántos libros cambien. Si se modifica la plantilla común, todas las fichas afectadas deben regenerarse. Lo mismo sucede con cambios globales que afecten a los enlaces, metadatos o lecturas afines.

Código base del motor incremental

Archivo propuesto: scripts/incremental_build.py.

Python
Ejecutar
import hashlib
import json
import shutil
from pathlib import Path




def digest(value):
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()




def build_pages(pages, render, version, out, cache):
    out, cache = Path(out), Path(cache)


    cache.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)


    keep, seen = set(), set()
    hits = misses = 0


    for rel, context in pages:
        rel = Path(rel)


        if (
            rel.is_absolute()
            or ".." in rel.parts
            or rel in seen
        ):
            raise ValueError(f"Ruta inválida: {rel}")

Código probado durante esta investigación

He ejecutado este núcleo en Python con cuatro pruebas funcionales:

Prueba

	

Resultado




Primera generación sin caché

	

Correcto




Segunda generación sin cambios

	

Correcto




Eliminación y adición de fichas

	

Correcto




Invalidación por cambio de renderizador

	

Correcto

Para integrarlo, render() debe ser tu función de generación actual y context debe contener todos los datos que influyan en el HTML. El directorio dist/ debe empezar vacío en cada compilación.

La variable version debe incorporar un hash de las plantillas, scripts de renderizado, configuración y dependencias relevantes.

Invalidación inteligente de dependencias

Este es el aspecto que determinará si el sistema resulta fiable.

Cambio

	

Regeneración necesaria




Nuevo libro

	

Nueva ficha y páginas agregadas afectadas




Cambio de descripción

	

Ficha afectada




Cambio de portada

	

Fichas y listados que la muestran




Cambio de género

	

Ficha y categorías afectadas




Eliminación de libro

	

Retirar ficha y actualizar referencias




Cambio de plantilla común

	

Todas las fichas dependientes




Cambio de CSS externo

	

CSS, salvo que cambien las referencias HTML




Cambio de lecturas afines

	

Fichas que incluyan los libros afectados




Cambio de algoritmo de recomendaciones

	

Fichas cuyo resultado efectivo cambie

No utilizaría únicamente el ISBN o la fecha de modificación como clave de caché. Tampoco el hash del JSON completo, porque cualquier modificación invalidaría todo el catálogo.

El hash debe representar los datos que recibe efectivamente cada plantilla.

Solución 2. Hugo con compilación segmentada
Alternativa de rendimiento
30–50 horas · Riesgo medio · 0 €

Hugo es la opción más interesante si el generador Python termina convirtiéndose en un cuello de botella a medida que crezca el catálogo.

Tiene un mecanismo de compilación por segmentos que permite seleccionar grupos concretos de contenido. Es importante distinguirlo de una caché incremental automática: necesitas determinar externamente qué segmentos reconstruir.

Repositorios y referencias comprobados:

Recurso

	

Utilidad

	

Fecha




gohugoio/hugo

	

Generador principal

	

Activo en 2026




Configure segments

	

Compilaciones parciales

	

Consultado 02/12/2026




hugo-theme-ledger

	

Benchmark de grandes catálogos con Pagefind

	

Consultado 02/12/2026




Debate sobre sitios de 100.000 páginas

	

Experiencias y respuestas del desarrollador de Hugo

	

19/07/2025

Benchmark real localizado

El repositorio hugo-theme-ledger publica pruebas reproducibles con contenido sintético, taxonomías, paginación y búsquedas mediante Pagefind.

Hugo: rendimiento publicado por hugo-theme-ledger
Máquina de 8 núcleos, 62 GB de RAM y almacenamiento NVMe.

10.000 contenidos

23,7 s

25.000 contenidos

58,3 s

100.000 contenidos

5 min 5 s

200.000 contenidos

10 min 31 s

500.000 contenidos

80 min 20 s

RAM máxima a 100.000 contenidos
3,7 GB
HTML producido en esa prueba
118.256
Fuente: PERFORMANCE.md del repositorio. Los tiempos no son directamente trasladables a GitHub Actions.
GitHub
+1

Es la evidencia a gran escala más útil que he localizado para esta ronda. No obstante, se trata de un benchmark con datos sintéticos, no de un catálogo editorial en producción.

Cómo adaptarlo al catálogo

Mantendrías Python para consultar las APIs, limpiar los registros, clasificarlos y calcular recomendaciones. Hugo se encargaría exclusivamente de transformar los registros procesados en HTML.

Una posible estructura interna:

Texto sin formato
data/
  catalogue/
    00.json
    01.json
    ...
content/
  libros/
    00/
    01/
    ...
layouts/
  libros/
    single.html

Python convertiría los registros en documentos de contenido para Hugo. Cada documento tendría una URL explícita idéntica a la existente.

Ejemplo de front matter:

YAML
---
title: "Título del libro"
url: "/recomendaciones/slug-original/"
isbn: "9780000000000"
type: "libros"
---

Los segmentos serían internos. El visitante nunca tendría que conocer el prefijo del fragmento al que pertenece una ficha.

Hugo permite seleccionar segmentos de la siguiente manera:

Bash
hugo build --renderSegments shard00,shard17

Documentación oficial: configuración de segmentos.

En tu caso, Python generaría la configuración de los segmentos afectados, mientras que la CI recuperaría la salida anterior, sustituiría los segmentos correspondientes y reconstruiría los agregados globales.

Un inconveniente: si los 900 libros nuevos se reparten uniformemente por los 64 fragmentos, probablemente todos los fragmentos se verían afectados cada noche. Por tanto, segmentar exclusivamente por los 64 JSON actuales no proporcionaría un incremental eficaz.

Para Hugo, elegiría segmentos por lotes de incorporación o conjuntos explícitos de rutas modificadas.

Riesgo principal: trasladar a las plantillas de Hugo toda la lógica que actualmente produce HTML válido en Python. También habría que controlar expresamente las páginas eliminadas y las taxonomías que dependen de varios segmentos.

Solución 3. Astro 7 con Content Layer y generación incremental
Alternativa de evolución
40–65 horas · Riesgo medio-alto · 0 €

Aquí sí hay una diferencia importante respecto a Astro de 2025.

Desde Astro 7.2, la opción experimental.incrementalBuild permite recuperar HTML de compilaciones anteriores cuando no han cambiado los datos ni las dependencias de una página dinámica estática. 
Docs
+1

Repositorios y referencias comprobados:

Recurso

	

Utilidad

	

Fecha




withastro/astro

	

Generador principal

	

Activo en 2026




Incremental static builds

	

API oficial de caché incremental

	

Consultado 02/12/2026




Propuesta original

	

Diseño del sistema incremental

	

02/07/2026




Astro 7.0

	

Mejoras de rendimiento en sitios grandes

	

2026




Race Rewind

	

Experiencia real con millones de rutas

	

26/06/2026

Qué evidencia existe sobre grandes sitios

La documentación de Astro 7 publica una comparación sobre su propio sitio de documentación, con aproximadamente 6.313 páginas:

Compilación de docs.astro.build
Benchmark oficial de Astro 7.0, 2026.

Astro anterior

114,54 s

Astro 7

73,53 s

Mejora aproximada del 35,8 % en esa prueba.
Astro

Existe también el caso de Race Rewind, un sitio de estadísticas históricas con más de un millón de rutas posibles. Su autor explica que la generación estática completa resultaba demasiado costosa y que recurrió a renderizado bajo demanda.

No sería correcto presentar ese proyecto como prueba de que Astro puede regenerar incrementalmente un millón de páginas estáticas en GitHub Actions. 
Philipp's Blog

Cómo implementarlo

astro.config.mjs:

JavaScript
import { defineConfig } from "astro/config";

export default defineConfig({
  output: "static",

  build: {
    format: "directory",
    concurrency: 1
  },

  experimental: {
    incrementalBuild: true
  }
});

Ejemplo de ruta:

src/pages/recomendaciones/[slug].astro

astro
---
import { getCollection } from "astro:content";
import BookLayout from "../../layouts/BookLayout.astro";

export async function getStaticPaths() {
  const books = await getCollection("books");

  return books.map((entry) => ({
    params: {
      slug: entry.data.slug
    },
    props: {
      book: entry.data
    },
    cacheKey: String(entry.digest)
  }));
}

const { book } = Astro.props;
---

<BookLayout book={book} />

El cargador de contenido tendría que leer los 64 JSON y proporcionar un digest individual y estable para cada libro, incluyendo sus dependencias efectivas.

En GitHub Actions:

YAML
- name: Restore Astro incremental cache
  uses: actions/cache/restore@v5
  with:
    path: node_modules/.astro
    key: astro-v1-${{ github.run_id }}
    restore-keys: |
      astro-v1-

- name: Build
  run: npm run build

- name: Save Astro incremental cache
  uses: actions/cache/save@v5
  with:
    path: node_modules/.astro
    key: astro-v1-${{ github.run_id }}

Astro recupera automáticamente las páginas válidas de su caché. También elimina de la salida las rutas que han dejado de existir.

Para una reconstrucción completa:

Bash
npx astro build --force
Por qué no migraría todavía

Durante agosto y septiembre de 2026 se han documentado incidencias específicas del sistema incremental:

#17614 — Caché incremental no reutilizada.

#17974 — CSS desactualizado al modificar parciales Sass.

#18058 — Compilaciones CI que no recuperan páginas.

#17704 — Referencias CSS ausentes en páginas recuperadas, con corrección comprobada en una compilación del proyecto.

Algunas incidencias ya cuentan con correcciones. No obstante, son evidencia de que se trata de una funcionalidad relativamente reciente. Además, la documentación actual indica que la caché incremental se desactiva cuando la concurrencia de compilación supera 1. 
GitHub
+4

Para un proyecto nuevo consideraría Astro. Para tu catálogo ya construido y con casi 19.000 páginas HTML, no asumiría ahora el coste de sustituir toda la generación.

3. Comparativa completa: Python, Hugo, Astro, Eleventy y Zola

Eleventy y 11ty son el mismo generador. No deben contabilizarse como dos alternativas diferentes.

Funcionalidad

	

Python propio

	

Hugo

	

Astro 7

	

Eleventy 3

	

Zola




Lenguaje

	

Python

	

Go

	

JS/TS

	

JS/TS

	

Rust




Compilación completa rápida

	

Por medir

	

Sí

	

Sí

	

Sí

	

Sí




Incremental entre runners

	

Propio

	

Externo

	

Integrado

	

Parcial, requiere integración

	

Sin verificar




Hash por ficha

	

Sí

	

Externo

	

Sí

	

Externo

	

Sin verificar




Aprovecha los JSON actuales

	

Directamente

	

Con adaptación

	

Con loader

	

Con adaptación

	

Con adaptación




Conserva las plantillas actuales

	

Sí

	

No

	

No

	

Parcialmente

	

No




Evidencia pública a 100k comparable

	

No localizada

	

Sí

	

No localizada

	

No localizada

	

No localizada

Eleventy (11ty). Es un candidato técnicamente interesante porque permite controlar bien el HTML y ofrece compilaciones parciales:

Bash
npx @11ty/eleventy --incremental=src/libro.md

El problema es que tus datos están centralizados en 64 JSON, no en un documento independiente por libro. Necesitarías una capa adicional que traduzca los cambios de cada registro en dependencias de las plantillas correspondientes, gestione eliminaciones y recupere la salida previa.

Referencias: repositorio activo, documentación incremental, gestión de dependencias y Eleventy 3.1.7, 15/10/2026. 
Eleventy
+2

Zola. Resulta atractivo por su velocidad y simplicidad como ejecutable único. Sin embargo, no he encontrado evidencia suficientemente sólida de una compilación de producción incremental persistente por ficha, comparable a la que necesitas.

Referencias: repositorio Zola, CLI oficial y changelog de septiembre de 2026. 
GitHub
+2

Un benchmark reciente, publicado el 5 de noviembre de 2026, compara Hugo, Zola, Eleventy, Astro y otros generadores, aunque solo alcanza 10.000 páginas:

Static Site Generator Benchmark — seite. 
seite

No utilizaría esos resultados para extrapolar directamente tiempos a 100.000 páginas.

4. Pagefind: tratamiento separado del HTML

Este es probablemente el segundo punto más importante de la migración.

Aunque consigas reducir un 95 % las operaciones de renderizado, Pagefind sigue necesitando construir un índice que represente el conjunto de páginas publicadas.

No se puede asumir que pasarle únicamente las 900 fichas nuevas actualizará correctamente el índice existente.

Novedades verificadas en Pagefind durante 2026

Pagefind 1.5 introdujo mejoras relevantes en velocidad de indexación, determinismo y reutilización de fragmentos.

Mejora

	

Aplicación




Índices más compactos

	

Menor tamaño publicado




Mejor determinismo de nombres

	

Menos cambios innecesarios




Reutilización de archivos existentes

	

Menor escritura en compilaciones posteriores




API Python

	

Integración directa con el generador




Combinación de varios índices

	

Posibilidad de indexación segmentada

Fuentes:

Pagefind 1.5.0 — 06/04/2026, Pagefind 1.5.2 — 12/04/2026, changelog actualizado. 
GitHub
+2

Mantendría inicialmente un único índice lógico de Pagefind, aunque físicamente continúes distribuyéndolo entre varios Workers.

Bash
npx pagefind --site dist

Si el catálogo crece hasta 100.000 libros, estudiaría la API oficial de combinación de índices:

JavaScript
const pagefind = await import(
  "/pagefind/pagefind.js"
);

await pagefind.mergeIndex(
  "/search-shards/01/pagefind"
);

await pagefind.mergeIndex(
  "/search-shards/02/pagefind"
);

const results = await pagefind.search(
  "fantasía épica"
);

Documentación: Searching multiple sites y API Python. 
Pagefind
+1

Esto permitiría investigar la reconstrucción independiente de índices históricos y recientes. Sin embargo, la equivalencia del ranking, facetas y experiencia de búsqueda con tu catálogo actual está sin verificar.

No introduciría ese cambio en la misma PR que elimina el HTML de Git.

5. GitHub Actions: construir una vez y desplegar el resultado

Las tres soluciones anteriores pueden utilizar exactamente la misma arquitectura de publicación.

El generador produce dist/, se ejecutan los contratos y posteriormente se utiliza ese resultado para los dos destinos.

Workflow de referencia

Archivo propuesto: .github/workflows/build-deploy.yml.

YAML
name: Build and Deploy Catalogue

on:
  push:
    branches: [main]
  workflow_dispatch:

concurrency:
  group: catalogue-production
  cancel-in-progress: false

permissions:
  contents: read

jobs:
  build:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v6

      - uses: actions/setup-python@v6
        with:
          python-version: "3.12"

      - uses: actions/setup-node@v6
        with:
          node-version: "24"

      - name: Restore HTML cache
        uses: actions/cache/restore@v5
        with:
          path: .build-cache/html
          key: html-v1-${{ github.run_id }}-${{ github.run_attempt }}
          restore-keys: |
            html-v1-

      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          npm ci

      - name: Generate complete site
        run: |
          rm -rf dist
          python scripts/build_site.py \
            --output dist \
            --incremental

      - name: Generate search index
        run: npx --no-install pagefind --site dist

      - name: Validate generated site
        run: python scripts/validate_site.py dist

      - name: Save HTML cache
        uses: actions/cache/save@v5
        with:
          path: .build-cache/html
          key: html-v1-${{ github.run_id }}-${{ github.run_attempt }}

      - name: Prepare deployment artifact
        run: tar -czf site.tar.gz -C dist .

      - name: Upload reusable site
        uses: actions/upload-artifact@v7
        with:
          name: complete-site
          path: site.tar.gz
          retention-days: 2
          compression-level: 0

  deploy-pages:
    needs: build
    runs-on: ubuntu-latest

    permissions:
      pages: write
      id-token: write

    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}

    steps:
      - uses: actions/download-artifact@v4
        with:
          name: complete-site

      - run: |
          mkdir dist
          tar -xzf site.tar.gz -C dist

      - uses: actions/configure-pages@v5

      - uses: actions/upload-pages-artifact@v4
        with:
          path: dist

      - name: Deploy
        id: deployment
        uses: actions/deploy-pages@v4

  deploy-cloudflare:
    needs: build
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v6

      - uses: actions/setup-node@v6
        with:
          node-version: "24"

      - uses: actions/download-artifact@v4
        with:
          name: complete-site

      - run: |
          mkdir dist
          tar -xzf site.tar.gz -C dist

      - name: Split static assets
        run: |
          python scripts/split_workers.py \
            --source dist

      - name: Deploy Workers
        env:
          CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
          CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
        run: |
          npm ci
          bash scripts/deploy_workers.sh

Los nombres de scripts y argumentos son interfaces propuestas: deben conectarse con tus scripts reales. Este workflow no ha sido ejecutado contra tu repositorio.

Fuentes oficiales comprobadas el 02/12/2026:

GitHub Pages custom workflows, actions/deploy-pages, actions/upload-pages-artifact, actions/cache y Wrangler Action. 
GitHub Docs
+4

Caché frente a artefacto

No deben confundirse.

	

Caché

	

Artefacto




Finalidad

	

Acelerar compilaciones futuras

	

Publicar una compilación concreta




Contenido

	

HTML reutilizable

	

Sitio completo validado




Identificador

	

Clave de caché

	

Ejecución o commit




Si desaparece

	

Reconstrucción completa

	

Volver a construir o recuperar otra versión




Es fuente de verdad

	

No

	

Resultado de una versión concreta

La clave de caché debe renovarse en cada ejecución y recuperar la versión disponible más reciente mediante restore-keys.

Usar siempre una clave fija impediría actualizar correctamente una caché ya existente.

Documentación: GitHub dependency caching. 
GitHub Docs

6. Publicación incremental en Cloudflare Workers

Aquí ya tienes parte del trabajo resuelto.

Wrangler utiliza manifiestos de recursos identificados mediante hashes. Esto permite determinar qué contenidos necesitan enviarse y cuáles ya están disponibles en Cloudflare.

Puedes proporcionar a Wrangler el conjunto completo de archivos de un fragmento sin que necesariamente tenga que volver a transmitir todos sus contenidos. 
Cloudflare Workers docs
+1

Bash
npx wrangler deploy \
  --config workers/core/wrangler.jsonc

npx wrangler deploy \
  --config workers/pagefind-00/wrangler.jsonc

Fuentes oficiales:

Workers Static Assets — actualizada el 30/11/2026, Direct Uploads y código fuente de Wrangler.

Optimización adicional

Generaría un manifiesto SHA-256 independiente para cada Worker:

JSON
{
  "core": "sha256-del-conjunto-core",
  "books-00": "sha256-del-fragmento-00",
  "books-01": "sha256-del-fragmento-01",
  "pagefind-00": "sha256-del-indice-00"
}

Si coincide con el manifiesto de la última publicación satisfactoria, se omite su despliegue.

No obstante, hay que conservar por separado el manifiesto de lo generado y el de lo efectivamente publicado. Si un Worker falla durante un despliegue, no puede darse por actualizado.

También ampliaría el particionado a las fichas HTML. No basta con fragmentar Pagefind: el núcleo podría superar por sí solo los 20.000 archivos.

El orden de despliegue debería ser: primero fragmentos nuevos y actualizados; después metadatos de búsqueda, índices y router principal. Cuando se sustituyan fragmentos referenciados por una versión anterior, conservaría temporalmente ambas generaciones para evitar respuestas 404 durante la transición.

7. Migración sin romper URLs ni SEO

No quitaría los archivos generados de Git hasta comprobar que el nuevo sistema produce exactamente el mismo sitio con los mismos datos.

Fase 1. Compilación paralela

Durante varias ejecuciones existirían dos salidas:

Texto sin formato
baseline/
    Sitio generado por el sistema actual

dist/
    Sitio generado por el nuevo sistema

Ambos deben usar:

El mismo commit de datos.

La misma versión del código.

Las mismas plantillas.

Las mismas dependencias.

La misma fecha lógica de compilación.

Ninguna consulta externa diferente entre compilaciones.

Esto permite distinguir las diferencias introducidas por el generador de las provocadas por cambios del catálogo.

Fase 2. Comparación exacta mediante hashes

Archivo propuesto: scripts/compare_builds.py.

Python
Ejecutar
import hashlib
import sys
from pathlib import Path




def manifest(root):
    root = Path(root)


    return {
        p.relative_to(root).as_posix():
        hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*.html")
    }




old = manifest(sys.argv[1])
new = manifest(sys.argv[2])


removed = sorted(old.keys() - new.keys())
added = sorted(new.keys() - old.keys())


changed = sorted(
    path
    for path in old.keys() & new.keys()
    if old[path] != new[path]
)


print("Old:", len(old))
print("New:", len(new))
print("Removed:", len(removed))
print("Added:", len(added))
print("Changed:", len(changed))


for path in removed[:20]:
    print("REMOVED:", path)



Ejecución:

Bash
python scripts/compare_builds.py baseline dist

Para la solución Python, el objetivo inicial debe ser la paridad byte a byte.

Para Hugo o Astro, si cambia el formato del HTML sin cambiar su contenido efectivo, añadiría una segunda comparación basada en DOM, metadatos y datos estructurados.

Fase 3. Contratos SEO obligatorios
Contrato de paridad de migración
0/12
Mismas URLs públicas y códigos HTTP
Mismos títulos y metadescripciones
Mismos canonical y robots
Mismos H1 y contenido editorial
Mismos datos estructurados JSON-LD
Mismos enlaces internos y afiliados
Mismas imágenes y atributos alt
Mismos elementos indexados por Pagefind
Mismo conjunto de URLs del sitemap
Ausencia de nuevos enlaces rotos
Sin cambios accidentales de barra final o extensión
Paridad entre GitHub Pages y Cloudflare

Google documenta específicamente las migraciones de infraestructura sin cambios de URL. No es necesario crear redirecciones nuevas ni solicitar un cambio de dirección cuando se mantiene exactamente la dirección pública de cada página.

Fuente: Google Search Central — Changing Your Web Hosting and SEO, consultada el 02/12/2026. 
Google for Developers

Para cuando alcances los 100.000 libros, el generador del sitemap también deberá producir varios archivos y un índice que los agrupe.

Documentación oficial de sitemaps de Google. 
Google for Developers

Fase 4. Eliminar los generados de Git

Una vez validado el nuevo workflow, añadiría a .gitignore:

gitignore
/dist/
/.build-cache/
/.build-reports/
/.worker-dist/

Los directorios generados antiguos también deben dejar de versionarse.

Ejemplo, suponiendo que solo contengan archivos derivados:

Bash
git rm -r --cached recomendaciones/
git rm -r --cached pagefind/
git rm --cached sitemap.xml

Las rutas concretas deben contrastarse antes con la estructura real del repositorio para no retirar páginas escritas manualmente.

Documentación oficial de git rm. 
git-rm Documentation

Esta operación reduce el árbol actual y los futuros diffs, pero no elimina los archivos generados del historial anterior.

No reescribiría el historial de Git durante esta primera migración. Es una actuación independiente que no necesitas para empezar a obtener beneficios.

8. Benchmark reproducible antes de elegir generador

La investigación no ha encontrado un benchmark público reciente que compare los cinco generadores con 100.000 fichas editoriales, taxonomías, enlaces cruzados, Pagefind y caché persistente bajo las mismas condiciones.

Por eso construiría una prueba específica usando tu plantilla real y ejecutándola en ubuntu-latest.

Escenario

	

Fichas

	

Cambios




A. Catálogo actual, compilación fría

	

17.300

	

Todas




B. Catálogo actual, caché caliente

	

17.300

	

0




C. Carga nocturna típica

	

18.200

	

900 nuevas




D. Cambio editorial pequeño

	

18.200

	

100 modificadas




E. Escalabilidad, compilación fría

	

100.000

	

Todas




F. Escalabilidad, incremental

	

100.000

	

900 modificadas o nuevas




G. Invalidación global

	

100.000

	

Plantilla común

Medición:

Bash
/usr/bin/time -v \
  python scripts/build_site.py \
    --output dist \
    --incremental

Equivalentes:

Bash
/usr/bin/time -v hugo build

/usr/bin/time -v npx astro build

/usr/bin/time -v npx @11ty/eleventy

/usr/bin/time -v zola build

Separaría las mediciones de renderizado, recuperación de caché, escritura de archivos, Pagefind, compresión y publicación.

Objetivos técnicos propuestos

Métrica

	

Objetivo




Renderizados sin cambios

	

0




Reutilización actual con 900 cambios

	

~95 %




Reutilización a 100k con 900 cambios

	

99,1 %




HTML diferente sin causa

	

0




URLs perdidas accidentalmente

	

0




Archivos derivados añadidos a las PR de datos

	

0




Ahorro de tiempo total

	

Por medir

El porcentaje de reutilización no equivale al ahorro de tiempo total del workflow. Esa distinción es importante porque tu CI de una hora incluye decenas de comprobaciones que seguirán ejecutándose mientras no se rediseñen por separado.

9. Recomendación final ordenada por impacto y esfuerzo

P0

Dejar de versionar HTML, sitemap y Pagefind

3–5 h
Impacto
Esfuerzo

P0

Añadir caché Python por hash y dependencias

4–7 h
Impacto
Esfuerzo

P0

Publicar desde un artefacto común

2–3 h
Impacto
Esfuerzo

P0

Implementar contratos de paridad

3–5 h
Impacto
Esfuerzo

P1

Evaluar actualización de Pagefind

2–4 h
Impacto
Esfuerzo

P1

Evitar despliegues de Workers sin cambios

3–5 h
Impacto
Esfuerzo

P1

Benchmark de catálogo a 100.000 libros

3–5 h
Impacto
Esfuerzo

P2

Migración a Hugo, solo si Python no escala

30–50 h
Impacto
Esfuerzo

P2

Migración a Astro, si se rediseña la web

40–65 h
Impacto
Esfuerzo
Resultado esperado de la primera intervención
Coste económico
0 €
Trabajo estimado P0
12–20 h
Reducción teórica de renderizados nocturnos
~95 %
Archivos HTML generados por PR de datos
0

Decisión arquitectónica: Git debe contener los ingredientes, no el producto compilado. Los 64 JSON, los scripts y las plantillas constituyen la fuente de verdad. El HTML, los sitemaps y Pagefind deben tratarse como resultados reproducibles y desechables de la compilación.

No cambiaría simultáneamente el generador, el almacenamiento de los datos, el buscador y el alojamiento. Complicaría considerablemente la detección de regresiones.

Primero Python incremental. Después, publicación por artefactos. Finalmente, optimización de Pagefind y medición a 100.000 libros. Hugo queda como alternativa si los resultados demuestran que realmente lo necesitas.

Estado de verificación: documentación y repositorios externos consultados; núcleo de caché Python probado localmente; tiempos de adaptación estimados; workflow completo, paridad de tu sitio y rendimiento a 100.000 libros pendientes de ejecución sobre el proyecto real. No he publicado ni modificado nada en GitHub ni en ningún servicio externo.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High