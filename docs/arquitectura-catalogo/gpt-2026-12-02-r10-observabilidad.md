ChatGPT dijo:
Ronda 10 — Observabilidad, diagnóstico y autorrecuperación del catálogo

Auditoría técnica a 2 de diciembre de 2026. Presupuesto: 0 €/mes.

Con un catálogo de 17.300 libros, casi 19.000 páginas HTML, 40 checks de CI y un crecimiento de 900 libros por noche, trataría la web como un sistema de procesamiento de datos en producción, no como una web estática convencional.

El objetivo no debería ser únicamente disponer de mejores logs. Deberías poder conocer el estado del sistema en menos de 30 segundos y conseguir que los fallos recuperables no requieran ninguna intervención.

Mi propuesta es una arquitectura de observabilidad sin servidores propios permanentes, con métricas históricas, alertas externas y recuperación selectiva.

1. Stack recomendado de partida
Coste mensual objetivo
0 €
Servicios propios permanentes
0
Informes ordinarios
1 al día
Consulta del estado
Menos de 30 s

GitHub Actions Job Summaries

Resumen de cada ejecución

OpenTelemetry + Grafana Cloud

Tiempos, trazas y cuellos de botella

Healthchecks.io

Detección de cargas ausentes o incompletas

ntfy

Informe matinal y alertas al móvil

Tenacity

Reintentos selectivos

Pydantic / contratos actuales

Cuarentena de registros defectuosos

Sentry

Agrupación de errores de código

Upptime

Vigilancia de producción

Search Console API

Clics, impresiones y deterioro SEO

JSON + Chart.js

Histórico independiente de proveedores

No instalaría todo simultáneamente. El primer paso sería crear un formato común de métricas y errores que puedan consumir todas estas herramientas. Así, sustituir Grafana, Sentry o cualquier otro servicio no obligaría a modificar el ETL.

Healthchecks.io supervisaría externamente la llegada de las ejecuciones, incluso cuando GitHub Actions no consiga arrancar.

Las siguientes alternativas están agrupadas por necesidad: exactamente tres por problema. Las horas son estimaciones de adaptación a tu arquitectura, no tiempos medidos en el repositorio.

2. P0 — No saber cuánto tarda cada fase ni dónde se atasca la carga
Solución A. GitHub Actions Job Summaries + JSON estructurado

Instrumentar los scripts Python actuales con time.perf_counter() y generar un informe Markdown al finalizar cada job.

Repositorio: github/docs.

Documentación: GitHub Workflow Commands.

Plan gratuito: integrado en Actions; sin suscripción adicional.

Adaptación: 2–4 horas.

Riesgo: bajo. No proporciona un histórico agregado por sí solo.

GitHub admite resúmenes Markdown directamente mediante GITHUB_STEP_SUMMARY. Documentación consultada el 02/12/2026. 
GitHub Docs
+1

Solución B. OpenTelemetry para GitHub Actions + Grafana Cloud

Instrumentar workflows, jobs y pasos mediante una acción existente. Añadir trazas específicas para las fases internas de Python.

Acción: plengauer/opentelemetry-github.

Documentación: OpenTelemetry para workflows, jobs y steps.

Alojamiento: Grafana Cloud Free.

Adaptación: 4–8 horas.

Riesgo: bajo-medio. Configuración de exportadores y exceso de cardinalidad si se instrumenta cada ISBN.

Grafana ofrece actualmente 10.000 series de métricas, 50 GB mensuales de logs, 50 GB de trazas y 14 días de retención en su plan gratuito, según la documentación consultada. 
GitHub
+3

Solución C. Exportación de trazas al terminar el workflow

En lugar de instrumentar todos los pasos en tiempo real, utilizar un exportador que reconstruya los tiempos a partir de las ejecuciones de GitHub.

Acción: OTLP GitHubAction Exporter.

Implementación alternativa de referencia: TaylorMutch/github-actions-otel-exporter.

Backend gratuito: Grafana Cloud, con las cuotas anteriores.

Adaptación: 3–5 horas.

Riesgo: medio. Menor visibilidad dentro de un script Python largo y dependencia de que se ejecute el exportador.

