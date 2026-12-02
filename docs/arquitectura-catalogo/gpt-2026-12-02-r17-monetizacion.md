ChatGPT dijo:
Auditoría de monetización de davidportodiaz.com

Fecha de comprobación: 2 de diciembre de 2026.

Con 17.291 fichas de libros, 808 páginas de autor y 18.656 URL en el sitemap, tienes una infraestructura de catálogo considerable. Sin embargo, la monetización depende prácticamente de un único anunciante y de que Google consiga llevar tráfico hasta las fichas individuales.

El problema no es la falta de libros. Es el rendimiento económico de cada visita.

Mi propuesta es evolucionar hacia un buscador y recomendador literario multitienda, sin convertir la web en otro escaparate comercial de Amazon y sin añadir más dependencias al proceso nocturno de GitHub Actions.

He encontrado webs españolas que ya utilizan modelos similares, programas de afiliación vigentes y dos cambios recientes en los requisitos de las redes publicitarias que afectan directamente a tu proyecto.

0. Resumen ejecutivo: prioridades de implementación

Prioridad

	

Acción

	

Coste inicial

	

Trabajo estimado

	

Potencial




P0

	

Medición propia de clics

	

0 €

	

2-3 h

	

Muy alto




P0

	

Añadir Casa del Libro

	

0 €

	

2-4 h

	

Alto




P0

	

Optimizar el bloque de compra

	

0 €

	

2-3 h

	

Alto




P0

	

Listas de recomendaciones con intención de compra

	

0 €

	

3-5 h

	

Muy alto




P1

	

Aprovechar páginas de autores y sagas

	

0 €

	

3-5 h

	

Alto




P1

	

Afiliación de audiolibros

	

0 €

	

2 h

	

Alto




P1

	

Newsletter temática automatizada

	

0 €*

	

2-4 h

	

Medio-alto




P1

	

Patrocinios editoriales

	

0 €

	

3 h

	

Alto, irregular




P2

	

Google AdSense

	

0 €

	

1-2 h

	

Bajo con poco tráfico




P2

	

Comparador de precios actualizado

	

Variable

	

8-20 h

	

Medio-alto




P3

	

Newsletter de pago

	

Variable

	

Recurrente

	

Bajo inicialmente




P3

	

Ezoic y Mediavine Journey

	

—

	

—

	

Descartados por ahora

Dentro de las cuotas gratuitas disponibles. Las horas son estimaciones de implementación, no tiempos comprobados sobre tu repositorio.

La primera inversión debe hacerse en medir y convertir el tráfico existente. No implementaría las doce iniciativas simultáneamente.

1. Afiliación: Amazon frente al resto de librerías

La primera conclusión de la investigación es que Amazon no tiene una comisión especialmente baja en libros. El problema es que dispone de una ventana de atribución más corta que varios de sus competidores y actualmente no ofreces una alternativa al comprador.

1.1. Programas disponibles en España

Condiciones públicas consultadas el 02/12/2026. Cuando un anunciante no publica una tarifa concreta, la marco como no verificada en lugar de extrapolar cifras antiguas.

Programa

	

Comisión

	

Atribución

	

Red

	

Prioridad




Amazon

	

5 % en libros y Kindle

	

24 h

	

Propia

	

P0




Casa del Libro

	

5 % base

	

30 días

	

Awin

	

P0




Fnac España

	

1,5–5 % según categoría

	

10 días

	

Awin

	

P1




El Corte Inglés

	

Sin verificar

	

Sin verificar

	

Pendiente

	

P3




Abacus

	

Sin verificar

	

30 días

	

Awin

	

P1




Kobo

	

Hasta 5 %

	

14 días

	

Rakuten

	

P1




Audible

	

Recompensas por altas; importe variable

	

Sin verificar

	

Amazon / Target Circle

	

P1




Storytel

	

Por conversión válida; importe privado

	

Sin verificar

	

Adtraction

	

P1




Nextory

	

Sin verificar

	

Sin verificar

	

Adtraction

	

P1




IberLibro

	

5 %

	

30 días

	

Impact

	

P1




Agapea

	

Sin verificar

	

Sin verificar

	

TradeTracker

	

P1




TodosTusLibros

	

Programa público no localizado

	

—

	

—

	

P3




Bookshop.org España

	

Cesó su actividad española en 2023

	

—

	

—

	

Descartado

Fuentes oficiales de comisiones y atribución: 
Help
+8
 El cierre de Bookshop.org España está documentado también en una publicación del 24/04/2025. 
ecijaweb.com

Casa del Libro merece especial atención: Awin declara un ticket medio de aproximadamente 31 €, una comisión base del 5 % y 30 días de atribución. No publica un mínimo numérico de visitas para solicitar acceso. 
ui.awin.com

