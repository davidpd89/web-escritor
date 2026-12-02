## Prompt

Ronda 21: hosting gratis de una web estática de ~18.700 URL que crece cada noche (unos 100-300 libros nuevos al día), hoy en Cloudflare Pages (freno de 850 MB) con un piloto en Workers Static Assets.

Dato verificado en la documentación oficial de Cloudflare (Workers limits, actualizada el 25/11/2026): Workers Static Assets admite 20.000 ficheros por versión en el plan gratuito (100.000 en el de pago), 25 MiB por fichero. Pages: 20.000 ficheros por despliegue en el plan gratuito. Hay hasta 100 Workers por cuenta gratis.

Estado: un reparto por prefijo de URL en varios Workers de unos 9.000 ficheros cada uno, con un Worker router delante. Coste 0 € obligatorio, sin tarjeta.

Quiero, con fuentes actuales y repos públicos que lo hagan:
1. Tres arquitecturas para servir 20.000-100.000 páginas gratis y sin tope de ficheros: (a) varios Workers con assets repartidos y service bindings desde un router; (b) HTML en R2 (o KV) servido por un Worker, con caché de borde; (c) generación en el borde desde datos (D1/KV/JSON) con plantillas en el Worker. Límites gratuitos exactos de cada pieza (peticiones/día, lecturas R2 clase B, KV lecturas/escrituras diarias, D1, CPU por petición, tamaño del bundle) y cuál aguanta 30.000 visitas/día y crecer a 100.000 páginas.
2. Cómo desplegar de forma incremental (subir solo lo que cambió cada noche) en cada opción, y cuánto tarda.
3. SEO: que no cambie ninguna URL, cabeceras, 404 reales, sitemap, rendimiento (TTFB) y Core Web Vitals en cada opción.
4. Alternativas fuera de Cloudflare gratis sin tope de ficheros (GitHub Pages 1 GB, Netlify, Vercel, Firebase, Render, etc.) con sus límites reales hoy.
5. Recomendación final con plan por fases, riesgos y cómo volver atrás.

## Respuesta de GPT (modo High, búsqueda web)

ChatGPT dijo:
Ronda 21 — Arquitectura de hosting gratuito para 100.000 páginas

Fecha de revisión: 2 de diciembre de 2026.

Para davidportodiaz.com, manteniendo el generador Python, GitHub Actions, las URL actuales, el crecimiento nocturno y el requisito de 0 € sin tarjeta, la mejor estrategia es continuar con Workers Static Assets repartidos y preparar una segunda arquitectura basada en D1.

No migraría todavía a generación dinámica completa. Tampoco cambiaría de proveedor de hosting.

Hay dos detalles importantes que he confirmado en la documentación actual de Cloudflare:

Los archivos servidos directamente mediante Workers Static Assets tienen peticiones gratuitas e ilimitadas. Sin embargo, las peticiones que ejecutan el código del Worker router consumen la cuota de Workers.

El límite actual del bundle de un Worker es de 64 MiB sin comprimir, tanto en Free como en Paid. La documentación indica expresamente que no existe un límite adicional sobre el tamaño comprimido. Es un cambio importante respecto a referencias anteriores.

Fuentes: Workers Limits (25/11/2026) y Static Assets — Billing and Limitations (12/11/2026). 
Cloudflare Workers docs
+1

1. Comparativa de las tres arquitecturas
Arquitectura recomendada ahora
Workers Static Assets repartidos

Conserva el HTML generado y evita reescribir la web.

Primera opción
Coste objetivo
0 €
Capacidad objetivo
100.000 URL
Cambio de arquitectura

Bajo

Regeneración en servidor

No necesaria

Característica

	

A. Workers repartidos

	

B. HTML en R2 / KV

	

C. D1 + plantillas




20.000 páginas

	

Sí

	

Sí

	

Sí




100.000 páginas

	

Sí

	

R2: sí; KV: depende del tamaño

	

Sí, repartiendo datos si hace falta




Sin límite individual de archivos HTML

	

Mediante particiones

	

Sí

	

No genera archivos HTML




30.000 páginas vistas/día

	

Sí

	

Sí

	

Sí, sujeto a CPU




Sin tarjeta

	

Sí

	

KV: sí; R2: requiere suscripción

	

Sí




Despliegue incremental

	

Por hashes

	

Por objeto o clave

	

Por registros




Reutiliza el HTML actual

	

100 %

	

100 %

	

Parcialmente




Complejidad

	

Baja-media

	

Media

	

Alta




Prioridad

	

P0

	

P2

	

P1

Las tres arquitecturas tienen cuotas. Ninguna debe interpretarse como capacidad infinita, pero A y C permiten superar ampliamente las 100.000 páginas sin pagar, dimensionando correctamente el almacenamiento y las peticiones.

2. Límites gratuitos exactos de Cloudflare

Recurso

	

Cuota gratuita




Peticiones que ejecutan Workers

	

100.000/día por cuenta




Peticiones directas a Static Assets

	

Ilimitadas




Workers por cuenta

	

100




Archivos por versión de Worker

	

20.000




Tamaño individual de archivo

	

25 MiB




CPU por petición HTTP

	

10 ms




Memoria por Worker

	

128 MB




Bundle sin comprimir

	

64 MiB




Tiempo de inicialización

	

1 segundo