Ambos proyectos convierten la información de ejecución de Actions en trazas OpenTelemetry. Consultados el 02/12/2026. 
GitHub
+1

Elección: A inmediatamente; B cuando estén normalizadas las métricas.

Instrumentaría, como mínimo, estas fases:

Fase

	

Métricas




Cola de Actions

	

Espera antes de iniciar




Descubrimiento

	

ISBN descubiertos




TodosTusLibros

	

Peticiones, errores, duración




Amazon Creators API

	

Peticiones, errores, 429




Normalización

	

Registros válidos e inválidos




Deduplicación

	

Libros nuevos y repetidos




Generación HTML

	

Páginas y segundos




Pagefind

	

Fragmentos, tamaño y duración




Contratos

	

Aprobados y fallidos




PR automática

	

Espera de CI y fusiones




GitHub Pages

	

Versión y duración




Cloudflare

	

Versión de cada Worker




Producción

	

Comprobación HTTP y funcional

3. P0 — Se repiten fallos permanentes como si fueran transitorios

Este es probablemente el problema con mayor impacto sobre el consumo de runners y la duración de la carga nocturna.

Solución y repositorio

	

Implementación

	

Adaptación

	

Riesgo




A. Tenacity

	

Reintentos por tipo de excepción, espera exponencial y jitter

	

2–4 h

	

Bajo




B. urllib3 Retry

	

Reintentos centralizados en las conexiones HTTP

	

1–3 h

	

Bajo




C. nick-fields/retry

	

Reintentar pasos de Actions según código de salida

	

1–2 h

	

Medio

Las tres son gratuitas, de código abierto y sin cuota propia de ejecuciones.

Fuentes consultadas el 02/12/2026: Tenacity API, urllib3 y Retry Action. 
Tenacity documentation
+2

Política de recuperación que aplicaría

Error

	

Acción automática




HTTP 429

	

Esperar según Retry-After




HTTP 500, 502, 503, 504

	

Reintentar hasta 3 veces




Timeout de conexión

	

Reintentar




API temporalmente caída

	

Pausar proveedor y conservar progreso




HTTP 401 o 403

	

Avisar y detener proveedor




ISBN inexistente

	

Registrar y continuar




JSON incorrecto en un libro

	

Cuarentena




Cambio general del esquema de la API

	

Detener proveedor




AssertionError en contrato

	

No reintentar




SyntaxError, ImportError

	

Avisar de error de código




Conflicto Git

	

Reconciliar cambios una vez




Límite de almacenamiento

	

Detener despliegue




Error desconocido

	

Registrar y solicitar revisión

Ejemplo base para Python:

Python
Ejecutar
import requests


from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)


class TransientError(Exception):
    pass


@retry(
    retry=retry_if_exception_type(TransientError),
    stop=stop_after_attempt(4),
    wait=wait_random_exponential(
        multiplier=5,
        max=120,
    ),
    reraise=True,
)
def fetch_json(url):
    try:
        response = requests.get(
            url,
            timeout=(10, 30),
        )
    except (
        requests.Timeout,
        requests.ConnectionError,
    ) as exc:
        raise TransientError(str(exc)) from exc


    if response.status_code in {
        429, 500, 502, 503, 504
    }:

Es un ejemplo de integración inicial. Para producción añadiría una función de espera que interprete Retry-After y un presupuesto máximo de reintentos por proveedor.

Elección: Tenacity para el ETL, complementado con reintentos selectivos de jobs. Nunca reejecutar automáticamente las cuatro decenas de checks por un timeout de una API de libros.

4. P0 — Un libro defectuoso puede paralizar cientos de libros válidos

Solución y repositorio

	

Implementación

	

Adaptación

	

Riesgo




A. Pydantic

	

Validación individual de cada libro y captura de ValidationError

	

3–6 h

	

Bajo




B. Python JSON Schema

	

Validación contra los esquemas JSON existentes

	

2–4 h

	

Bajo




C. Pandera

	

Validaciones masivas, agregación de errores y separación de registros inválidos

	

4–8 h

	

Medio

Coste: 0 € en las tres alternativas, sin servicios externos.

