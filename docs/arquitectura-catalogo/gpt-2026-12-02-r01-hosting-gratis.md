ChatGPT dijo:
Ronda 1 — Arquitectura de hosting gratuito para 300.000 fichas

Investigación: 2 de diciembre de 2026. Fuentes contrastadas con documentación oficial, cambios recientes de los proveedores y repositorios públicos.

1. Diagnóstico: cuánto margen queda realmente

El problema no es que el catálogo tenga demasiados libros. Es que la arquitectura actual multiplica el número de ficheros, el almacenamiento, el trabajo de generación y el volumen de cada despliegue a medida que crece el catálogo.

Hay que separar cuatro elementos: datos originales, presentación HTML, índice de búsqueda y distribución pública. No tienen por qué compartir el mismo sistema de almacenamiento ni el mismo ciclo de despliegue.

GitHub Pages
88,1 %
881 MB de 1.000 MB
Ficheros desplegados
40.207

201 % de la capacidad de un Worker

20.000 ficheros por versión
Crecimiento mensual estimado
27.000
Libros nuevos cada 30 días
Peso de los datos originales
48 MB
Frente a 881 MB del sitio generado
Proyección manteniendo la arquitectura actual

Tomando tus estimaciones de 52 KB por libro, 900 incorporaciones diarias y la relación actual entre ficheros y libros:

Libros

	

Ficheros estimados

	

Tamaño

	

Plazo




17.300

	

40.207

	

881 MB reales

	

Actual




20.000

	

46.482

	

1,04 GB

	

3 días




50.000

	

116.205

	

2,6 GB

	

36 días




100.000

	

232.410

	

5,2 GB

	

92 días




200.000

	

464.821

	

10,4 GB

	

203 días




300.000

	

697.231

	

15,6 GB

	

314 días

Sitio generado
Capacidad gratuita R2
Capacidad GitHub Pages
0 GB
5 GB
10 GB
15 GB
20 GB
17300
92,300
167,300
242,300
300000
17300: Sitio generado 0,9 GB, Capacidad gratuita R2 10 GB, Capacidad GitHub Pages 1 GB
50000: Sitio generado 2,6 GB, Capacidad gratuita R2 10 GB, Capacidad GitHub Pages 1 GB
100000: Sitio generado 5,2 GB, Capacidad gratuita R2 10 GB, Capacidad GitHub Pages 1 GB
200000: Sitio generado 10,4 GB, Capacidad gratuita R2 10 GB, Capacidad GitHub Pages 1 GB
300000: Sitio generado 15,6 GB, Capacidad gratuita R2 10 GB, Capacidad GitHub Pages 1 GB

Son proyecciones lineales, no mediciones futuras. El tamaño real dependerá del contenido incorporado y del comportamiento de Pagefind.

GitHub Pages podría quedarse sin capacidad en aproximadamente tres cargas nocturnas. Publicar desde un artefacto en lugar de versionar el HTML mejorará Git y la CI, pero no elimina el límite de almacenamiento del sitio publicado. 
GitHub Docs
+1

2. Límites actuales de los alojamientos gratuitos

Las fechas indicadas corresponden a la actualización de la fuente cuando está disponible. En los demás casos, la documentación se ha consultado el 02/12/2026.

Alojamiento

	

Ficheros

	

Almacenamiento y tamaño

	

Tráfico gratuito




Cloudflare Workers Static Assets

	

20.000 por Worker; 100 Workers por cuenta

	

25 MiB por fichero

	

Estáticos ilimitados; 100.000 peticiones diarias al código Worker




Cloudflare Pages

	

20.000 por proyecto; 100 proyectos

	

25 MiB por fichero

	

Estáticos ilimitados; Functions comparten cuota Workers




Cloudflare R2 Standard

	

Sin límite numérico de objetos publicado

	

10 GB-mes; hasta 4,995 TiB por objeto

	

10 M de operaciones de clase B y 1 M de clase A al mes; transferencia gratuita




GitHub Pages

	

Sin límite numérico publicado

	

1 GB por sitio

	

100 GB/mes, límite flexible




Netlify Free

	

Sin límite total; 54.000 por directorio

	

Sin máximo agregado confirmado

	

300 créditos mensuales compartidos




Vercel Hobby

	

15.000 ficheros fuente vía CLI; sin máximo de ficheros generados durante el build

	

100 MB de fuentes vía CLI; 10 GB de almacenamiento de despliegues

	

100 GB y 1 M de peticiones CDN al mes




Firebase Hosting Spark

	

Sin límite numérico total confirmado

	

10 GB por proyecto; 2 GB por fichero

	

10 GB/mes




Render Hobby

	

Sin límite numérico confirmado

	

Máximo agregado sin verificar

	

5 GB/mes




Surge Free

	

Sin límite numérico confirmado

	

Máximo agregado sin verificar

	

Cuota numérica sin verificar

Fuentes oficiales y particularidades

Cloudflare Workers