En los demás programas no he podido comprobar umbrales específicos de tráfico, salvo Amazon, que solicita tres ventas cualificadas durante los primeros 180 días y considera normalmente un mínimo de diez publicaciones originales al evaluar nuevas solicitudes. 
Ayuda

1.2. Las redes de afiliación que utilizaría

Red

	

Utilidad para tu web

	

Acción




Awin

	

Casa del Libro, Fnac y Abacus

	

Registrarse primero




Adtraction

	

Storytel y Nextory

	

Registrarse después




TradeTracker

	

Agapea

	

Solicitar programa




Rakuten Advertising

	

Kobo

	

Interesante para ebook




Impact

	

IberLibro

	

Fondo editorial y descatalogados




Tradedoubler

	

Explorar otros anunciantes

	

Secundario




Webgains

	

Ampliación futura

	

Secundario

No he localizado en Tradedoubler o Webgains un programa español de venta de libros suficientemente atractivo y con condiciones públicas verificables que justifique priorizarlos sobre Awin.

Tampoco utilizaría el programa de Viajes El Corte Inglés ni el de venta de entradas como prueba de que su tienda de libros admite afiliados actualmente: son programas distintos.

1.3. Tres soluciones reales de afiliación

A. Amazon + Casa del Libro

Mantener Amazon y añadir una segunda opción de compra en las fichas donde coincida el ISBN.

Ejemplo: CuentosContigo · 19/08/2026

Ver su modelo de afiliación

P0

B. Tres librerías con enlaces directos

Amazon, Casa del Libro y Abacus o Fnac. Especialmente interesante para novedades, sagas y libros infantiles.

Ejemplo: El siguiente libro · diciembre de 2026

Ver sus recomendaciones y tiendas

C. Afiliación por suscripción de audiolibros

Audible, Storytel y Nextory. Monetizar altas, no exclusivamente ventas unitarias de libros.

Ejemplo: Top de Audiolibros · consultado el 02/12/2026

Ver su modelo de negocio

Caso de crecimiento de Nextory en España mediante afiliación

Solución

	

Coste

	

Riesgo comercial

	

Prueba en un día




Amazon + Casa del Libro

	

0 €

	

Bajo

	

Solicitar alta y preparar 50 fichas




Tres librerías

	

0 €

	

Medio: dispersión de clics

	

Prototipo en 25 fichas




Audiolibros

	

0 €

	

Medio: menor afinidad de parte del público

	

Crear una guía comparativa y 20 enlaces

La aprobación de los programas puede tardar más de un día. Es posible preparar las integraciones y solicitar acceso en una jornada, pero no garantizar su activación.

1.4. Cómo automatizar Awin sin colapsar Actions

Utilizaría sus catálogos de productos descargables y un cruce local por ISBN.

Flujo:

Feed de librería → normalizar ISBN → cruzar catálogo → guardar coincidencias → generar HTML

Fuentes técnicas:

Awin Product Feed Publisher Guide, publicada el 02/04/2026.

API para generar enlaces de afiliación, documentación consultada el 02/12/2026.

Generador de enlaces profundos, consultado el 02/12/2026.

Estructura propuesta para cada edición:

JSON
{
  "isbn": "9791388204166",
  "offers": {
    "amazon": {
      "url": null,
      "available": null,
      "price": null,
      "checked_at": null
    },
    "casadellibro": {
      "url": null,
      "available": null,
      "price": null,
      "checked_at": null
    },
    "fnac": null,
    "abacus": null
  }
}

Los valores nulos son deliberados: solo se incorporan ofertas verificadas.

No haría 17.291 peticiones HTTP individuales a cada librería. Descargaría sus feeds cuando estén disponibles para tu cuenta, realizaría el cruce en Python y reutilizaría los resultados durante varios días.

Regla de funcionamiento: si una librería falla, conservar su último catálogo válido. La actualización de afiliados nunca debe impedir que se publiquen libros nuevos.

2. Diseño del bloque de compra que más puede convertir

He consultado directamente una ficha de tu web:

La copa mancillada — davidportodiaz.com

En la versión recuperada aparecen:

Tapa dura: 23,70 €.

Tapa blanda: 19 €.

Kindle: búsqueda sin precio comprobado.

Audiolibro: búsqueda sin precio comprobado.

Botón principal de compra en Amazon.

También he comprobado que en el catálogo general los títulos de numerosos libros enlazan directamente a Amazon, mientras que la ficha interna queda como enlace secundario. 
Robert Jackson Bennett
+1

Aquí hay dos oportunidades: simplificar la decisión de compra y conseguir que una mayor proporción de visitantes navegue por tus fichas.

2.1. Tres diseños posibles
MODELO A · Botón principal y tienda alternativa

La copa mancillada

Robert Jackson Bennett · 480 páginas
23,70 €
Tapa dura · Amazon