Pydantic publicó la versión 2.14.4 el 19/11/2026. Pandera dispone de validación diferida para acumular los errores de un conjunto de datos. 
GitHub
+2

Documentación: Pydantic, JSON Schema y Pandera Error Reports.

Sistema de cuarentena

Cada registro rechazado debería generar una entrada como esta:

JSON
{
  "isbn": "9780000000000",
  "source": "amazon",
  "category": "data_validation",
  "reason": "INVALID_PAGE_COUNT",
  "field": "pages",
  "attempts": 1,
  "retryable": false,
  "first_seen": "2026-12-02",
  "status": "quarantined"
}

Separaría las incidencias del catálogo en cuatro estados:

pending: pendiente de recuperar.

quarantined: datos incorrectos.

resolved: recuperado en una carga posterior.

discarded: registro descartado definitivamente.

Simulador de cuarentena nocturna
Ejemplo sobre un lote de 900 libros.
Registros inválidos

23

Umbral máximo de errores

5%

Registros válidos
877
En cuarentena
23

Continuar procesamiento

2.56% de registros inválidos.

El umbral del 5 % es una propuesta inicial configurable, no una cifra deducida de tus datos. Los fallos estructurales y las inconsistencias globales seguirían bloqueando la publicación, independientemente del porcentaje.

Elección: aprovechar primero tus contratos existentes mediante la solución B. No reconstruir un sistema de validación que ya tienes.

5. P0 — No distinguir errores de código, infraestructura y pruebas inestables

Solución y repositorio

	

Implementación

	

Adaptación

	

Riesgo




A. Sentry Python

	

Agrupar excepciones, identificar regresiones y asociarlas a commits

	

2–4 h

	

Bajo




B. GitHub Actions REST API

	

Clasificador propio basado en jobs, excepciones y códigos de salida

	

4–8 h

	

Medio




C. Publish Unit Test Result Action + pytest-rerunfailures

	

Diagnosticar pruebas fallidas e identificar pruebas intermitentes

	

3–5 h

	

Medio

Límites gratuitos de Sentry comprobados

La página oficial de precios consultada el 02/12/2026 muestra:

Recurso

	

Developer Free




Usuarios

	

1




Proyectos

	

Ilimitados




Errores mensuales

	

5.000




Logs

	

5 GB




Métricas

	

5 GB




Spans

	

5 millones




Dashboards personalizados

	

10




Retención

	

30 días




Monitorización cron

	

1




Monitorización uptime

	

1




Alertas por correo

	

Sí




API del servicio

	

No

Fuente: Sentry Pricing. El SDK de Python seguía mostrando actividad el 30/11/2026. 
sentry.io
+1

Sentry encaja bien para errores inesperados de código, pero no enviaría allí los miles de rechazos ordinarios del catálogo.

La solución B y las bibliotecas de la C no tienen suscripciones propias. pytest-rerunfailures publicó la versión 16.5 el 13/08/2026. 
GitHub
+1

Clasificador propuesto

Código

	

Categoría

	

Recuperación




0

	

SUCCESS

	

Finalizar




10

	

TRANSIENT_NETWORK

	

Reintentar




11

	

RATE_LIMIT

	

Aplazar




20

	

INVALID_DATA

	

Cuarentena




21

	

SOURCE_SCHEMA_CHANGED

	

Detener proveedor




30

	

CODE_ERROR

	

Avisar




31

	

CONTRACT_FAILED

	

Bloquear publicación




40

	

GIT_CONFLICT

	

Reconciliar




50

	

DEPLOY_FAILED

	

Reintentar despliegue si procede




60

	

RESOURCE_LIMIT

	

Avisar




99

	

UNKNOWN

	

Investigar

Estos códigos son una propuesta de contrato interno.

Configuraría una huella por incidencia a partir de:

Texto sin formato
workflow + job + phase
+ exception_type
+ error_code
+ normalized_error

Así, si una modificación provoca 73 errores idénticos, recibirías una incidencia agrupada, no 73 notificaciones.

Elección: B como cerebro de las decisiones automáticas, A como herramienta de diagnóstico y C para mejorar los informes de pruebas.

6. P0 — Detectar que la carga nocturna nunca arrancó o quedó abandonada