Límites oficiales · Facturación de Static Assets

Documentación de noviembre de 2026. Los ficheros estáticos no consumen la cuota de ejecución cuando se sirven directamente. El código dispone de 10 ms de CPU por petición y 128 MB de memoria. 
Cloudflare Workers docs
+1

Cloudflare Pages

Límites oficiales — 28/11/2026.

500 compilaciones mensuales, una simultánea y 20 minutos por compilación. El aumento a 100.000 ficheros anunciado el 23/01/2026 no se aplica al plan gratuito. 
Cloudflare Pages docs
+1

Cloudflare R2

Precios — 30/10/2026. Límites técnicos.

Es almacenamiento de objetos, no un alojamiento limitado por el número de páginas. Superar la cuota gratuita genera consumo facturable. 
Cloudflare R2 docs
+1

GitHub Pages

Límites oficiales — consulta 02/12/2026.

Tiempo máximo de despliegue de 10 minutos. Las publicaciones mediante workflows personalizados no están sujetas al límite ordinario de 10 compilaciones por hora. 
GitHub Docs

Netlify

Precios · Consumo de créditos · Límites de despliegue.

Documentación actualizada entre septiembre y noviembre de 2026. Cada despliegue de producción consume 15 créditos; cada GB transferido, 20; cada 10.000 peticiones, 2. 
Netlify Docs
+2

Vercel

Límites — 03/02/2026. Almacenamiento Hobby — 16/09/2026. Cuotas CDN.

Compilación máxima de 45 minutos. La opción --archive=tgz permite superar el límite numérico de ficheros fuente, pero no resuelve por sí sola el almacenamiento. 
vercel.com
+2

Firebase Hosting

Cuotas oficiales — 01/12/2026.

El almacenamiento de despliegues anteriores también debe controlarse. Permite limitar las versiones conservadas. 
firebase.google.com

Render

Precios · Cuotas de transferencia · Cambio de precios de 2026.

Desde agosto de 2026, la cuota Hobby es de 5 GB mensuales. Es importante no utilizar comparativas antiguas que reflejen las condiciones anteriores. 
Render Docs
+1

Surge

Precios oficiales — consulta 02/12/2026.

Publicación ilimitada anunciada, pero sin garantías cuantitativas verificadas para un catálogo de varios cientos de miles de archivos. No lo elegiría como alojamiento principal. 
Surge

Cuando indico que un límite no está publicado o verificado, no significa que sea ilimitado.

Por qué descartaría Netlify para tu carga nocturna
Simulador del plan gratuito Netlify

Despliegues mensuales

10
0
30
60

Peticiones HTTP mensuales

100.000

Créditos consumidos antes del tráfico
170 / 300
Transferencia restante
6,5 GB

Treinta despliegues de producción mensuales consumirían 450 créditos. El presupuesto gratuito se agotaría aunque no entrase un solo lector.

Firebase podría funcionar temporalmente como espejo. Vercel podría alojar un catálogo optimizado. Ninguno ofrece una ventaja suficientemente clara sobre la infraestructura Cloudflare que ya tienes montada.

3. Exactamente tres soluciones de arquitectura

Solución

	

Adaptación estimada

	

Riesgo

	

Capacidad para 300.000 libros




A. Workers estáticos fragmentados

	

4–10 h

	

Bajo-medio

	

Sí




B. R2 con HTML prerenderizado y comprimido

	

8–16 h

	

Medio

	

Probable, si se verifica la compresión




C. Renderizado HTML en el borde desde datos

	

18–36 h

	

Medio-alto

	

Sí, condicionado al tráfico

Las horas son estimaciones de implementación y pruebas sobre la arquitectura descrita, no tiempos medidos en tu repositorio.

Solución A. Fragmentación de Workers estáticos

La evolución natural de tu espejo actual. Conservas Python, HTML, Pagefind, URLs y estructura SEO.

Capacidad teórica: 100 Workers × 20.000 archivos = 2.000.000 de ficheros, distribuidos entre proyectos.

Con tu objetivo conservador de 10.000 archivos por Worker:

Catálogo

	

Workers necesarios aproximadamente




Actual

	

5




50.000 libros

	

12




100.000 libros

	

24




200.000 libros

	

47




300.000 libros

	

70

Estas cifras incluyen una distribución ideal de los ficheros, sin duplicaciones ni reservas por Worker.

La mejora fundamental: no pasar todo por un Worker enrutador

Si cada petición entra en un Worker que ejecuta JavaScript para decidir dónde está el fichero, tienes un máximo compartido de 100.000 peticiones diarias. Crear más Workers no multiplica esa cuota.

En cambio, si utilizas las rutas nativas de Cloudflare, puedes asignar prefijos directamente a cada Worker estático sin ejecutar código para cada archivo existente.

Cloudflare resuelve las coincidencias utilizando la ruta más específica. 
Cloudflare Workers docs
+1

Ejemplo de distribución:

Texto sin formato
dominio.es/*
    → catalogo-core

dominio.es/recomendaciones/a*
    → catalogo-libros-a

dominio.es/recomendaciones/b*
    → catalogo-libros-b

dominio.es/pagefind/*
    → catalogo-buscador

Los prefijos son ilustrativos: tendrías que generarlos según la distribución real de tus slugs y evitar solapamientos no deseados.

Configuración Wrangler
JSON
{
  "name": "catalogo-libros-a",
  "compatibility_date": "2026-12-02",
  "workers_dev": false,
  "routes": [
    {
      "pattern": "dominio.es/recomendaciones/a*",
      "zone_name": "dominio.es"
    }
  ],
  "assets": {
    "directory": "./dist/libros-a",
    "html_handling": "auto-trailing-slash"
  }
}

No necesita main ni código JavaScript para servir los archivos.

Bash
npx wrangler deploy --config wrangler.libros-a.json

Si necesitas mantener tu enrutador actual, puedes conectar los Workers mediante Service Bindings. Los Workers secundarios que sirvan archivos mediante una vinculación ASSETS deben disponer de su correspondiente handler.

JavaScript
// Worker secundario
export default {
  fetch(request, env) {
    return env.ASSETS.fetch(request);
  }
};
JavaScript
// Worker enrutador
export default {
  fetch(request, env) {
    const path = new URL(request.url).pathname;

    if (path.startsWith("/recomendaciones/a")) {
      return env.LIBROS_A.fetch(request);
    }

    if (path.startsWith("/pagefind/")) {
      return env.BUSCADOR.fetch(request);
    }

    return env.CORE.fetch(request);
  }
};

Utilizaría este segundo método únicamente donde las rutas nativas resulten insuficientes.

Automatización del despliegue

El particionador Python debe generar un manifiesto con:

JSON
{
  "worker": "catalogo-libros-a",
  "files": 9341,
  "bytes": 198741291,
  "digest": "sha256-del-contenido"
}

El workflow compara los hashes con el último despliegue satisfactorio. Solo despliega los fragmentos modificados.

Esto es importante: no quieres terminar lanzando 70 despliegues completos cada noche por haber incorporado 900 libros.

Repositorios y documentación

Recurso

	

Utilidad




cloudflare/workers-sdk

	

Implementación oficial de Wrangler y Static Assets




cloudflare/js-rpc-and-entrypoints-demo

	

Comunicación entre Workers




cloudflare/templates

	

Plantillas oficiales de despliegue




Rutas de Workers

	

Enrutamiento por prefijos




Configuraciones avanzadas y monorepos

	

Despliegue independiente de varios Workers

Repositorios y documentación consultados el 02/12/2026. La guía oficial de buenas prácticas de Static Assets fue actualizada el 28/11/2026. 
cloudflare/js-rpc-and-entrypoints-demo · GitHub
+3

Coste: 4–10 horas.

Riesgo: bajo-medio. Los principales problemas serían una distribución desequilibrada de los slugs, despliegues parciales incoherentes y un enrutador que termine consumiendo toda la cuota diaria.

Veredicto: la mejor solución inmediata para mantener el sitio funcionando sin reescribirlo.

Solución B. Cloudflare R2 con HTML prerenderizado y comprimido

Aquí mantienes el generador Python, pero eliminas la dependencia entre cantidad de archivos y cantidad de Workers.

¿Caben realmente 300.000 libros en R2?

Tu artefacto comprimido actual pesa 229 MB frente a 881 MB sin comprimir. Una reducción aproximada del 74 %.

No se puede trasladar directamente esa cifra a objetos comprimidos de manera independiente: un archivo TAR comprimido aprovecha repeticiones entre distintas páginas.

Pero podemos calcular varios escenarios.

Simulador de almacenamiento R2

Número de libros

300.000

Tamaño conservado tras comprimir

35%

Sin comprimir
15,6 GB
Comprimido
5,46 GB
Cuota R2: 10 GB-mes, suponiendo tamaño estable durante el mes y sin versiones adicionales.

Compresión efectiva

	

Tamaño con 300.000 libros




Sin compresión

	

15,60 GB




Conservando el 60 %

	

9,36 GB




Conservando el 50 %

	

7,80 GB




Conservando el 35 %

	

5,46 GB




Conservando el 26 %

	

4,06 GB

La opción es viable si la medición real confirma suficiente compresión.

Paso 1. Medir sin modificar ningún servicio

Este script calcula el volumen que ocuparía el sitio comprimiendo cada HTML independientemente.

Python
Ejecutar
from pathlib import Path
import gzip


root = Path("dist")
raw = 0
stored = 0
count = 0


for path in root.rglob("*"):
    if not path.is_file():
        continue


    data = path.read_bytes()
    raw += len(data)
    count += 1


    if path.suffix.lower() in {
        ".html", ".css", ".js", ".json", ".xml", ".svg"
    }:
        stored += min(
            len(data),
            len(gzip.compress(data, compresslevel=6, mtime=0))
        )
    else:
        stored += len(data)


print(f"Archivos: {count:,}")
print(f"Original: {raw / 1e6:.2f} MB")
print(f"Comprimido: {stored / 1e6:.2f} MB")
print(f"Ratio: {stored / raw:.2%}")
print(f"Proyección 300k: {stored / 17300 * 300000 / 1e9:.2f} GB")

Esta es la prueba que haría antes de habilitar R2.

Paso 2. Subir el HTML comprimido

R2 dispone de una API compatible con S3. Puedes aprovechar boto3 directamente desde Python.

Bash
pip install boto3
Python
Ejecutar
import os
import gzip
import boto3


s3 = boto3.client(
    "s3",
    endpoint_url=(
        f"https://{os.environ['CF_ACCOUNT_ID']}"
        ".r2.cloudflarestorage.com"
    ),
    aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
    region_name="auto",
)


def upload_html(key, html):
    body = gzip.compress(
        html.encode("utf-8"),
        compresslevel=6,
        mtime=0
    )


    s3.put_object(
        Bucket="catalogo",
        Key=key,
        Body=body,
        ContentType="text/html; charset=utf-8",
        ContentEncoding="gzip",
        CacheControl="public, max-age=3600"
    )

Documentación oficial: subida de objetos R2 y compatibilidad S3. Consultadas el 02/12/2026. 
Cloudflare R2 docs
+1

Paso 3. Worker que entrega las fichas
JavaScript
export default {
  async fetch(request, env) {
    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response("Method not allowed", {
        status: 405
      });
    }

    const url = new URL(request.url);
    let key = url.pathname.replace(/^\/+/, "");

    if (!key || key.endsWith("/")) {
      key += "index.html";
    } else if (!key.split("/").pop().includes(".")) {
      key += "/index.html";
    }

    const object = await env.BUCKET.get(key);

    if (!object) {
      return new Response("Página no encontrada", {
        status: 404
      });
    }

    const headers = new Headers();
    object.writeHttpMetadata(headers);
    headers.set("ETag", object.httpEtag);

    let body = object.body;

    if (headers.get("Content-Encoding") === "gzip") {
      body = body.pipeThrough(
        new DecompressionStream("gzip")
      );
      headers.delete("Content-Encoding");
    }

    return new Response(
      request.method === "HEAD" ? null : body,
      { headers }
    );
  }
};

El ejemplo descomprime el objeto antes de entregarlo para que Cloudflare pueda negociar la compresión HTTP. En producción probaría también la entrega de gzip precomprimido mediante encodeBody: "manual" para minimizar el procesamiento. La opción está documentada oficialmente. 
Cloudflare Workers docs

Configuración:

JSON
{
  "name": "catalogo-r2",
  "main": "src/index.js",
  "compatibility_date": "2026-12-02",
  "r2_buckets": [
    {
      "binding": "BUCKET",
      "bucket_name": "catalogo"
    }
  ]
}
Paso 4. Publicar únicamente los objetos modificados

Para archivos que no requieren compresión adicional, utilizaría Rclone:

Bash
rclone copy dist r2:catalogo \
  --checksum \
  --transfers 16 \
  --checkers 16 \
  --stats 30s

El remoto r2 debe configurarse previamente como almacenamiento S3 de Cloudflare.

Para los HTML comprimidos usaría el manifiesto Python y boto3, evitando sobrescribir objetos sin cambios.

Hay una diferencia económica considerable:

Operación

	

Escrituras mensuales aproximadas




900 fichas nuevas por noche

	

27.000




2.100 archivos nuevos diarios

	

63.000




Reescribir 300.000 HTML cada noche

	

9.000.000




Cuota gratuita R2

	

1.000.000 operaciones de clase A

Son estimaciones de escrituras de objetos; listados y otras operaciones también pueden consumir cuota.

No realizaría una sincronización completa a ciegas cada noche.

Repositorios reales

mattrobenolt/r2-serve

Servidor de archivos estáticos sobre R2. Implementa índices de directorio, redirecciones, reescritura de URLs, cabeceras, caché y errores personalizados. Incluye configuración Wrangler de 2026.

Es el repositorio más directamente relacionado con esta solución.
GitHub

rclone/rclone

Sincronización incremental con almacenamiento S3. Releases con actividad en noviembre de 2026.

Útil para distribuir recursos sin desarrollar un sincronizador completo.
GitHub

kipcole9/static_blog

Generador estático con guía de publicación sobre R2 y resolución de índices HTML mediante Worker.

Referencia de una implementación más cercana a un sitio editorial.
GitHub

Coste: 8–16 horas.

Riesgo: medio. Depende de la compresión real, las operaciones de almacenamiento y el volumen de peticiones al Worker.

R2 requiere una suscripción con perfil de facturación y cobra los excesos sobre su cuota gratuita. Esto está confirmado incluso en su actualización del 25/11/2026. No lo consideraría una solución con garantía absoluta de gasto cero. 
Changelog

Veredicto: excelente almacenamiento complementario, pero no mi primera elección si tu presupuesto de 0 € es innegociable.

Solución C. Generar las fichas HTML en el borde desde los datos

Es la arquitectura que atacaría el problema de raíz.

Actualmente guardas una cantidad considerable de información repetida en cada página:

Cabecera, navegación y pie.

Estructura HTML.

Componentes de recomendaciones.

Metadatos SEO y datos estructurados.

Bloques de presentación comunes.

Con renderizado dinámico guardas una plantilla compartida y los datos particulares de cada libro.

Cuánto ocuparían los datos

El catálogo JSON pesa actualmente 48 MB. Extrapolando ese tamaño:

Sitio generado
Datos JSON
0 GB
5 GB
10 GB
15 GB
20 GB
50k
100k
200k
300k
50k: Sitio generado 2,6 GB, Datos JSON 0,1 GB
100k: Sitio generado 5,2 GB, Datos JSON 0,3 GB
200k: Sitio generado 10,4 GB, Datos JSON 0,6 GB
300k: Sitio generado 15,6 GB, Datos JSON 0,8 GB

Aproximadamente 832 MB de JSON para 300.000 libros. No incluye índices, portadas ni otros recursos.

Comparación de R2, KV y D1

Característica

	

R2 Standard

	

Workers KV Free

	

D1 Free




Almacenamiento

	

10 GB-mes

	

1 GB

	

5 GB totales




Lecturas

	

10 M/mes clase B

	

100.000/día

	

5 M filas/día




Escrituras

	

1 M/mes clase A

	

1.000/día

	

100.000 filas/día




Búsqueda SQL

	

No

	

No

	

Sí




Bases o particiones

	

Buckets

	

1.000 namespaces

	

10 bases de 500 MB




Adecuación

	

Alta

	

Baja-media

	

Alta

Fuentes: R2 Pricing, KV Pricing, D1 Pricing y D1 Limits. Consultadas el 02/12/2026. 
Cloudflare R2 docs
+3

Mi elección sería D1, acompañado de Static Assets.

KV queda demasiado justo: tus 900 incorporaciones diarias consumirían el 90 % de su cuota de escritura si guardases cada libro en una clave individual. Una base D1 ofrece bastante más margen y permite consultas por autor, ISBN, género y otros atributos.

Paso 1. Base de datos
SQL
CREATE TABLE books (
    id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    author TEXT,
    genre TEXT,
    isbn TEXT,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX idx_books_isbn
ON books(isbn);

CREATE INDEX idx_books_author
ON books(author);

CREATE INDEX idx_books_genre
ON books(genre);

El campo payload conservaría los datos de las fichas actuales, incluyendo tus bloques editoriales y las recomendaciones relacionadas.

Puedes seguir utilizando JSON como fuente canónica y D1 como copia de distribución.

A partir de 100.000 libros mediría la ocupación real. Para 300.000 utilizaría inicialmente cuatro particiones si los resultados de esa medición lo permiten.

Paso 2. Renderizar en un Worker
JavaScript
function escapeHtml(value = "") {
  return String(value ?? "").replace(
    /[&<>"']/g,
    char => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;"
    })[char]
  );
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    const match = url.pathname.match(
      /^\/recomendaciones\/([^/]+)\/?$/
    );

    if (!match) {
      return env.ASSETS.fetch(request);
    }

    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response(null, { status: 405 });
    }

    const slug = match[1];
    const cache = caches.default;
    const cacheKey = new Request(url.origin + url.pathname);

    const cached = await cache.match(cacheKey);

    if (cached) {
      return request.method === "HEAD"
        ? new Response(null, { headers: cached.headers })
        : cached;
    }

    const book = await env.DB.prepare(
      `SELECT title, author, payload
       FROM books WHERE slug = ?`
    ).bind(slug).first();

    if (!book) {
      return new Response("Libro no encontrado", {
        status: 404
      });
    }

    const data = JSON.parse(book.payload);

    const html = `<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport"
        content="width=device-width, initial-scale=1">
  <title>${escapeHtml(book.title)}</title>
  <link rel="canonical"
        href="${escapeHtml(url.origin + url.pathname)}">
</head>
<body>
  <main>
    <h1>${escapeHtml(book.title)}</h1>
    <p>${escapeHtml(book.author)}</p>
    <p>${escapeHtml(data.sinopsis)}</p>
  </main>
</body>
</html>`;

    const response = new Response(html, {
      headers: {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=3600"
      }
    });

    ctx.waitUntil(
      cache.put(cacheKey, response.clone())
    );

    return request.method === "HEAD"
      ? new Response(null, { headers: response.headers })
      : response;
  }
};

Este ejemplo utiliza una base para demostrar el funcionamiento. En la versión particionada, elegirías la base mediante un hash estable del slug.

El navegador y Google recibirían HTML completo, no una página vacía que necesita ejecutar JavaScript para construir la ficha.

Paso 3. Dejar de generar miles de HTML para Pagefind

Pagefind dispone de una API oficial para Python que permite añadir registros mediante add_custom_record.

Es posible crear su índice directamente desde los datos, sin generar primero cientos de miles de páginas HTML. 
Pagefind

Este detalle convierte Pagefind en una solución compatible con SSR.

También puedes conservar las páginas de categorías y los índices estáticos, mientras generas dinámicamente las fichas individuales.

Paso 4. Búsqueda dinámica opcional

D1 soporta FTS5 de SQLite.

SQL
CREATE VIRTUAL TABLE books_fts USING fts5(
    slug UNINDEXED,
    title,
    author,
    synopsis,
    tokenize='unicode61 remove_diacritics 2'
);
SQL
SELECT slug, title, author
FROM books_fts
WHERE books_fts MATCH ?
ORDER BY bm25(books_fts)
LIMIT 30;

Cloudflare añadió el soporte de exportación de bases con estas tablas virtuales el 12/11/2026. 
Changelog

Aun así, conservaría Pagefind inicialmente. Una búsqueda que ejecute consultas SQL por cada pulsación puede consumir innecesariamente la cuota del Worker y de D1.

Repositorios reales

Repositorio

	

Qué aprovechar




honojs/examples

	

SSR, rutas y entrega de HTML




iflamed/hono-react-ssr-shadcn-ui

	

SSR, D1, caché de páginas públicas; actividad de 2026




cloudflare/templates

	

Plantillas oficiales Astro y D1




Pagefind/pagefind

	

Generación independiente del índice de búsqueda

Consultados el 02/12/2026. El segundo repositorio implementa específicamente caché pública de páginas renderizadas, consultas D1 y despliegue automatizado. 
GitHub
+2

Coste: 18–36 horas para trasladar una plantilla, importar datos, conservar URLs e incorporar pruebas de equivalencia. Podría ser superior si existen muchas variantes de las fichas actuales.

Riesgo: medio-alto. La migración afecta a SEO, datos estructurados, caché y pruebas de presentación. Además, las fichas dinámicas quedan sujetas a las 100.000 peticiones diarias compartidas de Workers Free.

Veredicto: la arquitectura con menor volumen de almacenamiento y generación a largo plazo. Su principal inconveniente no es el número de libros, sino el tráfico que puedan generar.

4. Pagefind: la novedad de noviembre de 2026 que te interesa especialmente

He encontrado un cambio reciente que afecta directamente a tu problema.

Pagefind 1.6.0
Publicado el 1 de noviembre de 2026

Nueva opción --max-fragments

Permite agrupar los fragmentos de distintas páginas en archivos compartidos, estableciendo un máximo de ficheros de fragmentos por idioma.

Fuentes verificadas:

Changelog de Pagefind.

Releases oficiales.

Documentación de max_fragments.

GitHub
+2
Cómo probarlo
Bash
npx pagefind@1.6.0 \
  --site dist \
  --max-fragments 2000

O mediante pagefind.yml:

YAML
site: dist
max_fragments: 2000

Si el catálogo está indexado exclusivamente en español, el máximo de 2.000 se aplica al conjunto de fragmentos de ese idioma.

No limita los demás archivos que componen Pagefind: índices de términos, filtros, metadatos y componentes JavaScript.

Ejemplo de reducción del número de fragmentos

Actual: todos los archivos de Pagefind

18.834

Objetivo máximo de fragmentos

2000

Objetivo más agresivo

1000

Comparación orientativa: el recuento actual incluye otros tipos de archivo, que seguirán existiendo.

Haría pruebas con 1.000, 2.000 y 5.000 fragmentos.

Bash
find dist/pagefind -type f | wc -l
du -sh dist/pagefind

find dist/pagefind/fragment \
  -type f \
  -printf '%s\n' |
  sort -nr |
  head -20

No elegiría automáticamente el valor más pequeño. Cuantos más registros se agrupen, más datos puede necesitar descargar el navegador para mostrar determinados resultados.

Empaquetar las fichas HTML

También es posible agrupar varias fichas dentro de un fichero y recuperar cada una mediante un Worker.

Por ejemplo:

Texto sin formato
packs/
  000.bin
  001.bin
  002.bin

index/
  offsets-00.json
  offsets-01.json

Cada entrada del índice contendría:

JSON
{
  "isbn-9788408000000": {
    "pack": "000.bin",
    "offset": 124592,
    "length": 10742
  }
}

R2 permite lecturas parciales de objetos. Esto posibilita extraer una ficha sin descargar el paquete completo.

No lo priorizaría: añade complejidad de índices, caché, actualización y recuperación ante fallos. Además, Static Assets no ofrece actualmente el mismo comportamiento de peticiones HTTP Range. 
Cloudflare Workers docs

La agrupación nativa de Pagefind resuelve una parte considerable del problema sin desarrollar un sistema de empaquetado propio.

5. Eliminar el HTML generado del repositorio Git

Esta mejora es transversal a las tres arquitecturas.

No necesitas que 18.702 páginas HTML estén versionadas para desplegarlas en GitHub Pages.

La arquitectura debería ser:

Texto sin formato
Git
├── scripts/
├── templates/
├── data/
│   └── catalogo/
├── tests/
├── static/
└── .github/workflows/

Generación temporal
└── dist/
    ├── recomendaciones/
    ├── pagefind/
    ├── sitemap.xml
    └── ...

Y añadir al .gitignore:

gitignore
/dist/
/build/
/generated/

El directorio exacto dependerá de dónde genera actualmente tu Python.

Para retirar los archivos generados del índice Git sin borrarlos localmente, una vez trasladados a un directorio dedicado:

Bash
git rm -r --cached dist/

Esto reduce el árbol activo, pero no elimina los archivos de los commits históricos.

Despliegue mediante artefactos

GitHub proporciona dos acciones oficiales para ello:

actions/upload-pages-artifact.

actions/deploy-pages.

Ambas consultadas el 02/12/2026. 
GitHub
+1

Ejemplo mínimo:

YAML
name: Publish Pages

on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

concurrency:
  group: pages-production
  cancel-in-progress: false

jobs:
  build:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Generate
        run: |
          pip install -r requirements.txt
          python scripts/build_site.py

      - name: Search index
        run: |
          npx pagefind@1.6.0 \
            --site dist \
            --max-fragments 2000

      - name: Upload
        uses: actions/upload-pages-artifact@v3
        with:
          path: dist

  deploy:
    needs: build
    runs-on: ubuntu-latest

    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}

    steps:
      - id: deployment
        uses: actions/deploy-pages@v4

build_site.py y dist son nombres ilustrativos que debes sustituir por los reales. Las versiones de las acciones son referencias compatibles de ejemplo, no una afirmación de que sean las últimas disponibles.

La propia documentación de upload-pages-artifact distingue entre el máximo técnico de empaquetado y el tamaño oficialmente soportado del sitio publicado. Subir un TAR grande no convierte GitHub Pages en un alojamiento de 10 GB.

Impacto esperado en tu proyecto:

Menos archivos afectados en cada PR de datos.

Menos conflictos con las PR de código.

Menos operaciones Git.

Posibilidad de reutilizar el resultado del build aprobado para desplegarlo.

Separación entre código, datos y artefactos.

No reducirá automáticamente la duración de tus 40 comprobaciones. Para eso hay que modificar el diseño de la CI, que trataría por separado.

6. Cómo lo hacen otros catálogos grandes
Open Library

Open Library separa los registros bibliográficos, la aplicación web y el motor de búsqueda. No mantiene un archivo HTML versionado por cada libro de su catálogo.

Utiliza PostgreSQL para sus datos y Solr para búsqueda.

Su arquitectura es consultable públicamente:

Repositorio internetarchive/openlibrary.

Arquitectura de la base de datos.

Configuración Solr.

Volcados mensuales del catálogo.

Documentación consultada el 02/12/2026, incluyendo la documentación Solr de 2026. 
GitHub
+2

La enseñanza aplicable a tu caso no es instalar Solr. Es separar el almacenamiento del catálogo de su representación HTML y de su índice de búsqueda.

Hugo con 100.000–500.000 páginas

He localizado un benchmark público de 2026 especialmente pertinente porque combina Hugo y Pagefind.

renesugar/hugo-theme-ledger — PERFORMANCE.md

Registros

	

Compilación

	

Tamaño generado

	

RAM máxima




10.000

	

23,7 s

	

384 MB

	

668 MB




25.000

	

58,3 s

	

838 MB

	

1,3 GB




100.000

	

304,7 s

	

3,7 GB

	

3,7 GB




200.000

	

631 s

	

6,5 GB

	

6,2 GB




500.000

	

80 min

	

18 GB

	

13,2 GB

El entorno de pruebas utiliza ocho núcleos, SSD NVMe y 62 GB de RAM. 
GitHub

Es un benchmark reproducible, no una prueba de que dicho catálogo esté alojado gratuitamente en producción.

Hay una enseñanza especialmente útil: limitan la multiplicación de páginas causada por la paginación de categorías y etiquetas. Esto también deberías medirlo en tus índices por géneros, autores y público.

Astro con hasta 500.000 páginas

Otro repositorio interesante:

lazarv/ssg-bench

Compara varios generadores con catálogos sintéticos de gran tamaño. Estos son sus resultados publicados para 100.000 páginas:

0 s
70 s
140 s
210 s
280 s
Astro
react-server
TanStack Start
Gatsby
Next.js
Astro: Compilación 22,6 s
react-server: Compilación 26,1 s
TanStack Start: Compilación 36,9 s
Gatsby: Compilación 62,1 s
Next.js: Compilación 264,5 s
GitHub

Astro demuestra que generar 100.000 páginas no es intrínsecamente lento. Sin embargo, las páginas sintéticas del benchmark son mucho más ligeras que tus fichas reales.

No migraría tu generador Python a Hugo o Astro únicamente para mejorar estos números. Primero mediría qué porcentaje de tu tiempo actual corresponde a generación, indexación, consultas externas, Git y pruebas.

7. Arquitectura final que adoptaría

Combinaría las soluciones A y C de forma progresiva, con R2 como componente opcional.

GitHub Pages pasaría a ser una portada o versión reducida de respaldo, no una copia íntegra del catálogo.

Esta arquitectura permite que las páginas estáticas con mayor tráfico no consuman ejecuciones de Worker, mientras que las fichas menos visitadas pueden renderizarse desde D1 cuando resulte conveniente.

No necesitas decidir hoy que todas las páginas serán estáticas o todas dinámicas.

8. Recomendaciones ordenadas por impacto/esfuerzo

Prioridad

	

Actuación

	

Esfuerzo

	

Impacto

	

Riesgo




P0

	

Actualizar Pagefind a 1.6.0 y probar max_fragments

	

30–90 min

	

Muy alto

	

Bajo




P0

	

Convertir Cloudflare en alojamiento principal antes de alcanzar 1 GB

	

2–4 h

	

Crítico

	

Medio




P0

	

Separar los HTML generados del árbol Git

	

2–4 h

	

Muy alto

	

Medio




P1

	

Fragmentar Workers con manifiestos y rutas directas

	

4–10 h

	

Muy alto

	

Bajo-medio




P1

	

Desplegar únicamente fragmentos modificados

	

3–6 h

	

Alto

	

Medio




P1

	

Medir compresión independiente para evaluar R2

	

30 min

	

Alto

	

Bajo




P2

	

Indexar directamente el JSON con Pagefind

	

3–6 h

	

Alto

	

Medio




P2

	

Prototipo de fichas SSR con D1

	

6–10 h

	

Alto

	

Medio




P2

	

Migración progresiva a arquitectura híbrida

	

18–36 h

	

Muy alto

	

Medio-alto

Matriz de decisión

Criterio

	

Workers fragmentados

	

R2 comprimido

	

SSR + D1




Mantener Python actual

	

Excelente

	

Excelente

	

Bueno




Mantener SEO actual

	

Excelente

	

Excelente

	

Requiere pruebas




Almacenamiento de 300k libros

	

Excelente

	

Condicionado

	

Excelente




Evitar costes imprevistos

	

Excelente

	

Condicionado

	

Excelente




Tráfico estático ilimitado

	

Sí, con entrega directa

	

No por Worker

	

No




Eliminar generación masiva

	

No

	

No

	

Sí




Facilidad de migración

	

Alta

	

Alta

	

Media-baja




Mantenimiento a largo plazo

	

Medio

	

Bajo-medio

	

Bajo-medio

9. Verificación antes de adoptar los cambios

Estas son las comprobaciones que utilizaría para aceptar o rechazar cada alternativa:

Bash
# Volumen y cantidad de archivos
du -sh dist
find dist -type f | wc -l

# Tamaño del índice
du -sh dist/pagefind
find dist/pagefind -type f | wc -l

# Número de ficheros versionados
git ls-files | wc -l

# Peso del repositorio
git count-objects -vH

# Prueba HTTP
curl -I "https://dominio.es/recomendaciones/libro/"

# Comprobar HTML servido
curl --compressed -s \
  "https://dominio.es/recomendaciones/libro/"

En las pruebas de equivalencia exigiría conservar título, descripción, canonical, JSON-LD, contenido editorial, enlaces de afiliación, resultados de búsqueda, código HTTP y URLs públicas.

Alcance de la verificación: he contrastado las cuotas, APIs y funcionalidades con fuentes actuales. No he ejecutado los ejemplos contra tu repositorio ni contra una cuenta Cloudflare real. Tampoco he verificado un catálogo idéntico al tuyo con 300.000 fichas desplegadas en un único plan gratuito. Los tiempos de adaptación, la distribución de fragmentos y la compresión son estimaciones que deben validarse con las pruebas anteriores. No he modificado ningún servicio externo.

Conclusión

Con un presupuesto estricto de 0 €, no abandonaría el alojamiento estático todavía.

Cloudflare Workers Static Assets dispone de capacidad agregada suficiente para alojar tu catálogo de 300.000 libros. Y la nueva agrupación de fragmentos de Pagefind, publicada hace apenas un mes, reduce considerablemente la necesidad de crear más Workers.

Mi orden de ejecución sería:

Pagefind 1.6.0.

Cloudflare como alojamiento principal.

HTML generado fuera de Git.

Fragmentación estática con rutas nativas y despliegues incrementales.

Migración progresiva hacia D1 y SSR cuando el coste de generación justifique el cambio.

No cambiaría de proveedor. Cambiaría la forma de almacenar, generar y publicar el catálogo dentro de la infraestructura que ya tienes.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High