Comprar en Amazon

Consultar en Casa del Libro ↗

Una decisión principal y una alternativa visible.
MODELO B · Comparador de librerías

Dónde comprar esta edición

Amazon

Tapa dura

23,70 €

Ver tienda ↗

Casa del Libro

Tapa dura

Consultar

Ver tienda ↗

Fnac

Tapa dura

Consultar

Ver tienda ↗

Permite elegir librería sin confundir ediciones diferentes.
MODELO C · Elegir primero el formato

Elige cómo quieres leerlo

Tapa dura

23,70 €

Tapa blanda

19,00 €

Libro electrónico
Audiolibro

Comprar tapa dura

Mostrar alternativas para el formato seleccionado.
Prototipos ilustrativos, no ofertas en directo. Los precios de Amazon proceden de la ficha consultada; no he verificado precios en las otras tiendas.
2.2. Qué diseños utilizan otras webs

Web real

	

Modelo observable




CuentosContigo

	

Afiliación con Amazon y Casa del Libro




El siguiente libro

	

Varias tiendas y recomendaciones




ComparaLibros

	

Comparación por ISBN, precio y gastos de envío

Los tres modelos existen en webs españolas consultadas en 2026. 
CuentosContigo
+2

No publican sus porcentajes de conversión ni sus ingresos por posición del botón. Por tanto, sería incorrecto asegurar que uno de ellos consigue más ventas basándose únicamente en que esté implantado.

2.3. Qué implementaría en tu web

Empezaría por el modelo A en las fichas individuales y evolucionaría al C cuando existan datos fiables de otras ediciones.

Elemento

	

Decisión




Título del libro en el catálogo

	

Enlace a tu ficha interna




Portada en el catálogo

	

Enlace a tu ficha interna




Botón principal

	

Comprar edición concreta




Botón secundario

	

Otra librería




Precios

	

Solo cuando estén comprobados




Ebook y audio

	

Mostrar como disponibles únicamente cuando se conozca




Móvil

	

Botón de compra de ancho completo




Enlaces comerciales

	

HTML estático con rel="sponsored"




Segundo bloque de compra

	

Después de las recomendaciones afines

Esto permite mantener enlaces comerciales directos sin cargar bibliotecas JavaScript adicionales.

Google recomienda ofrecer alternativas entre vendedores cuando aporten valor a una recomendación, así como análisis y comparaciones útiles para el lector. 
Google for Developers

No añadiría datos estructurados de precios o disponibilidad inventados ni fichas de comerciante que presenten tu web como la tienda que vende el libro.

Fuentes: Google: recomendaciones de calidad y datos estructurados de productos, consultadas el 02/12/2026.

2.4. Prueba A/B gratuita

Seleccionaría las 200 fichas que más visitas reciben según Search Console o Cloudflare.

Grupo

	

Variante




100 fichas

	

Amazon como botón principal




100 fichas

	

Amazon principal + Casa del Libro secundario

Los grupos deben tener tráfico e intención de compra comparables. Mantén cada variante estable y mide también las ventas finales, no solo el clic.

Coste: 0 €. Trabajo: 2-3 horas. Riesgo: bajo.

La prueba se puede poner en marcha en un día, pero con poco tráfico necesitarás varias semanas para obtener conclusiones razonables.

3. Medición gratuita de clics por ficha, tienda y posición

Esta es la mejora que implementaría antes que ninguna otra. Actualmente puedes estar perdiendo ingresos sin saber si el problema está en el tráfico, en el diseño o en la conversión de Amazon.

3.1. Comparativa de soluciones

Característica

	

Cloudflare Web Analytics

	

Worker + D1

	

Plausible CE




Coste de software

	

0 €

	

0 €

	

0 €




Visitas por página

	

Sí

	

Opcional

	

Sí




Clics externos

	

No nativo

	

Sí

	

Sí




Clics por ISBN

	

No

	

Sí

	

Sí




Clics por posición

	

No

	

Sí

	

Sí




Eventos personalizados

	

No

	

Sí

	

Sí




Cookies de terceros para medir

	

No

	

No necesarias

	

No necesarias




Servidor propio

	

No

	

No

	

Sí




Mantenimiento

	

Mínimo

	

Mínimo

	

Medio




Recomendación

	

Complementario

	

Principal

	

No prioritario

Cloudflare confirma expresamente que Web Analytics todavía no admite eventos personalizados. Plausible sí permite registrar clics externos y propiedades adicionales. 
Cloudflare Web Analytics docs
+1

Las tres soluciones cuentan con documentación y software disponibles, pero no he encontrado pruebas públicas que identifiquen la infraestructura analítica interna de las webs literarias españolas estudiadas.

3.2. Solución A: Cloudflare Web Analytics

Mantenerlo para conocer las páginas más visitadas, procedencia del tráfico y rendimiento general.