Un monitor dentro del propio workflow no puede avisarte si GitHub nunca llega a ejecutarlo.

GitHub reconoce que los workflows programados pueden sufrir retrasos y que algunas ejecuciones pueden perderse durante periodos de elevada carga. 
GitHub Docs
+1

Solución y repositorio

	

Plan gratuito

	

Adaptación

	

Riesgo




A. Healthchecks.io

	

20 monitores, 100 registros por monitor

	

30–60 min

	

Bajo




B. Uptime Kuma

	

Software gratuito, requiere equipo permanente

	

2–4 h

	

Medio-alto




C. Uptime Guards

	

Cloudflare Workers Free, monitorización serverless

	

3–6 h

	

Medio

Healthchecks publicó la versión 5.0.3 el 27/10/2026; Uptime Kuma publicó actualizaciones en noviembre de 2026. 
GitHub
+2

Fuentes oficiales: Healthchecks Pricing, Cloudflare Workers Limits. El plan Workers Free admite 100.000 peticiones diarias y tiene un presupuesto de CPU reducido por ejecución programada. 
Healthchecks.io
+1

Monitores que configuraría

Monitor

	

Hora límite orientativa




ETL iniciado

	

02:00




ETL completado

	

07:00




Catálogo validado

	

07:30




PR fusionada

	

09:00




GitHub Pages actualizado

	

09:15




Workers actualizados

	

09:30




Pagefind funcional

	

09:30




Métricas SEO recogidas

	

08:00




Informe matinal enviado

	

08:30

Utilizarías nueve de los veinte monitores disponibles.

Las horas son orientativas y deberán ajustarse a la duración real de tu pipeline.

Integración mínima en Actions
YAML
- name: Healthchecks start
  env:
    HC_URL: ${{ secrets.HC_ETL_URL }}
  run: |
    curl -fsS -m 10 "$HC_URL/start" \
      || true

# Pasos actuales del ETL

- name: Healthchecks success
  if: success()
  env:
    HC_URL: ${{ secrets.HC_ETL_URL }}
  run: |
    curl -fsS -m 10 "$HC_URL" \
      || true

- name: Healthchecks failure
  if: failure()
  env:
    HC_URL: ${{ secrets.HC_ETL_URL }}
  run: |
    curl -fsS -m 10 "$HC_URL/fail" \
      || true

La API permite notificar explícitamente inicio, éxito y fallo. Documentación de Healthchecks, consultada el 02/12/2026. 
Healthchecks.io

Elección: Healthchecks.io. Es posiblemente la mejora con mejor relación entre esfuerzo e impacto de toda la auditoría.

7. P0 — Comprobar que el despliegue llegó realmente a producción

Una CI verde y un despliegue declarado exitoso no garantizan que las páginas nuevas sean accesibles ni que Pagefind esté sirviendo los fragmentos correctos.

Solución y repositorio

	

Implementación

	

Adaptación

	

Riesgo




A. GitHub Pages API + Wrangler

	

Verificar identificadores de despliegue y manifiesto HTTP

	

3–5 h

	

Bajo




B. Upptime

	

Monitorización HTTP, tiempos de respuesta e histórico público

	

1–3 h

	

Bajo-medio




C. UptimeFlare

	

Monitorización desde Cloudflare, independiente de Actions

	

2–4 h

	

Medio

A y B funcionan con los servicios gratuitos existentes. C consume las cuotas gratuitas de Cloudflare.

Upptime es un ejemplo especialmente relevante: genera una web estática de estado utilizando Actions, Issues y Pages, sin servidor permanente. 
GitHub
+2

Documentación: Cloudflare Versions and Deployments y GitHub Pages REST API, consultadas el 02/12/2026. 
GitHub Docs
+1

Publicar un manifiesto de versión

Generaría /build-info.json en ambos alojamientos y un manifiesto equivalente en cada Worker de fragmentos.

JSON
{
  "schema_version": 1,
  "catalogue_version": "2026-12-02.1",
  "commit": "COMMIT_SHA",
  "books": 17300,
  "html_pages": 18702,
  "pagefind_fragments": 18834,
  "pagefind_generation": "GENERATION_HASH",
  "generated_at": "2026-12-02T06:25:00Z"
}