Subpeticiones por petición

	

50




Retención de versiones

	

30 días




R2 almacenamiento estándar

	

10 GB-mes




R2 operaciones clase A

	

1 millón/mes




R2 operaciones clase B

	

10 millones/mes




R2 transferencia de salida

	

Gratuita




KV lecturas

	

100.000/día




KV escrituras

	

1.000/día




KV almacenamiento total

	

1 GB




KV tamaño por valor

	

25 MiB




KV número de claves

	

Ilimitado




D1 filas leídas

	

5 millones/día




D1 filas escritas

	

100.000/día




D1 almacenamiento total

	

5 GB




D1 tamaño por base de datos

	

500 MB




D1 bases de datos

	

10




D1 consultas por invocación

	

50

Fuentes oficiales: Workers Limits, R2 Pricing (30/10/2026), KV Limits (30/10/2026), D1 Pricing (30/10/2026) y D1 Limits. 
Cloudflare Workers docs
+4

Importante: los 10 ms de CPU no equivalen a 10 ms de duración total de la petición. El tiempo de espera de consultas a D1, lecturas de KV o peticiones de red no se computa como tiempo de CPU.

3. Arquitectura A: Workers Static Assets repartidos

Es la evolución natural del piloto que ya tienes. No exige cambiar el generador Python, abandonar Pagefind ni modificar las fichas existentes.

3.1. Repositorios públicos que implementan esta arquitectura

Cloudflare publicó en enero de 2026 una arquitectura oficial denominada Microfrontends. Utiliza un Worker central que distribuye las peticiones entre otros Workers mediante service bindings. Cada uno puede contener una web estática y desplegarse independientemente.

cloudflare/templates — microfrontend-template.

Documentación oficial de Microfrontends.

Anuncio oficial del 01/01/2026.

Es el mismo patrón arquitectónico que necesitas, aunque adaptaría su código para repartir un catálogo, sin reescritura de HTML ni inyección de CSS. 
Cloudflare Workers docs
+2

3.2. Capacidad de crecimiento
Simulador de capacidad
Páginas totales

100.000

Archivos HTML objetivo por partición
9.000 — configuración actual
12.000 — recomendada
15.000 — mayor aprovechamiento
Nuevos libros diarios

200

Workers de contenido
9
Workers con router y recursos comunes
11 / 100
Días desde las 18.700 URL actuales
407
Coste de alojamiento
0 €
Modelo de capacidad basado en un HTML por URL. No incluye archivos adicionales de cada partición ni el crecimiento de páginas de autor e índices.

Páginas

	

Particiones de 12.000

	

Total Workers*




20.000

	

2

	

4




50.000

	

5

	

7




100.000

	

9

	

11




250.000

	

21

	

23




500.000

	

42

	

44




1.000.000

	

84

	

86

* Incluye un router y un Worker de recursos comunes. Capacidad teórica por archivos, no garantía de tráfico.

A 100.000 páginas estarías utilizando aproximadamente el 11 % de la cuota de Workers de la cuenta.

3.3. Cómo repartir los archivos

Mantendría los prefijos actuales mientras estén equilibrados. Para nuevas particiones de libros, utilizaría un hash determinista de la ruta pública, sin modificarla.

La ventaja es que una letra especialmente frecuente o un género con muchos libros no acaba saturando un único Worker.

Ejemplo Python:

Python
Ejecutar
def shard_for(path: str, partitions: int = 16) -> int:
    h = 2166136261


    for byte in path.encode("utf-8"):
        h = ((h ^ byte) * 16777619) & 0xFFFFFFFF


    return h % partitions

La misma función en JavaScript:

JavaScript
function shardFor(path, partitions = 16) {
  let h = 2166136261;

  for (const byte of new TextEncoder().encode(path)) {
    h = Math.imul(h ^ byte, 16777619);
  }

  return (h >>> 0) % partitions;
}

Se trata de FNV-1a de 32 bits. Ambas implementaciones permiten calcular la misma partición desde Python y JavaScript.

Conviene fijar el número de particiones o implementar posteriormente un mapa de particiones virtuales. Cambiar directamente de 16 a 32 mediante el operador módulo redistribuiría muchos archivos existentes.

3.4. Configuración de cada Worker de contenido

wrangler.toml:

toml
name = "catalogo-00"
compatibility_date = "2026-12-02"
main = "src/index.js"
workers_dev = false

[assets]
directory = "./dist"
binding = "ASSETS"
not_found_handling = "404-page"
html_handling = "auto-trailing-slash"

src/index.js:

JavaScript
export default {
  fetch(request, env) {
    return env.ASSETS.fetch(request);
  }
};

La configuración de barras finales debe ajustarse a las URL canónicas existentes. No impondría un formato nuevo.

3.5. Configuración del router
toml
name = "catalogo-router"
main = "src/router.js"
compatibility_date = "2026-12-02"
workers_dev = false

[[services]]
binding = "CATALOGO_00"
service = "catalogo-00"

[[services]]
binding = "CATALOGO_01"
service = "catalogo-01"

[[services]]
binding = "COMUN"
service = "catalogo-comun"

Los restantes bindings se pueden generar automáticamente desde Python.

Ejemplo simplificado del router para dos particiones:

JavaScript
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;

    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response("Method Not Allowed", {
        status: 405,
        headers: { Allow: "GET, HEAD" }
      });
    }

    if (!path.startsWith("/libros/")) {
      return env.COMUN.fetch(request);
    }

    const canonical = path.replace(/\/+$/, "");
    const shard = shardFor(canonical, 2);

    const binding =
      `CATALOGO_${String(shard).padStart(2, "0")}`;

    return env[binding].fetch(request);
  }
};

El router no descarga, analiza ni reconstruye el HTML. Devuelve la respuesta del Worker correspondiente, con sus cabeceras y código HTTP.

El prefijo /libros/ es ilustrativo; debe sustituirse por el que realmente utiliza tu catálogo. También hay que hacer coincidir la normalización de rutas de Python y JavaScript, incluidas las variantes .html, index.html y barras finales que existan.

3.6. El verdadero cuello de botella: las peticiones

Crear más Workers aumenta la capacidad de alojamiento, pero no multiplica la cuota diaria de 100.000 peticiones que ejecutan código.

Los service bindings evitan normalmente el cargo adicional de la invocación interna. La petición inicial al router sí consume cuota. 
Cloudflare Workers docs
+1

Simulador de tráfico diario
Visitas diarias

30.000

Peticiones que ejecutan el router por visita
1 — solo una página HTML
2 — dos páginas HTML
5 — páginas y recursos
10 — enrutamiento general
Peticiones adicionales de bots y otros servicios

10.000

Consumo estimado
70.000
de 100.000/día

Margen disponible: 30.000 peticiones al día.

Por eso sacaría del router, siempre que sea posible:

CSS, JavaScript y fuentes.

Portadas.

Archivos de Pagefind.

Recursos gráficos.

Sitemaps y otros archivos estáticos comunes.

3.7. Variante A+: eliminar el router en las rutas que lo permitan

Cloudflare admite asociar Workers a patrones de rutas dentro de un mismo dominio. Cuando coinciden varios patrones, prevalece el más específico.

Por ejemplo:

Texto sin formato
davidportodiaz.com/assets/*   → recursos
davidportodiaz.com/pagefind/* → buscador
davidportodiaz.com/autores/*  → autores
davidportodiaz.com/libros/*   → router de libros

También puedes asignar prefijos de libros directamente a Workers de contenido cuando el formato de las URL actuales lo permita.

El objetivo es que una petición estática llegue al Worker que contiene el archivo sin ejecutar JavaScript de enrutamiento.

Fuente: Workers Routes. 
Cloudflare Workers docs
+1

Esta variante merece un piloto específico con las métricas de tu cuenta. Es la que ofrece mayor margen de tráfico gratuito.

3.8. Despliegue incremental real

Wrangler ya implementa un mecanismo de subida de Static Assets basado en un manifiesto con hashes de archivos. Cloudflare identifica qué contenido necesita recibir.

Por tanto, no necesitas diseñar un protocolo de subida diferencial desde cero.

Bash
npx wrangler deploy --config shards/00/wrangler.toml
npx wrangler deploy --config shards/01/wrangler.toml

El directorio de cada partición debe contener todos los archivos de su versión final, aunque Cloudflare solo solicite la subida de determinados archivos.

No debes entregar a Wrangler un directorio con únicamente los 300 HTML nuevos, porque el manifiesto de esa versión dejaría fuera los anteriores.

Fuente: Workers Static Assets — Direct Uploads. 
Cloudflare Workers docs
+1

Flujo nocturno propuesto:

1

Detectar libros nuevos o modificados

2

Regenerar únicamente los HTML afectados

3

Actualizar los manifiestos SHA-256 locales

4

Identificar particiones modificadas

5

Desplegar esas particiones mediante Wrangler

6

Validar URL nuevas, antiguas y errores 404

7

Publicar índices y sitemaps actualizados

Con un hash uniforme, 100–300 libros nuevos probablemente modificarán casi todas las particiones activas. La mejora principal será que solo se subirán los contenidos nuevos o cambiados, no necesariamente que se desplegará un único Worker.

Tiempo estimado de despliegue: 1–8 minutos con varias particiones en paralelo. Sin verificar en tu infraestructura. No incluye generación de fichas, CI, construcción de Pagefind ni otros procesos previos.

4. Arquitectura B: almacenar HTML en R2 o KV

En esta arquitectura el generador Python sigue produciendo exactamente el mismo HTML, pero cada ficha se almacena como un objeto independiente.

4.1. R2: técnicamente encaja, económicamente lo descartaría

Con 100.000 páginas y un tamaño medio de 45 KB, necesitarías alrededor de 4,5 GB de almacenamiento HTML.

Concepto

	

Consumo estimado

	

Cuota R2




Almacenamiento HTML

	

4,5 GB

	

10 GB




Nuevos libros al mes

	

9.000

	

—




Escrituras mensuales de libros nuevos

	

9.000

	

1.000.000




Lecturas con 30.000 páginas vistas/día

	

900.000/mes

	

10.000.000




Lecturas con un 80 % de aciertos de caché

	

180.000/mes

	

10.000.000

El almacenamiento y las operaciones encajan holgadamente.

Sin embargo, la documentación oficial actualizada el 12/11/2026 confirma que para activar R2 hay que completar un proceso de contratación de una suscripción. No puedo confirmar que tu cuenta pueda activarlo sin un medio de pago.

Por tanto, con tu requisito estricto de 0 € sin tarjeta ni posibilidad de cargos, no lo elegiría como infraestructura principal.

Fuentes: R2 Get Started y R2 Pricing. 
Cloudflare R2 docs
+1

Repositorios públicos útiles:

mattrobenolt/r2-serve

Servidor de archivos estáticos sobre R2. Gestiona index.html, redirecciones, cabeceras, páginas de error e invalidación de caché.

Repositorio comprobado el 02/12/2026.

ceifa/agenthost

Infraestructura de alojamiento estático mediante un Worker y un bucket R2.

slaveofcode/goodwebtools

Web Astro que combina Static Assets, un Worker frontal y almacenamiento R2.

Estos repositorios demuestran el patrón técnico, no que sus instalaciones soporten actualmente 100.000 páginas y 30.000 visitas diarias. 
GitHub
+2

4.2. KV: alternativa sin tarjeta

KV sí puede utilizarse dentro de Workers Free.

El problema principal no son las claves, sino el almacenamiento total de 1 GB.

Capacidad de almacenamiento del HTML
Tamaño medio por página

45 KB

Espacio necesario para 100.000 páginas
4.50 GB

KV

450 % de 1 GB

D1 (total)

90 % de 5 GB

R2

45 % de 10 GB
Modelo aproximado en unidades decimales, sin contar metadatos, índices ni otros recursos.

Podrías comprimir cada HTML con Gzip antes de almacenarlo en KV. Si consigues reducir el tamaño medio a 7 KB, las 100.000 páginas ocuparían unos 700 MB, más metadatos.

Pero existen otros inconvenientes:

1.000 escrituras diarias. Una actualización general de las 100.000 fichas requeriría al menos 100 días.

Importación inicial de 18.700 fichas: al menos 19 días, utilizando una clave por página.

100.000 lecturas diarias, compartidas por la cuenta.

Las actualizaciones pueden tardar 60 segundos o más en propagarse entre ubicaciones.

Las operaciones masivas no reducen el número de escrituras contabilizadas. 
Cloudflare Workers KV docs
+1

Podrías agrupar varias fichas dentro de una misma clave, pero entonces incrementarías el tamaño de las lecturas, la complejidad de actualización y el trabajo de descompresión.

No merece la pena teniendo Static Assets disponibles.

4.3. Worker para servir HTML desde KV

Ejemplo mínimo para páginas almacenadas como texto, sin compresión:

JavaScript
export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response(null, { status: 405 });
    }

    const cacheKey = new Request(url.origin + url.pathname);
    const cache = caches.default;

    let response = await cache.match(cacheKey);

    if (!response) {
      const html = await env.PAGES.get(url.pathname);

      if (html === null) {
        return new Response("Página no encontrada", {
          status: 404,
          headers: {
            "Content-Type": "text/plain; charset=utf-8"
          }
        });
      }

      response = new Response(html, {
        headers: {
          "Content-Type": "text/html; charset=utf-8",
          "Cache-Control": "public, max-age=300, s-maxage=3600"
        }
      });

      ctx.waitUntil(
        cache.put(cacheKey, response.clone())
      );
    }

    return request.method === "HEAD"
      ? new Response(null, response)
      : response;
  }
};

Configuración:

toml
[[kv_namespaces]]
binding = "PAGES"
id = "ID_DEL_NAMESPACE"

Despliegue incremental:

Bash
npx wrangler kv bulk put cambios.json \
  --binding=PAGES --remote

Formato del archivo:

JSON
[
  {
    "key": "/libros/libro-ejemplo/",
    "value": "<!doctype html><html>...</html>"
  }
]

Tiempo estimado para 100–300 escrituras: segundos o pocos minutos, dependiendo de la API. Sin benchmark real.

4.4. Novedad importante: Workers Cache

Cloudflare dispone ahora de una caché situada delante de la ejecución del Worker:

toml
[cache]
enabled = true

Esto permite devolver respuestas previamente almacenadas sin ejecutar el código del Worker.

Pero no evita el consumo de la cuota de peticiones. La documentación actualizada el 28/11/2026 indica que las solicitudes atendidas desde esta caché también se contabilizan, incluso las peticiones a Static Assets y las invocaciones internas que normalmente serían gratuitas.

Por tanto:

Tipo de caché

	

Reduce CPU

	

Reduce lecturas KV/R2/D1

	

Evita cuota del router




caches.default

	

Parcialmente

	

Sí

	

No




Workers Cache

	

Sí

	

Sí

	

No




Static Assets directos

	

Sí

	

Sí

	

Sí




Caché del navegador

	

Sí

	

Sí

	

Sí, mientras no haya petición

No habilitaría Workers Cache indiscriminadamente en los Workers de archivos estáticos.

Fuentes: Workers Cache (28/11/2026), Configuration (30/10/2026). 
Cloudflare Workers docs
+1

5. Arquitectura C: generación HTML en el borde mediante D1

Es la alternativa más interesante a largo plazo. Permite abandonar la obligación de generar físicamente un HTML por cada libro.

5.1. Ventaja específica para tu catálogo

Tus páginas de libros comparten estructura. Cambian los títulos, descripciones, autores, ISBN, recomendaciones, datos editoriales y metadatos.

No necesitas almacenar 100.000 copias de la misma estructura HTML.

Ejemplo orientativo:

Elemento

	

Tamaño por libro




HTML completo actual (supuesto)

	

45 KB




Datos específicos del libro

	

5 KB




Plantilla compartida

	

Una sola copia

Almacenamiento para 100.000 libros

HTML completo

4,5 GB

Datos para D1

500 MB

Reducción teórica del 89 %, antes de añadir índices y sobrecarga de SQLite. Tamaños no medidos en tu catálogo.

Como una base de datos gratuita admite hasta 500 MB, repartiría preventivamente los datos entre varias bases D1.

5.2. Esquema de base de datos
SQL
CREATE TABLE pages (
    path TEXT PRIMARY KEY,
    isbn TEXT,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    content_hash TEXT NOT NULL
) WITHOUT ROWID;

Utilizaría path como identificador de la página pública. Así, la URL no depende de la estructura de almacenamiento.

El campo payload contendría los datos específicos de cada ficha, mientras que las plantillas permanecerían en el Worker.

No añadiría índices que no se utilicen en consultas reales.

5.3. Worker de renderizado
JavaScript
import { renderBook } from "./templates/book.js";

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response(null, { status: 405 });
    }

    const cacheKey = new Request(url.origin + url.pathname);
    const cache = caches.default;

    let response = await cache.match(cacheKey);

    if (!response) {
      const page = await env.DB.prepare(`
        SELECT title, description, payload
        FROM pages
        WHERE path = ?
      `).bind(url.pathname).first();

      if (!page) {
        return new Response("Página no encontrada", {
          status: 404
        });
      }

      const html = renderBook({
        ...page,
        data: JSON.parse(page.payload)
      });

      response = new Response(html, {
        headers: {
          "Content-Type": "text/html; charset=utf-8",
          "Cache-Control": "public, max-age=300, s-maxage=3600"
        }
      });

      ctx.waitUntil(
        cache.put(cacheKey, response.clone())
      );
    }

    return request.method === "HEAD"
      ? new Response(null, response)
      : response;
  }
};

La función renderBook debe reproducir el HTML actual, escapar correctamente los valores y mantener los datos estructurados, metadatos y enlaces.

5.4. Repositorios públicos para aprovechar

iflamed/hono-react-ssr-shadcn-ui

Blog con SSR, D1 y caché de páginas en Cloudflare Workers.

h1n054ur/cf-astro-blog-starter

Astro, Hono y D1. Genera páginas de artículos desde la base de datos e incorpora metadatos SEO.

kuc-arc-f/hono_jsx4

Ejemplo más pequeño de generación SSR con Hono y D1.

Repositorios comprobados el 02/12/2026. Para tu caso utilizaría JavaScript o TypeScript con plantillas ligeras, no React SSR completo, para limitar el consumo de CPU. 
GitHub
+2

5.5. ¿Aguanta 30.000 visitas al día?

Sí, potencialmente. La condición es que el número total de peticiones dinámicas permanezca dentro de las 100.000 diarias.

Suponiendo una consulta indexada por página:

Escenario

	

Filas leídas/día

	

Uso de cuota D1




30.000 páginas, una fila por página

	

30.000

	

0,6 %




60.000 páginas, una fila por página

	

60.000

	

1,2 %




90.000 páginas, diez filas por página

	

900.000

	

18 %




30.000 páginas, 100 filas por página

	

3.000.000

	

60 %

La clave es evitar consultas que recorran el catálogo completo.

Una consulta sin índice que escanee 100.000 registros podría consumir toda la cuota diaria de D1 en apenas 50 ejecuciones.

Además, desde el 1 de septiembre de 2026, Cloudflare aplica explícitamente los límites diarios gratuitos de lectura y escritura de D1. 
Changelog
+1

5.6. Despliegue incremental

Crear la infraestructura una sola vez:

Bash
npx wrangler d1 create catalogo-00
npx wrangler d1 execute catalogo-00 \
  --remote --file=schema.sql

Cada noche, Python genera un SQL únicamente con los registros nuevos o modificados.

SQL
INSERT INTO pages (
    path, isbn, title, description,
    payload, updated_at, content_hash
)
VALUES (
    '/libros/ejemplo/',
    'ISBN',
    'Título',
    'Descripción',
    '{}',
    '2026-12-02',
    'hash-contenido'
)
ON CONFLICT(path) DO UPDATE SET
    title = excluded.title,
    isbn = excluded.isbn,
    description = excluded.description,
    payload = excluded.payload,
    updated_at = excluded.updated_at,
    content_hash = excluded.content_hash
WHERE pages.content_hash <> excluded.content_hash;

Ejecutar:

Bash
npx wrangler d1 execute catalogo-00 \
  --remote --file=delta.sql

En producción, generaría el SQL con escape de valores correcto o utilizaría consultas parametrizadas mediante la API.

Documentación: Wrangler D1 Commands.

Con esta arquitectura no necesitas redesplegar el Worker cada noche. Solo cuando cambien las plantillas o el código.

Tiempo estimado: entre 10 segundos y 2 minutos para importar 100–300 registros, dependiendo de cómo se agrupen las consultas. Sin verificar con tus datos.

6. Comparativa de despliegues incrementales

Operación

	

A. Static Assets

	

B. R2/KV

	

C. D1




Añadir 300 libros

	

300 HTML nuevos

	

300 objetos/claves

	

300 registros




Cambiar una ficha

	

Subir su HTML

	

Sustituir objeto

	

Actualizar registro




Cambiar plantilla global

	

Regenerar HTML

	

Regenerar HTML

	

Desplegar plantilla




Cambiar CSS común

	

Un archivo

	

Un archivo

	

Un archivo




Actualizar sitemap

	

Archivos afectados

	

Archivos afectados

	

Archivos afectados




Redesplegar código cada noche

	

Wrangler crea versiones

	

No

	

No




Tiempo orientativo

	

1–8 min

	

0,5–3 min

	

0,2–2 min

Tiempos estimados para la fase de publicación, no para el pipeline completo.

La principal ventaja de D1 aparece cuando modificas un componente presente en todas las páginas: cabecera, navegación, pie, estructura de fichas o un bloque SEO común.

En Static Assets tendrías que regenerar los 100.000 HTML. En D1 bastaría con modificar la plantilla.

7. SEO: cómo migrar sin perder posicionamiento

No hay una ventaja SEO inherente por utilizar Pages, Workers, KV o D1. Lo determinante es la respuesta HTTP y el HTML que reciben los usuarios y los buscadores.

7.1. Contrato obligatorio de publicación

Comprobación

	

Resultado esperado




URL antigua

	

Exactamente la misma




Dominio

	

Sin cambios




Ficha existente

	

HTTP 200




Ficha inexistente

	

HTTP 404




Redirección histórica

	

HTTP 301/308 según contrato actual




Canonical

	

Idéntico al anterior




H1, title y description

	

Conservados




JSON-LD Book

	

Conservado




Enlaces internos

	

Conservados




Robots.txt

	

Accesible




Sitemap

	

Actualizado




HTML sin JavaScript

	

Contenido completo




Open Graph

	

Conservado




Enlaces de afiliación

	

Conservados

Para Static Assets utilizaría la configuración 404-page y los archivos _headers que correspondan.

Fuentes: Static Assets HTML Handling y Static Assets Headers, consultadas el 02/12/2026. 
Cloudflare Workers docs
+2

7.2. Sitemap para 100.000 páginas

Google permite 50.000 URL o 50 MB sin comprimir por sitemap individual.

Yo no apuraría ese límite. Crearía archivos con entre 5.000 y 10.000 URL.

sitemap.xml — índice

sitemap-libros-001.xml

sitemap-libros-002.xml

sitemap-libros-003.xml

…

sitemap-libros-010.xml

sitemap-autores.xml

sitemap-categorias.xml

sitemap-editoriales.xml

sitemap-estaticas.xml

Utilizaría particiones estables para que incorporar 300 libros no obligue a reescribir todos los sitemaps.

lastmod debe representar cambios significativos de contenido y no actualizarse automáticamente en todas las fichas cada noche.

Fuentes: Crear un sitemap y Gestionar índices de sitemaps, consultadas el 02/12/2026. 
Google for Developers
+1

7.3. TTFB esperado

Estos son intervalos orientativos para diseñar las pruebas, no mediciones reales de tu dominio.

TTFB estimado por arquitectura
Milisegundos. Menor es mejor.

Static Assets directos

30–100 ms

Router + Static Assets

40–150 ms

R2/KV con caché

40–150 ms

R2/KV sin caché

80–350 ms

D1 con caché

40–150 ms

D1 sin caché

100–500 ms

Estimaciones sujetas a ubicación, estado de caché, red, consultas y tamaño del contenido.
7.4. Objetivos Core Web Vitals
LCP
≤ 2,5 s

Carga del contenido principal

INP
≤ 200 ms

Capacidad de respuesta

CLS
≤ 0,1

Estabilidad visual

TTFB
≤ 800 ms

Respuesta inicial

Los tres primeros son Core Web Vitals. TTFB es una métrica complementaria.

Fuente: Web Vitals y Time to First Byte. 
web.dev
+1

7.5. Pruebas automatizadas antes de migrar

Incorporaría a tu CI un contrato de equivalencia entre Pages y Workers.

Herramientas:

Herramienta

	

Uso




Lighthouse CI

	

Rendimiento y SEO




Playwright

	

Navegación real




k6

	

Pruebas de carga




Lychee

	

Enlaces rotos




PageSpeed Insights

	

Métricas externas




Google Search Console

	

Indexación y rastreo

Ejemplo de medición desde terminal:

Bash
curl -s -o /dev/null \
  -w 'HTTP=%{http_code} TTFB=%{time_starttransfer} TOTAL=%{time_total}\n' \
  https://davidportodiaz.com/

Mediría separadamente las páginas populares, las recién creadas y las antiguas con escasas visitas. Estas últimas son las más susceptibles de sufrir fallos de caché.

8. Alternativas gratuitas fuera de Cloudflare

He contrastado los límites oficiales de los principales proveedores. Hay alternativas sin límite global explícito de archivos, pero ninguna mejora claramente la combinación de almacenamiento, transferencia y crecimiento de Workers Static Assets para este proyecto.

Proveedor

	

Almacenamiento / archivos

	

Transferencia o cuota

	

Veredicto




Cloudflare Workers

	

20.000 archivos por Worker

	

Assets directos ilimitados

	

Mejor opción




GitHub Pages

	

1 GB por sitio publicado

	

100 GB/mes, límite flexible

	

Insuficiente a largo plazo




Netlify Free

	

Sin límite total por despliegue; 54.000 archivos por directorio

	

300 créditos/mes

	

Insuficiente




Vercel Hobby

	

Sin límite de archivos de salida del build

	

100 GB/mes

	

Alternativa condicionada




Firebase Hosting

	

10 GB

	

10 GB/mes según documentación de cuotas

	

Insuficiente en tráfico




Render Free

	

Sin tope de archivos confirmado

	

5 GB/mes

	

Insuficiente




GitLab Pages

	

1 GB; 200.000 entradas por sitio

	

No verificada cuota equivalente

	

Insuficiente por tamaño

GitHub Pages

Límite de 1 GB por sitio publicado y 100 GB mensuales de transferencia como límite flexible.

Podrías utilizarlo como infraestructura auxiliar para archivos pequeños o un espejo parcial, pero no trasladaría allí el catálogo completo.

Documentación oficial — consultada el 02/12/2026. 
GitHub Docs
+1

Netlify

Es una alternativa técnicamente interesante porque no establece un límite total de archivos por despliegue, aunque sí por directorio. Además, reutiliza archivos previamente subidos.

El problema es su modelo de créditos vigente.

Operación

	

Créditos




Cuota mensual gratuita

	

300




Despliegue a producción

	

15




1 GB transferido

	

20




10.000 peticiones

	

2

Con 30 despliegues nocturnos al mes consumirías 450 créditos únicamente en publicaciones.

Descartado para tu ritmo actual.

Fuentes: Credit-based pricing plans (01/09/2026), Deploy overview (noviembre de 2026). 
Netlify Docs
+2

Vercel

La documentación confirma que no existe un límite superior explícito para los archivos generados como salida durante el build.

Sin embargo:

Límite de 45 minutos por build.

15.000 archivos fuente en despliegues CLI ordinarios, con opción --archive=tgz para superar ese número.

100 MB de archivos estáticos subidos directamente en Hobby.

100 GB mensuales de Fast Data Transfer.

Es técnicamente posible generar un catálogo de 100.000 páginas dentro de su plataforma, pero no ofrece la misma holgura operativa que los Workers repartidos.

Fuentes: Vercel Limits y Vercel Pricing, consultadas el 02/12/2026. 
Vercel
+1

Firebase Hosting

Admite 10 GB de almacenamiento gratuito, suficiente para un catálogo considerable.

Su documentación de cuotas indica 10 GB de transferencia al mes; otras páginas oficiales anuncian 360 MB al día. Existe esa diferencia de presentación entre sus documentos.

Con cualquiera de las dos cifras, la transferencia disponible es demasiado pequeña para tu objetivo.

Fuentes: Hosting Quotas y Firebase Hosting, consultadas el 02/12/2026. 
Firebase
+1

Render

Alojamiento estático mediante CDN, pero con 5 GB mensuales incluidos en su plan gratuito actual.

Fuentes: Render Pricing y Static Sites, consultadas el 02/12/2026. 
Render
+1

GitLab Pages

La documentación recoge un máximo de 200.000 entradas por sitio —incluidos archivos y directorios—, pero GitLab.com limita el tamaño publicado a 1 GB.

Fuentes: GitLab Pages y Application Limits, consultadas el 02/12/2026. 
GitLab Docs
+1

8.1. Por qué el ancho de banda importa más que los archivos
Simulador de transferencia mensual
Páginas vistas/día

30.000

Transferencia efectiva por página

100 KB

Consumo mensual
90 GB

Render

Superado · 5 GB

Firebase

Superado · 10 GB

Netlify (sin otros consumos)

Superado · 15 GB

GitHub Pages

Dentro · 100 GB

Vercel

Dentro · 100 GB

Cloudflare Static Assets

Sin cuota de transferencia indicada

No incluye peticiones de bots ni cuotas adicionales de los proveedores.
9. Plan de implementación por fases
01
P0 · Inmediato

Consolidar el piloto actual de Workers

Mantener las particiones de aproximadamente 9.000 archivos, verificar el router, establecer 404 reales y comprobar la equivalencia del HTML con Pages.

02
P0 · Antes de alcanzar 25.000 páginas

Automatizar publicación incremental

Manifiestos persistentes, despliegues paralelos, verificación de particiones y publicación del sitemap en último lugar.

03
P0 · Escalabilidad de tráfico

Reducir las invocaciones al router

Separar recursos estáticos, Pagefind, CSS e índices. Probar rutas directas a Workers de contenido.

04
P1 · Piloto secundario

D1 con 1.000 fichas representativas

Importar datos, reproducir la plantilla actual y comparar CPU, TTFB, equivalencia SEO y almacenamiento.

05
P1 · Entre 50.000 y 100.000 páginas

Evaluar arquitectura híbrida

Mantener HTML estático para las páginas existentes o de mayor tráfico y utilizar D1 donde aporte ventajas medibles.

9.1. Estructura propuesta dentro de tu repositorio
Texto sin formato
web-escritor/
├── hosting/
│   ├── router/
│   │   ├── src/router.js
│   │   └── wrangler.toml
│   ├── shards/
│   │   ├── catalogo-00/
│   │   ├── catalogo-01/
│   │   └── catalogo-comun/
│   ├── manifests/
│   │   ├── routes.json
│   │   └── deployments.json
│   └── edge-d1/
│       ├── schema.sql
│       ├── templates/
│       └── wrangler.toml
├── scripts/
│   └── hosting/
│       ├── split_assets.py
│       ├── detect_changes.py
│       ├── validate_partitions.py
│       ├── export_d1_delta.py
│       └── smoke_test.py
├── tests/
│   └── hosting/
└── .github/workflows/
    └── deploy-workers.yml

Esta es una estructura propuesta, no una descripción comprobada de los archivos que existen actualmente en tu repositorio.

No crearía cinco workflows independientes. Añadiría un único workflow de publicación con una matriz de particiones.

9.2. Umbrales de vigilancia

Métrica

	

Aviso

	

Intervención




Archivos por Worker

	

12.000

	

16.000




Peticiones dinámicas/día

	

60.000

	

80.000




CPU p99 del router

	

3 ms

	

7 ms




CPU p99 del SSR

	

6 ms

	

8 ms




Almacenamiento por D1

	

350 MB

	

425 MB




Lecturas D1 diarias

	

3 millones

	

4 millones




Escrituras KV diarias

	

700

	

900




Almacenamiento KV

	

700 MB

	

850 MB




Errores HTTP 5xx

	

0,1 %

	

0,5 %

Son umbrales operativos que propongo, no límites oficiales. Dejan margen para responder antes de agotar las cuotas.

10. Riesgos y cómo volver atrás

Riesgo

	

Prioridad

	

Solución




Agotar peticiones del router

	

P0

	

Rutas directas y Static Assets




Saturar una partición

	

P0

	

Reparto equilibrado y umbrales




Alterar URL durante la migración

	

P0

	

Contrato de equivalencia




Publicación parcial entre Workers

	

P0

	

Validación antes de publicar índices




Regeneración completa por cambios menores

	

P1

	

Hashes y dependencias de contenido




Agotar almacenamiento KV

	

P1

	

No utilizar KV como almacén principal




Exceso de CPU SSR

	

P1

	

Plantillas ligeras y caché




Desfase entre HTML y recursos

	

P1

	

Assets versionados por contenido

Rollback de Static Assets

Guardar en cada despliegue los identificadores de versión de todos los Workers afectados.

Bash
npx wrangler rollback VERSION_ID \
  --config shards/00/wrangler.toml

Cloudflare permite volver a una versión anterior. La retención documentada es de 30 días.

También conservaría en GitHub el manifiesto de la última publicación correcta y el commit asociado.

No existe una transacción global automática que publique simultáneamente todos los Workers. Si falla una partición, el workflow debe detectar cuáles llegaron a desplegarse y decidir si reintenta o revierte esas versiones.

Rollback de D1

Diferenciaría dos operaciones:

Revertir el código o las plantillas del Worker.

Revertir los datos importados en D1.

Revertir la versión del Worker no restaura automáticamente el contenido de D1 o KV.

D1 dispone de Time Travel y restauración de estados anteriores. También mantendría los JSON originales en GitHub como fuente de verdad independiente del hosting.

Fuentes: Workers Rollbacks y D1 Time Travel, consultadas el 02/12/2026. 
Cloudflare Workers docs
+1

11. Recomendación final para davidportodiaz.com
Arquitectura de producción propuesta
Static Assets repartidos + router mínimo + piloto D1
Hosting
0 €/mes
Objetivo inicial
100.000 URL
Workers previstos
9–14
Reescritura inicial
Mínima

Conserva el generador Python.

Conserva todas las URL.

Mantiene GitHub Actions y Pagefind.

No necesita contratar R2.

Permite superar las 100.000 fichas mediante particiones.

Mi orden de preferencia sería:

Posición

	

Arquitectura

	

Nota técnica para tu caso




1

	

Static Assets con rutas directas donde sea posible

	

9,5/10




2

	

Static Assets repartidos con router

	

9/10




3

	

Híbrida Static Assets + D1

	

8,5/10




4

	

D1 con generación dinámica completa

	

8/10




5

	

HTML en KV comprimido

	

5/10




—

	

R2

	

Excluido por requisito económico

Las puntuaciones son mi valoración arquitectónica, no resultados de benchmarks.

No abandonaría el piloto que ya tienes. Lo convertiría en la arquitectura definitiva de producción para las próximas 100.000 páginas.

Tu siguiente problema no será el límite de archivos: será evitar que el router consuma innecesariamente las 100.000 peticiones gratuitas diarias y conseguir que la publicación nocturna sea incremental de principio a fin.

Qué queda sin verificar

He contrastado las cuotas, mecanismos de publicación y repositorios públicos con documentación actual. No he ejecutado los ejemplos contra tu cuenta, inspeccionado el código actual de tu repositorio en esta ronda ni medido el tráfico real, el tamaño medio de tus fichas o los tiempos de despliegue.

Tampoco he encontrado un benchmark público concluyente que demuestre exactamente la combinación de 100.000 páginas, 30.000 visitas diarias y tu arquitectura concreta a coste cero.

Por eso condicionaría la migración definitiva a tres mediciones: tamaño real de cada partición, peticiones facturables del router y equivalencia SEO entre Pages y Workers. Son las tres pruebas que determinarán si tu piloto está preparado para convertirse en producción.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High