Coste: 0 €.

Riesgo: insuficiente granularidad.

Prueba: habilitarlo y consultar las fichas que reciben más visitas.

Ingresos directos: ninguno; sirve para localizar oportunidades.

Documentación oficial — consultada el 02/12/2026.

3.3. Solución B: Worker + D1

Es la arquitectura que elegiría. Cloudflare D1 incluye 100.000 filas escritas al día en su plan gratuito, margen considerable para el tráfico actual de tu web. 
Cloudflare D1 docs

El funcionamiento sería:

La compra no depende del sistema de medición. Si falla el Worker, el enlace sigue funcionando.

HTML generado por Python:

HTML
<a href="{{ affiliate_url }}"
   data-affiliate="amazon"
   data-isbn="9791388204166"
   data-position="primary"
   rel="sponsored noopener"
   target="_blank">
  Comprar en Amazon
</a>

JavaScript común a todas las fichas:

JavaScript
document.addEventListener("click", (event) => {
  const link = event.target.closest("a[data-affiliate]");
  if (!link || !event.isTrusted) return;

  const payload = JSON.stringify({
    isbn: link.dataset.isbn,
    store: link.dataset.affiliate,
    position: link.dataset.position,
    page: location.pathname
  });

  if (!navigator.sendBeacon("/api/affiliate-click", payload)) {
    fetch("/api/affiliate-click", {
      method: "POST",
      body: payload,
      keepalive: true
    }).catch(() => {});
  }
});

Base de datos schema.sql:

SQL
CREATE TABLE IF NOT EXISTS affiliate_clicks (
    day TEXT NOT NULL,
    isbn TEXT NOT NULL,
    store TEXT NOT NULL,
    position TEXT NOT NULL,
    page TEXT NOT NULL,
    clicks INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (day, isbn, store, position, page)
);

Worker src/index.js:

JavaScript
export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname !== "/api/affiliate-click") {
      return new Response(null, { status: 404 });
    }

    if (request.method !== "POST") {
      return new Response(null, { status: 405 });
    }

    if (request.headers.get("Origin") !== url.origin) {
      return new Response(null, { status: 403 });
    }

    try {
      const raw = await request.text();
      if (raw.length > 2000) {
        return new Response(null, { status: 413 });
      }

      const { isbn, store, position, page } = JSON.parse(raw);

      const stores = [
        "amazon", "casadellibro", "fnac", "abacus",
        "kobo", "audible", "storytel", "nextory",
        "iberlibro", "agapea"
      ];

      const positions = [
        "primary", "secondary", "format",
        "related", "list", "author"
      ];

      if (
        typeof isbn !== "string" ||
        !/^\d{13}$/.test(isbn) ||
        !stores.includes(store) ||
        !positions.includes(position) ||
        typeof page !== "string" ||
        !page.startsWith("/") ||
        page.length > 500
      ) {
        return new Response(null, { status: 400 });
      }

      const day = new Date().toISOString().slice(0, 10);

      await env.DB.prepare(`
        INSERT INTO affiliate_clicks
          (day, isbn, store, position, page)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(day, isbn, store, position, page)
        DO UPDATE SET clicks = clicks + 1
      `).bind(day, isbn, store, position, page).run();

      return new Response(null, { status: 204 });
    } catch {
      return new Response(null, { status: 400 });
    }
  }
};

Configuración wrangler.toml para un Worker independiente:

toml
name = "book-affiliate-analytics"
main = "src/index.js"
compatibility_date = "2026-12-02"

routes = [
  { pattern = "davidportodiaz.com/api/affiliate-click", zone_name = "davidportodiaz.com" }
]

[[d1_databases]]
binding = "DB"
database_name = "book-analytics"
database_id = "REEMPLAZAR_CON_ID_REAL"

Instalación:

Bash
npm install --save-dev wrangler

npx wrangler login

npx wrangler d1 create book-analytics

npx wrangler d1 execute book-analytics \
  --remote --file=schema.sql

npx wrangler deploy

Si prefieres integrarlo en el Worker que ya sirve tus archivos estáticos, utiliza una ruta selectiva run_worker_first para /api/affiliate-click y conserva el resto del tráfico en Static Assets.

Fuentes técnicas oficiales, consultadas el 02/12/2026:

Inicio rápido D1 · API de D1 · Precios · Rutas de Workers · Enrutamiento de archivos estáticos.

Consulta de resultados:

SQL
SELECT
    store,
    position,
    SUM(clicks) AS total
FROM affiliate_clicks
WHERE day >= DATE('now', '-30 days')
GROUP BY store, position
ORDER BY total DESC;

Esto permitirá conocer qué tienda y qué posición generan más clics, sin registrar identificadores personales de los visitantes.