El verificador consultaría, además del manifiesto:

Portada.

Diez fichas nuevas.

Diez fichas antiguas.

Sitemap.

Robots.txt.

Índice principal de Pagefind.

Fragmentos de cada Worker.

Tres búsquedas reales mediante Playwright.

Especialmente importante: comprobar que el núcleo y todos los Workers de Pagefind pertenecen a la misma generación.

Ejemplo de comprobación:

Bash
curl -fsS \
  "$PRODUCTION_URL/build-info.json" |
  jq -e --arg version "$EXPECTED_VERSION" \
    '.catalogue_version == $version'

Consultar despliegues de Cloudflare:

Bash
npx wrangler deployments list

Elección: A para verificar que cada publicación es correcta y C para monitorización externa. Upptime es una buena alternativa, aunque añadiría más ejecuciones al ecosistema de GitHub Actions que ya tienes congestionado.

8. P1 — Recibir cada mañana un informe sin abrir GitHub

Solución y repositorio

	

Gratuito

	

Adaptación

	

Riesgo




A. ntfy

	

250 mensajes diarios en ntfy.sh

	

30–60 min

	

Bajo




B. Telegram Bot API / go-telegram/bot

	

Mensajería ordinaria gratuita; hasta 30 mensajes/s en difusión gratuita

	

1–2 h

	

Bajo




C. action-send-mail

	

Acción gratuita; depende de las cuotas de tu correo SMTP

	

1–2 h

	

Bajo-medio

Fuentes: ntfy Publishing, Telegram Bots FAQ y Send Mail Action Releases, consultadas el 02/12/2026. 
ntfy
+2

Así debería ser el informe matinal

Catálogo · Informe diario

Ejemplo simulado · 2 de diciembre · 08:00
Parcial
Libros incorporados
+874
En cuarentena
23
Duración total
1 h 42 min
Fallos recuperados
17 de 17

Tiempos de procesamiento

Espera del runner

8 min

Extracción de APIs

22 min

Normalización

4 min

HTML y Pagefind

19 min

CI y fusión

40 min

Despliegue

9 min

Producción

GitHub Pages actualizado

Workers sincronizados

Pagefind operativo

SEO · Último periodo consolidado

Impresiones
12.480

+8,4% semanal

Clics
486

−3,2% semanal

Incidencia pendiente de revisión

23 libros rechazados por campos incorrectos. No impiden el despliegue.

Datos ilustrativos, no mediciones reales de tu web.

Enviar el informe mediante ntfy requiere una petición HTTP:

Bash
curl -fsS \
  -H "Title: Informe nocturno del catalogo" \
  -H "Priority: default" \
  --data-binary @morning-report.txt \
  "$NTFY_URL"

Usaría dos niveles de comunicación: informe diario ordinario y alerta inmediata cuando exista una incidencia que no pueda resolverse automáticamente.

Elección: ntfy por simplicidad. Telegram si prefieres tener un histórico de mensajes más accesible.

9. P1 — Saber si caen las impresiones y los clics de Google

Solución y repositorio

	

Gratuito

	

Adaptación

	

Riesgo




A. Google API Python Client

	

Search Console API gratuita

	

3–5 h

	

Bajo




B. Google Sheets SEO Console Script

	

Apps Script: 90 minutos diarios de triggers en cuentas personales

	

2–4 h

	

Bajo-medio




C. Looker Studio / Data Studio

	

Conector de Search Console disponible gratuitamente

	

1–2 h

	

Bajo

La solución C es un servicio gestionado, no un proyecto de código abierto.

Google proporciona una implementación Python real en su repositorio oficial. También ha publicado en 2026 documentación sobre la monitorización combinada mediante Search Console, Google Analytics y Looker Studio. 
GitHub
+3

Qué recogería automáticamente

Métrica

	

Periodicidad




Impresiones totales

	

Diaria




Clics totales

	

Diaria




CTR

	

Diaria




Posición media

	

Diaria




Fichas de recomendaciones con impresiones

	

Semanal




Rendimiento por género

	

Semanal




Rendimiento por dispositivo

	

Semanal




Páginas nuevas con primeras impresiones

	

Semanal