El código está preparado conforme a las API documentadas, pero no lo he desplegado ni probado contra tu infraestructura real. Compruébalo primero con wrangler dev, cinco clics manuales y una consulta a D1. Los clics registrados serán aproximados, no necesariamente humanos únicos ni ventas confirmadas.

3.4. Solución C: Plausible Community Edition

Repositorio público:

github.com/plausible/community-edition

Instalación inicial, siguiendo la versión que muestra actualmente su repositorio:

Bash
git clone -b v3.2.2 --single-branch \
  https://github.com/plausible/community-edition \
  plausible-ce

cd plausible-ce

Configurar el dominio, las variables de entorno indicadas en el README y levantar los servicios:

Bash
docker compose up -d

Dispone de eventos personalizados y seguimiento de enlaces externos. El software es gratuito, pero requiere infraestructura disponible continuamente.

Para tu caso, no compensa depender de otro servicio ejecutándose en el PC Windows. Ya tienes suficientes dependencias locales con Edge y CDP.

Una cuarta alternativa especialmente interesante es Cloudflare Workers Analytics Engine, con una asignación gratuita anunciada de 100.000 eventos escritos diarios. Es incluso más sencillo para telemetría, aunque D1 permite controlar directamente la agregación y conservación de los datos. 
Cloudflare Analytics docs

4. Otras fuentes de ingresos compatibles con una web pequeña
4.1. Publicidad: cambios importantes en 2026

Plataforma

	

Requisitos actuales

	

¿La utilizaría?




Google AdSense

	

Sin mínimo público de tráfico

	

Más adelante




Ezoic

	

250.000 usuarios activos mensuales, salvo excepciones o incubadora

	

No




Journey by Mediavine

	

5.000 sesiones mensuales procedentes de países determinados y dominio de al menos cuatro meses

	

No, inicialmente

Atención a Journey: actualizó sus requisitos el 18 de noviembre de 2026. La página actual menciona Estados Unidos, Reino Unido, Canadá, Australia, Alemania, Francia y Países Bajos. España no aparece entre esos mercados. Muchos artículos anteriores todavía hablan de un mínimo general de 1.000 sesiones. 
Journey
+2

Ezoic también modificó sus requisitos en febrero de 2026. No tomaría como referencia los artículos antiguos que anuncian que cualquiera puede entrar sin tráfico mínimo. 
Ezoic Support

Para una web literaria española de tráfico pequeño utilizaría una hipótesis de planificación de 0,50–3 € de RPM publicitario por cada mil páginas vistas. No es una tarifa verificada de estas plataformas.

Páginas vistas al mes

	

Ingreso publicitario estimado




5.000

	

2,50–15 €




10.000

	

5–30 €




25.000

	

12,50–75 €




50.000

	

25–150 €




100.000

	

50–300 €

No me parece una recompensa suficiente para añadir publicidad a todas las fichas ahora mismo.

4.2. Tres modelos alternativos con ejemplos reales

A. Newsletter patrocinada

Lecturalia — Patrocina Lectuletter

Publica una tarifa de 250 € por edición patrocinada y declara aproximadamente 4.800 suscriptores. Fuente consultada el 02/12/2026.

250 €
Tarifa anunciada por edición, no ventas confirmadas.

B. Suscripción literaria de pago

La intimidad compartida

Proyecto literario iniciado en marzo de 2025, con contenidos exclusivos, encuentros y clases.

6 €/mes
Precio de suscripción publicado.

C. Selecciones editoriales y promoción de novedades

Promociones de Editorial Círculo Rojo

Comercializa acciones de promoción y visibilidad de libros. Demuestra que existe una oferta comercial dirigida a autores y novedades, aunque no conocemos sus ventas reales.

Oferta consultada el 02/12/2026.

Fuentes: 
El blog de literatura de Lecturalia
+2

4.3. Qué vendería directamente a editoriales

Crearía una página /recomendaciones/publicidad/ con un pequeño catálogo de servicios.

Estos serían precios iniciales de prueba propuestos para tu web, no tarifas de mercado comprobadas.

Servicio

	

Precio piloto




Novedad editorial destacada durante 7 días

	

19 €




Espacio patrocinado en una lista temática

	

29 €




Patrocinio de una newsletter

	

39 €




Campaña temática web + newsletter

	

59 €




Patrocinio mensual de una sección

	

99 €

El valor debe estar en la exposición y en llegar a lectores interesados por género, no en vender valoraciones positivas ni alterar las recomendaciones editoriales.

Una única campaña de 59 € puede producir más ingresos que decenas de miles de páginas vistas con publicidad convencional.

Prueba en un día: preparar la página comercial, extraer las estadísticas reales de visitas y suscriptores, y presentar la propuesta a diez editoriales pequeñas o medianas con novedades afines.

Coste: 0 €. Riesgo: no conseguir respuesta o necesitar más audiencia antes de cerrar ventas.

4.4. Newsletter: aprovechar Brevo

Ya tienes la herramienta. No introduciría Substack, Mailchimp ni una plataforma adicional por ahora.

Brevo mantiene 300 envíos diarios en su plan gratuito. 
Inicio

Propondría estos boletines:

Boletín

	

Frecuencia

	

Monetización




Novedades literarias

	

Semanal

	

Afiliación y patrocinio




Fantasía y romantasy

	

Semanal

	

Afiliación segmentada




Thriller y novela negra

	

Semanal

	

Afiliación segmentada




Próximos lanzamientos

	

Mensual

	

Patrocinio editorial




Libros que quizá te perdiste

	

Mensual

	

Afiliación de fondo

No lanzaría cinco boletines independientes desde el principio. Empezaría con uno semanal en el que cada lector pudiera seleccionar sus géneros.

La automatización puede producir el contenido directamente desde tu catálogo Python, enlazando a las fichas internas de la web. Así conviertes una visita puntual en tráfico recurrente.

5. Qué páginas tienen mayor potencial de conversión

He localizado varios ejemplos actuales que reproducen exactamente los tipos de página que puedes construir con tu catálogo.

No existen datos públicos suficientes para determinar qué clase de página convierte mejor en términos de ventas reales en estas webs. La siguiente clasificación es una hipótesis basada en la intención del visitante y debe validarse con tus propios clics e ingresos.

Tipo de página

	

Intención de compra

	

Potencial SEO

	

Trabajo




Libros de una saga en orden

	

Muy alta

	

Alto

	

Bajo




Libros parecidos a otro

	

Muy alta

	

Alto

	

Bajo-medio




Mejores libros de un subgénero

	

Alta

	

Alto

	

Medio




Novedades del mes

	

Alta

	

Alto

	

Bajo




Por dónde empezar con un autor

	

Alta

	

Alto

	

Bajo




Qué libro regalar

	

Muy alta

	

Alto, estacional

	

Medio




Próximos lanzamientos

	

Alta

	

Alto

	

Bajo




Ficha individual de libro

	

Variable

	

Alto

	

Bajo




Catálogo general sin selección

	

Media-baja

	

Medio

	

Bajo

5.1. Solución A: listas temáticas y de descubrimiento

Lectores.app

Selección anual por géneros, con criterios de inclusión definidos.

Los mejores libros de 2026

Publicación: noviembre de 2026.

Qué leer cuando

Comparaciones entre libros según sus semejanzas y diferencias.

Ver sus artículos

Ejemplos publicados el 29/09/2026.

El siguiente libro

Novedades, órdenes de lectura y recomendaciones con enlaces a distintas librerías.

Novedades literarias

Actualización: diciembre de 2026.

Fuentes: 
Lectores
+2

Comenzaría con estas quince páginas. Las rutas son propuestas, no páginas cuya existencia haya verificado en tu dominio.

Páginas propuestas

	

Prioridad




/recomendaciones/mejores-libros-fantasia/

	

P0




/recomendaciones/mejores-libros-romantasy/

	

P0




/recomendaciones/mejores-libros-thriller-psicologico/

	

P0




/recomendaciones/mejores-libros-novela-negra/

	

P0




/recomendaciones/libros-parecidos-a-alas-de-sangre/

	

P0




/recomendaciones/libros-parecidos-a-la-asistenta/

	

P0




/recomendaciones/libros-parecidos-a-harry-potter/

	

P0




/recomendaciones/novedades/diciembre-2026/

	

P0




/recomendaciones/proximos-lanzamientos/

	

P0




/recomendaciones/sagas/

	

P0




/recomendaciones/libros-para-regalar-en-navidad/

	

P0




/recomendaciones/fantasia-sin-romance/

	

P1




/recomendaciones/novelas-autoconclusivas-fantasia/

	

P1




/recomendaciones/libros-cortos-para-adultos/

	

P1




/recomendaciones/mejores-audiolibros/

	

P1

Las priorizaría finalmente según las consultas e impresiones que ya tenga tu dominio en Search Console, no según una estimación genérica de volumen.

5.2. Solución B: aprovechar los datos de autores y sagas

Las 808 páginas de autor son un activo comercial que no requiere obtener miles de nuevos ISBN.

Por ejemplo, una página sobre Rebecca Yarros puede resolver varias decisiones de compra:

Por dónde empezar a leer a la autora.

Orden de la serie Empíreo.

Novelas románticas independientes.

Diferencias entre ediciones.

Libros de autoras similares.

Enlaces para adquirir el siguiente volumen.

Es especialmente interesante porque un lector que termina una saga puede adquirir varios libros consecutivos.