Rendimiento de libros antiguos

	

Semanal




Páginas que pierden tráfico

	

Semanal

Google Search Console permite consultar métricas agregadas y segmentadas mediante la API. Para consultas detalladas existe un máximo de 50.000 filas diarias por tipo de búsqueda expuesto por el método Search Analytics. 
Google for Developers
+1

Ejemplo Python
Python
Ejecutar
import os
import json


from datetime import date, timedelta
from google.oauth2 import service_account
from googleapiclient.discovery import build


credentials = (
    service_account.Credentials
    .from_service_account_info(
        json.loads(os.environ["GSC_CREDENTIALS"]),
        scopes=[
            "https://www.googleapis.com/auth/"
            "webmasters.readonly"
        ],
    )
)


service = build(
    "searchconsole",
    "v1",
    credentials=credentials,
)


end = date.today() - timedelta(days=3)
start = end - timedelta(days=27)


result = service.searchanalytics().query(
    siteUrl=os.environ["GSC_PROPERTY"],
    body={
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "dimensions": ["date"],
        "type": "web",
        "dataState": "final",
        "rowLimit": 1000,

El margen de tres días es orientativo: el informe deberá utilizar la fecha más reciente efectivamente disponible y no interpretar la ausencia de datos como cero clics.

Documentación: Search Analytics Query, cuotas de la API.

Detección de deterioro SEO
Simulador de alerta SEO semanal
Comparación de dos periodos completos de siete días.
Impresiones anteriores
Impresiones actuales
-22.9 %

Anterior

14.000

Actual

10.800

Alerta: investigar deterioro

Umbrales iniciales propuestos: −10% seguimiento, −20% investigación. Deben ajustarse al volumen y la variabilidad real del tráfico.

En tu caso, además del tráfico total, es fundamental medir el tráfico por cada 1.000 fichas publicadas. Una subida de impresiones del 10 % mientras el catálogo crece un 40 % puede ocultar un deterioro del rendimiento por página.

Elección: A. Te permite integrar las cifras directamente en el mismo informe nocturno sin depender de un segundo dashboard.

10. P1 — Conservar un histórico de meses o años sin pagar almacenamiento

Hay una novedad importante para tu arquitectura.

El 27 de agosto de 2026, GitHub anunció la ampliación de las políticas de retención a los checks, estados y ejecuciones de workflows, con un máximo de 90 días en repositorios públicos. No confiaría exclusivamente en Actions para conservar el histórico del catálogo. 
GitHub Changelog

Solución y repositorio

	

Implementación

	

Adaptación

	

Riesgo




A. Org Metrics Dashboard + Chart.js

	

JSON histórico y dashboard estático en un repositorio separado

	

4–7 h

	

Bajo




B. Grafana Cloud

	

Dashboards avanzados, alertas y consultas

	

3–5 h

	

Bajo




C. GitHub Actions Metrics

	

Usar las métricas nativas de rendimiento y exportar datos adicionales

	

30–60 min

	

Bajo

GitHub lanzó la disponibilidad general de Actions Performance Metrics el 14/03/2025. El dashboard nativo permite analizar tiempos, colas y fallos. 
GitHub Changelog
+1

El proyecto Org Metrics Dashboard recoge datos con Actions y los presenta en una web de GitHub Pages. Es una implementación real del patrón que utilizaría para tu catálogo. 
GitHub

Repositorio independiente de observabilidad

Propuesta de nombre y estructura:

Texto sin formato
catalogue-observability/
├── data/
│   ├── daily/
│   │   ├── 2026-12.json
│   │   └── 2027-01.json
│   ├── incidents.json
│   ├── latest.json
│   └── seo.json
├── dashboard/
│   ├── index.html
│   ├── charts.js
│   └── style.css
├── scripts/
│   ├── collect_metrics.py
│   ├── classify_failures.py
│   └── generate_report.py
└── .github/workflows/
    └── morning-report.yml

Mantendría los datos operativos fuera del repositorio principal para que escribir métricas no provoque una nueva CI, otra PR ni otro despliegue de las 18.702 páginas.

Los datos internos y las métricas SEO que no quieras hacer públicas pueden quedarse en servicios privados o enviarse directamente en el informe. Un repositorio público de estado solo necesita los agregados que decidas publicar.

Estimación de almacenamiento
Tamaño del informe diario agregado
20 KB/día
1 mes
0.60 MB
1 año
7.30 MB
5 años
36.50 MB
Estimación del contenido JSON sin incluir historial Git ni otros ficheros.

Elección: A para históricos permanentes, B para investigación técnica de incidentes recientes y C para obtener información inmediata sin implementar nada.

11. P0 — Recuperación automática sin repetir horas de trabajo

Además de reintentar correctamente, necesitas continuar desde el último punto válido.

Solución y repositorio

	

Implementación

	

Adaptación

	

Riesgo




A. actions/upload-artifact

	

Checkpoints entre fases del pipeline

	

4–8 h

	

Bajo




B. GitHub Workflow Runs API

	

Reejecutar únicamente jobs fallidos y sus dependencias

	

2–4 h

	

Medio




C. Cloudflare Cron Triggers

	

Watchdog externo que detecta ejecuciones ausentes y solicita recuperación

	

4–8 h

	

Medio

Los artefactos pueden conservarse hasta 90 días en repositorios públicos. GitHub permite reejecutar jobs individuales o fallidos mediante su API y CLI. 
actions/upload-artifact · GitHub
+2

Para un repositorio público, los runners estándar alojados por GitHub no generan minutos facturables. Eso no elimina los límites de concurrencia ni los tiempos de espera. 
GitHub Docs

Cómo dividiría las fases

01

Descubrimiento

checkpoint-isbn.json

02

Extracción API

checkpoint-raw-data.json

03

Normalización

checkpoint-valid-books.json

04

Generación HTML

checkpoint-html

05

Generación Pagefind

checkpoint-search-index

06

Validación

checkpoint-contracts.json

07

Publicación

deployment-manifest.json

Si Pagefind falla, no deberías volver a consultar las APIs. Si falla el despliegue, no deberías volver a generar los miles de documentos HTML.

Cada checkpoint debe identificar el lote, el commit de código, las entradas procesadas y los hashes necesarios para determinar si sigue siendo reutilizable.

El comando nativo de recuperación es:

Bash
gh run rerun "$RUN_ID" \
  --failed \
  --repo "$REPOSITORY"

Importante: GitHub reejecuta también los jobs dependientes. El ahorro real depende de cómo dividas el workflow.

Elección: A y B. El watchdog externo lo incorporaría después, con un máximo de una recuperación automática por ejecución y únicamente ante fallos clasificados como recuperables.

12. Proyectos públicos que tomaría como referencia

No he encontrado un proyecto que replique exactamente tu combinación de catálogo editorial, Amazon Creators API, Pagefind fragmentado y doble alojamiento. Sí existen implementaciones públicas de cada patrón necesario.

grafana/grafana-ci-otel-collector

Referencia profesional para convertir ejecuciones de CI en trazas y detectar cuellos de botella.

Aplicación: rendimiento de tus 40 checks.

grafana/trace-github-actions-demo

Demostración práctica de exportación de trazas de Actions a Grafana Cloud.

Aplicación: primer prototipo OpenTelemetry.

upptime/upptime

Sistema de monitorización completo construido sobre GitHub Actions y Pages.

Aplicación: página de estado y seguimiento histórico.

lyc8503/UptimeFlare

Monitorización serverless sobre Cloudflare.

Aplicación: comprobar producción sin consumir otro runner.

github-community-projects/org-metrics-dashboard

Recolección de datos de GitHub y publicación de un dashboard estático.

Aplicación: panel histórico independiente del catálogo.

healthchecks/healthchecks

Monitorización de tareas periódicas mediante señales de vida.

Aplicación: detectar ETL ausentes y ejecuciones abandonadas.

Repositorios consultados el 02/12/2026. 
GitHub
+5

13. Presupuesto mensual y capacidad del stack

Herramienta

	

Coste

	

Capacidad gratuita relevante




GitHub Actions

	

0 €

	

Runners estándar para repo público




Job Summaries

	

0 €

	

Integrados en Actions




Grafana Cloud

	

0 €

	

10.000 series, 50 GB de logs, 50 GB de trazas




Sentry

	

0 €

	

5.000 errores/mes




Healthchecks.io

	

0 €

	

20 monitores




ntfy

	

0 €

	

250 mensajes/día




Tenacity

	

0 €

	

Local, sin cuotas




JSON Schema

	

0 €

	

Local, sin cuotas




Search Console API

	

0 €

	

Cuotas de API suficientes para agregados diarios




Chart.js

	

0 €

	

Local, sin cuotas




UptimeFlare

	

0 €

	

Dentro de Workers Free




Total objetivo

	

0 €

	

Para tu volumen actual, no veo ninguna necesidad de contratar una plataforma comercial de observabilidad.

Evitaría generar una traza completa por cada campo de cada libro. Instrumentaría lotes y fases, y conservaría únicamente los detalles de los errores. Esto mantiene pequeñas las métricas incluso cuando el catálogo llegue a 100.000 libros.

14. Orden de implantación por impacto/esfuerzo

Las puntuaciones son una valoración técnica propia, no mediciones obtenidas del repositorio.

1.

Healthchecks.io

P0 · 1 h

10/10

2.

Informe JSON + ntfy

P0 · 3 h

10/10

3.

Tenacity selectivo

P0 · 3 h

9/10

4.

Clasificador de errores

P0 · 5 h

9/10

5.

Cuarentena de registros

P0 · 3 h

9/10

6.

Verificación de producción

P0 · 4 h

8/10

7.

Checkpoints reutilizables

P0 · 6 h

8/10

8.

Search Console API

P1 · 4 h

8/10

9.

Dashboard JSON histórico

P1 · 5 h

7/10

10.

OpenTelemetry + Grafana

P1 · 6 h

7/10

11.

Sentry

P1 · 2 h

6/10

12.

UptimeFlare

P2 · 3 h

6/10

13.

Watchdog autorrecuperable

P2 · 6 h

5/10

Fase

	

Esfuerzo estimado




P0 — Diagnóstico y recuperación básica

	

25 horas




P1 — SEO, histórico y observabilidad avanzada

	

17 horas




P2 — Vigilancia y recuperación externa

	

9 horas




Implantación completa

	

51 horas

15. Pruebas de aceptación

Antes de considerar terminada la implantación, exigiría estas pruebas reproducibles:

Fallo simulado

	

Resultado esperado




API devuelve 503

	

Recuperación automática




API devuelve 429

	

Espera controlada




API devuelve 401

	

Detención sin reintentos repetidos




Libro con ISBN incorrecto

	

Cuarentena individual




Cambio masivo de esquema

	

Bloqueo del proveedor




Error de código Python

	

Una incidencia agrupada




Workflow nocturno ausente

	

Aviso externo




Pagefind falla después del ETL

	

Recuperación desde checkpoint




Worker con versión antigua

	

Despliegue marcado como incompleto




HTML nuevo devuelve 404

	

Alerta de producción




Search Console sin datos recientes

	

Informe marcado como pendiente




Caída SEO semanal del 25 %

	

Alerta de deterioro




Fallo del propio sistema de informes

	

Aviso mediante Healthchecks

Conclusión

No empezaría por OpenTelemetry ni por un dashboard sofisticado. Primero construiría la capacidad de decidir automáticamente qué hacer ante cada fallo.

La combinación mínima que implantaría es Healthchecks + Tenacity + contratos existentes + informes JSON + ntfy + comprobación real del despliegue.

Después añadiría Search Console, el histórico permanente y Grafana.

El objetivo final sería que el catálogo funcione como un sistema autónomo que distinga cuatro situaciones: ejecución correcta, ejecución parcial aceptable, fallo recuperado y fallo que requiere intervención humana.

Verificación y alcance: he contrastado los proyectos, las funcionalidades documentadas y las cuotas indicadas mediante fuentes públicas actuales. No he ejecutado los ejemplos contra tu repositorio, tus credenciales ni tus despliegues. Las estimaciones de horas, los umbrales de alerta, los horarios y los ejemplos de integración son propuestas pendientes de validar mediante las pruebas de aceptación anteriores. No he modificado ni publicado nada en ningún servicio externo.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High