El siguiente libro ofrece precisamente un sistema que permite marcar libros leídos y localizar el siguiente. Es una funcionalidad que puedes reproducir con datos estáticos y almacenamiento local en el navegador. 
Libros recomendados y en orden

Coste: 0 €. Riesgo: órdenes de lectura incorrectos. Prueba en un día: cinco autores con sagas verificadas y un selector de libros pendientes.

5.3. Solución C: novedades y calendario editorial

Tu proceso nocturno ya incorpora libros nuevos. Ese trabajo puede alimentar simultáneamente:

Salida

	

Fuente




Novedades semanales

	

Fecha editorial de publicación




Novedades mensuales

	

Fecha + género




Próximos lanzamientos

	

Fecha futura comprobada




Newsletter semanal

	

Selección de novedades




Publicación en Pinterest

	

Portada y metadatos




Telegram por género

	

Selección diaria




Listas de regalos

	

Género, público y criterios de selección

Casa del Libro y Planeta de Libros mantienen páginas actualizadas de novedades y selecciones temáticas, consultadas el 02/12/2026.

En tu caso, el coste adicional puede ser mínimo si todas las salidas consumen el mismo conjunto de datos y no repiten llamadas a ChatGPT.

5.4. Cómo automatizar sin generar miles de páginas redundantes

Crearía un manifiesto editorial de listas, en lugar de generar automáticamente todas las combinaciones posibles de género, edad, formato, editorial y fecha.

YAML
lists:
  - slug: mejores-libros-romantasy
    title: Libros de romantasy recomendados
    genre: romantasy
    audience: adultos
    min_candidates: 12
    max_items: 20
    selection: editorial
    refresh: weekly
    indexable: true

  - slug: novedades-diciembre-2026
    title: Novedades literarias de diciembre de 2026
    publication_from: "2026-12-01"
    publication_to: "2026-12-31"
    min_candidates: 8
    max_items: 30
    selection: verified_release
    refresh: daily
    indexable: true

El generador debería aplicar criterios comprobables:

Python
Ejecutar
def select_books(books, genre, limit=20):
    selected = []
    seen = set()


    for book in books:
        if book.get("genre") != genre:
            continue


        work_id = book.get("work_id")


        if not work_id or work_id in seen:
            continue


        if not book.get("editorial_reason_verified"):
            continue


        if not book.get("editorial_selected"):
            continue


        selected.append(book)
        seen.add(work_id)


        if len(selected) >= limit:
            break


    return selected

Los campos son una propuesta de esquema. Habría que adaptarlos al JSON real de tu repositorio.

Cada lista debe aportar una razón concreta para elegir cada libro, diferencias respecto a las otras opciones y datos que ayuden a decidir. No llamar «mejores» a los primeros veinte resultados que coincidan con un género.

Google describe precisamente el valor del análisis original y de las recomendaciones orientadas al lector en su documentación de contenido útil y recomendaciones de calidad, consultada el 02/12/2026.

Empezaría con 15 listas, no con 1.500. Solo ampliaría la producción cuando las primeras demuestren que atraen visitas y generan clics.

6. ¿Cuánto dinero puedes ganar realmente?

La cifra de 7.785 URL indexadas no permite conocer tus ingresos potenciales. Necesitamos visitas, clics comerciales, conversión, importe medio de pedido y comisión efectiva.

Esta calculadora permite simular diferentes escenarios.

SIMULADOR MENSUAL DE MONETIZACIÓN
Ingresos mensuales
93,75 €
Proyección anual
1125,00 €
Páginas vistas mensuales
10.000
Porcentaje de clics de compra

15 %

Conversión de clic a pedido

5 %

Importe medio del pedido

25 €

Comisión efectiva

5 %

Altas mensuales de audiolibros

0

Recompensa hipotética por alta

5 €

Patrocinios mensuales

0 €

RPM publicitario

0,00 €

Afiliación de libros

93,75 €

Audiolibros

0,00 €

Patrocinios

0,00 €

Publicidad

0,00 €

1500 clics comerciales y aproximadamente 75 pedidos mensuales.
Restablecer escenario

Todos los valores iniciales, excepto las comisiones públicas indicadas anteriormente, son hipótesis ajustables. No corresponden a tus estadísticas reales ni a ingresos garantizados.

Escenario de crecimiento sin publicidad
Afiliación de libros
Afiliación + audio + patrocinio
0 €
400 €
800 €
1,2 mil €
1,6 mil €
5.000
10.000
25.000
50.000
100.000
5.000: Afiliación de libros 47 €, Afiliación + audio + patrocinio 72 €
10.000: Afiliación de libros 94 €, Afiliación + audio + patrocinio 183 €
25.000: Afiliación de libros 234 €, Afiliación + audio + patrocinio 359 €
50.000: Afiliación de libros 469 €, Afiliación + audio + patrocinio 719 €
100.000: Afiliación de libros 938 €, Afiliación + audio + patrocinio 1,4 mil €
Simulación con un 15 % de clics comerciales, un 5 % de conversión, ticket de 25 € y comisión del 5 %. El escenario diversificado añade cantidades hipotéticas crecientes por audio y patrocinios. No constituye una previsión validada.

El principal objetivo debería ser elevar los ingresos por cada mil visitas antes de intentar multiplicar el tráfico.

7. Arquitectura: que la monetización no empeore GitHub Actions

Teniendo en cuenta tus problemas actuales con los 34 workflows, los 429, los conflictos de ramas y la dependencia del navegador, separaría las funciones comerciales del proceso de importación.

Proceso

	

Frecuencia

	

¿Necesita ChatGPT?




Importación de libros

	

Nocturna

	

No para metadatos




Actualización de afiliados

	

Cada 3–7 días

	

No




Generación de listas

	

Diaria o semanal

	

No para selección determinista




Textos editoriales

	

Por lotes nuevos

	

Sí, cuando aporte valor




Registro de clics

	

Tiempo real

	

No




Newsletter

	

Semanal

	

No necesariamente




Informe de ingresos

	

Semanal

	

No

No introduciría un nuevo workflow obligatorio por cada programa de afiliación. Tampoco haría que una caída de Awin, Amazon o Storytel bloquee la generación de las fichas.

La medición comercial debe funcionar incluso si el ordenador está apagado y GitHub tiene cien ejecuciones en cola.

8. Plan de ejecución en siete jornadas
Lista de implementación
0/13
Día 1

Solicitar Casa del Libro, Fnac y Abacus en Awin.

Día 1

Exportar los últimos 90 días de estadísticas y comisiones de Amazon.

Día 2

Implantar el Worker de medición y D1.

Día 2

Cambiar los títulos del catálogo para enlazar a las fichas internas.

Día 3

Preparar los dos bloques de compra para el experimento A/B.

Día 3

Cruzar por ISBN las primeras 200 fichas con las tiendas disponibles.

Día 4

Publicar cinco listas de libros parecidos.

Día 4

Publicar cinco selecciones temáticas.

Día 5

Mejorar las cinco páginas de autores con mayor tráfico.

Día 5

Solicitar Audible, Storytel y Nextory.

Día 6

Generar una newsletter semanal con el catálogo existente.

Día 7

Publicar la página comercial y preparar diez propuestas editoriales.

Día 7

Revisar clics, errores, rendimiento y primeras conversiones.

Copiar plan

Los indicadores que utilizaría para evaluar el proyecto son:

Indicador

	

Qué permite decidir




Clics comerciales / visitas

	

Rendimiento del bloque de compra




Ingresos / clic comercial (EPC)

	

Rentabilidad de cada tienda




Ingresos / 1.000 visitas

	

Rentabilidad real de cada tipo de página




Ventas / clics

	

Conversión del anunciante




Suscriptores / visitas

	

Capacidad de generar audiencia recurrente




Ingresos / tipo de página

	

Qué contenido merece ampliarse




Horas de mantenimiento

	

Rentabilidad de la automatización

Para medir el EPC y las conversiones finales tendrás que cruzar D1 con los informes de Amazon, Awin y las demás redes. Los clics por sí solos no son suficientes.

9. Conclusión: dónde concentraría el esfuerzo

Medición y optimización de afiliación

35 %

Listas, sagas y páginas de autor

30 %

Nuevas librerías

15 %

Newsletter

10 %

Audiolibros

5 %

Patrocinios

5 %

Distribución propuesta del tiempo de desarrollo durante el primer mes.

No invertiría ahora en publicidad, servidores adicionales, newsletter de pago ni un comparador de precios en tiempo real para los 17.291 libros.

Sí invertiría en convertir la web en un sitio que ayude a decidir qué leer, en qué orden, en qué formato y dónde comprarlo.

Hay tres competidores que estudiaría especialmente:

El siguiente libro: estructura comercial y órdenes de lectura.

Qué leer cuando: recomendaciones por afinidad literaria.

Lecturalia: construcción de audiencia recurrente y comercialización de su newsletter.

Alcance de la comprobación: he consultado tu web pública, ejemplos de competidores, documentación técnica y programas comerciales vigentes. No he accedido a tus informes privados de ventas, probado las integraciones con cuentas de afiliado ni ejecutado el código en tu repositorio. Tampoco existen datos públicos suficientes para demostrar cuál de los diseños observados genera más ventas. Las estimaciones económicas y las prioridades de implementación son propuestas que deben contrastarse con tus métricas.

La primera meta comercial no debería ser publicar otros 10.000 libros. Debería ser conseguir que los 17.291 que ya tienes produzcan más ingresos por visita, sin incrementar el trabajo diario.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High