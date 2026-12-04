ChatGPT dijo:
Plan de fiabilidad: 30 noches de cargas autónomas

El objetivo no debería ser conseguir que GitHub Actions falle menos, sino conseguir que sus fallos no requieran tu intervención. Son dos problemas distintos.

Con 17.291 fichas de libros, 808 páginas de autor, 34 workflows de CI y una dependencia de un navegador doméstico, tienes un sistema de producción que necesita mecanismos de recuperación propios, no simplemente más comprobaciones.

GitHub reconoce en su documentación que las ejecuciones programadas pueden retrasarse, que pueden perderse eventos en momentos de saturación y que una ejecución atascada puede bloquear su grupo de concurrencia. Por tanto, añadir más cron dentro de GitHub no resuelve completamente el problema. 
GitHub Docs
+1

Resumen ejecutivo: prioridades de implantación

Prioridad

	

Actuación

	

Impacto

	

Coste adicional estimado




P0

	

Desacoplar ChatGPT y el PC de la publicación

	

Muy alto

	

0 €




P0

	

Reducir los workflows ejecutados por PR de datos

	

Muy alto

	

0 €




P0

	

Verificar diariamente la publicación real en producción

	

Muy alto

	

0 €




P0

	

Vigilante externo con recuperación automática

	

Muy alto

	

0 €




P0

	

Checkpoints persistentes e idempotencia

	

Muy alto

	

0 €




P1

	

Inyección automatizada de fallos

	

Alto

	

0 €




P1

	

Gestión automática de conflictos de Git

	

Alto

	

0 €




P1

	

API de IA alternativa con cuota gratuita

	

Alto

	

0 €




P2

	

Cuadro de mando de fiabilidad

	

Medio

	

0 €

Los costes se refieren a servicios dentro de sus cuotas gratuitas. Las soluciones pueden coexistir con tu infraestructura actual sin contratar un servidor.

Arquitectura objetivo
Dos circuitos independientes: publicación de datos y enriquecimiento editorial. El segundo nunca bloquea al primero.

La modificación fundamental es que los textos generados mediante IA pasen de ser una dependencia crítica a ser un proceso de enriquecimiento recuperable.

1. Definir y medir qué significa «estable»

No mediría el porcentaje de workflows verdes. Un workflow puede terminar correctamente sin haber publicado ningún libro o sin haber desplegado la versión nueva.

Google SRE propone medir los pipelines de datos por frescura, cobertura y corrección de los datos. Es el enfoque que aplicaría aquí. 
Improve and Optimize Data Processing Pipelines
+2

Contrato de funcionamiento nocturno (SLO)

Propongo estos valores iniciales, ajustables después de medir una semana:

Indicador

	

Objetivo




Inicio de carga

	

01:17, hora española




Primer control de progreso

	

03:30




Control de recuperación

	

05:00




Publicación en producción

	

Antes de las 07:00




Libros válidos procesados

	

≥99 %




Registros recibidos y contabilizados

	

100 %




Duplicados nuevos

	

0




Pérdidas de registros existentes

	

0




PR nocturnas pendientes fuera de plazo

	

0




Relanzamientos externos

	

Máximo 1 por noche




Intervenciones humanas

	

0 en 30 días




Noches exitosas consecutivas

	

30 de 30

Una noche sin novedades puede ser correcta si la API respondió, se completó el procesamiento y se confirmó que no había registros nuevos. Una API inaccesible no equivale a una noche sin novedades.

Los libros en cuarentena deben contabilizarse aparte: no pueden desaparecer silenciosamente del cálculo.

Simulador del objetivo mensual
Noches sin incidencias
25
Noches autorrecuperadas
5
Cumplimiento del SLO
100.0 %
Noches fuera del SLO
0
Verde: correcta. Ámbar: recuperada dentro del plazo. Rojo: fuera del objetivo.
Noches correctas al primer intento
Noches recuperadas automáticamente

Objetivo cumplido, siempre que no haya intervención humana.

Datos ilustrativos, no mediciones reales de tu repositorio.
Tres soluciones reales para el histórico

Solución

	

Coste

	

Riesgo

	

Prueba en un día




A. Cloudflare D1

	

0 €

	

Bajo

	

Registrar tres cargas simuladas y consultar resultados




B. Histórico JSONL en Git separado

	

0 €

	

Medio

	

Crear 30 registros y generar un informe HTML




C. Healthchecks.io

	

0 €

	

Bajo

	

Configurar un latido correcto y otro ausente

A. Cloudflare D1

Mi elección como registro principal. Permite consultar resultados por fecha, calcular percentiles y guardar incidencias sin generar commits ni workflows adicionales.

Documentación actualizada: 30/10/2026. Cuota gratuita: 5 millones de filas leídas y 100.000 escritas al día. 
Cloudflare D1 docs
+1

B. Git History + SQLite Utils

Guardar un JSON por noche en una rama o repositorio de observabilidad. El patrón de almacenamiento histórico mediante Git también se utiliza en Upptime.

Referencias: Upptime v1.44.0, 07/09/2026; SQLite Utils 4.2.2, 29/11/2026. 
GitHub
+2

C. Healthchecks.io

Monitor externo de tareas programadas. Útil para confirmar el cumplimiento diario, aunque menos flexible para analizar cantidades de libros o tiempos por fase.

20 comprobaciones gratuitas. Repositorio activo: versión 5.0.3 del 27/10/2026. 
healthchecks.io
+1
Implementación propuesta

Crear una base D1:

Bash
npx wrangler d1 create catalogue-ops

Tabla mínima para el seguimiento:

SQL
CREATE TABLE IF NOT EXISTS nightly_runs (
    batch_id TEXT PRIMARY KEY,
    started_at TEXT,
    deadline_at TEXT NOT NULL,
    production_at TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    discovered INTEGER DEFAULT 0,
    valid_books INTEGER DEFAULT 0,
    published INTEGER DEFAULT 0,
    quarantined INTEGER DEFAULT 0,
    duplicates INTEGER DEFAULT 0,
    retries INTEGER DEFAULT 0,
    manual_actions INTEGER DEFAULT 0,
    recovery_attempts INTEGER DEFAULT 0,
    open_prs INTEGER DEFAULT 0,
    commit_sha TEXT,
    error_code TEXT,
    slo_met INTEGER DEFAULT 0
);

Cada noche tiene un identificador estable, por ejemplo 2026-12-03, calculado en Europe/Madrid, no a partir del identificador de ejecución de Actions.

El Worker externo debe crear la fila esperada incluso cuando GitHub no arranque. De lo contrario, una noche completamente perdida no aparecería en el histórico.

Consulta mensual:

SQL
SELECT
    COUNT(*) AS nights,
    SUM(slo_met) AS successful,
    SUM(manual_actions) AS interventions,
    SUM(recovery_attempts) AS recoveries,
    SUM(published) AS books_published,
    ROUND(100.0 * AVG(slo_met), 2) AS reliability
FROM nightly_runs
WHERE batch_id >= '2026-12-03'
  AND batch_id <= '2027-01-01';

La demostración del objetivo exigiría exactamente 30 registros, 30 éxitos y cero intervenciones.

Verificar Cloudflare, no solamente GitHub

El generador debería publicar un manifiesto, por ejemplo:

https://davidportodiaz.com/ops/catalogue-status.json

JSON
{
  "batch_id": "2026-12-03",
  "commit_sha": "SHA_DEL_COMMIT",
  "books_total": 17491,
  "new_books": 200,
  "authors_total": 808,
  "generated_at": "2026-12-03T03:24:00+01:00",
  "manifest_hash": "SHA256_DEL_MANIFIESTO"
}

El vigilante externo consultará ese fichero y comprobará varias URL nuevas del manifiesto antes de declarar el éxito.

Los valores anteriores son ejemplos. El endpoint todavía no está verificado ni implementado.

2. Testeo de caos: provocar los fallos antes de que ocurran

No instalaría Kubernetes, Chaos Mesh ni una plataforma de observabilidad compleja. Tu pipeline es Python, Git, HTTP y archivos. Los fallos se pueden reproducir directamente.

Tres soluciones

Herramienta

	

Coste

	

Riesgo

	

Prueba en un día




A. pytest + RESPX

	

0 €

	

Bajo

	

Simular 429, 503, JSON incorrecto y disco lleno




B. Shopify Toxiproxy

	

0 €

	

Bajo

	

Cortar conexiones y añadir latencia




C. Workflow de caos propio

	

0 €

	

Bajo, aislado

	

Matar un proceso a mitad del lote y reanudarlo

Fuentes verificadas:

pytest: versión 9.1.1 del 19/06/2026. Documentación de monkeypatch. 
GitHub
+1

RESPX: publicación del 08/04/2026. Especialmente adecuado si utilizas HTTPX. 
PyPI

Shopify Toxiproxy: más de 12.000 estrellas, versiones publicadas durante 2025 y 2026 y contenedores con uso público verificable. 
GitHub
+2

Matriz de fallos que debe superar tu pipeline

Fallo provocado

	

Comportamiento esperado




HTTP 429

	

Respetar Retry-After y reintentar




HTTP 500/502/503

	

Reintento exponencial limitado




Timeout de API

	

Abandonar la petición, conservar progreso




JSON incorrecto de un libro

	

Cuarentena individual




JSON incorrecto de una página completa de API

	

Reintentar página; no avanzar cursor




Disco lleno

	

Conservar el último checkpoint válido




Conflicto Git

	

Regenerar cambios sobre el último main




Runner cancelado

	

Recuperar desde almacenamiento persistente




PC apagado

	

Publicar datos sin textos adicionales




Cambio del DOM

	

Pausar únicamente el consumidor editorial




Deploy fallido

	

Mantener versión anterior y recuperar




Cron no ejecutado

	

Activar vigilante externo




Mismo lote ejecutado dos veces

	

Cero duplicados




API devuelve cero libros inesperadamente

	

No borrar ni sustituir catálogo

A. pytest: empezaría por aquí
Bash
pip install pytest respx httpx

Ejemplo de fixture para reproducir una API que falla dos veces antes de funcionar:

Python
Ejecutar
import httpx
import pytest
import respx




@pytest.fixture
def unstable_api():
    with respx.mock() as router:
        route = router.get(
            "https://api.example.test/books"
        ).mock(
            side_effect=[
                httpx.Response(
                    429, headers={"Retry-After": "1"}
                ),
                httpx.Response(503),
                httpx.Response(
                    200,
                    json={"books": [{"id": "test-001"}]}
                ),
            ]
        )
        yield route

Tu test debe llamar al cliente HTTP real del generador y comprobar que obtiene los datos después de tres peticiones, sin duplicarlos.

Para simular disco lleno:

Python
Ejecutar
import errno




def disk_full(*args, **kwargs):
    raise OSError(
        errno.ENOSPC,
        "Injected disk full"
    )

Con monkeypatch, sustituir la función de escritura del generador por disk_full. Es más rápido y reproducible que llenar físicamente el runner.

B. Toxiproxy: para los fallos de red difíciles
Bash
docker run -d --name toxiproxy \
  -p 8474:8474 \
  -p 8666:8666 \
  ghcr.io/shopify/toxiproxy:2.13.0

Crear un proxy hacia una API simulada que esté en la misma red Docker:

Bash
curl -X POST http://localhost:8474/proxies \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "books-api",
    "listen": "0.0.0.0:8666",
    "upstream": "mock-api:8080"
  }'

Inyectar cinco segundos de latencia:

Bash
curl -X POST \
  http://localhost:8474/proxies/books-api/toxics \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "slow-api",
    "type": "latency",
    "attributes": {"latency": 5000}
  }'

Toxiproxy reproduce problemas de transporte TCP. Para códigos HTTP concretos, seguiría utilizando RESPX o un servidor HTTP simulado.

C. Workflow de caos aislado

Archivo: .github/workflows/chaos-nightly.yml.

YAML
name: Chaos - Catalogue

on:
  workflow_dispatch:
  schedule:
    - cron: '37 13 * * 0'

permissions:
  contents: read

concurrency:
  group: catalogue-chaos
  cancel-in-progress: true

jobs:
  chaos:
    runs-on: ubuntu-latest
    timeout-minutes: 12

    steps:
      - uses: actions/checkout@v6

      - uses: actions/setup-python@v6
        with:
          python-version: '3.12'

      - run: pip install pytest respx httpx

      - run: python -m pytest tests/chaos -q
        env:
          PIPELINE_MODE: sandbox
          PUBLISH_ENABLED: 'false'

Los tests deben trabajar con fixtures, repositorios Git temporales y una base de datos de pruebas, sin credenciales de producción.

La prueba más importante consiste en procesar 100 registros, matar el proceso después del número 43, arrancarlo de nuevo y verificar que el resultado final contiene exactamente 100 registros únicos.

Recomendación: implantar primero A y C. Toxiproxy solo si los fallos de conexión reales siguen escapándose de las pruebas unitarias.

Los fragmentos anteriores utilizan interfaces documentadas; no están ejecutados contra tu generador concreto.

3. Idempotencia y reanudación después de cualquier corte

Un relanzamiento no debería significar empezar de cero. Debe significar continuar o reconstruir el resultado sin producir efectos duplicados.

Tres soluciones reales

Solución

	

Coste

	

Riesgo

	

Prueba en un día




A. Cloudflare D1 + checkpoints

	

0 €

	

Bajo-medio

	

Matar un proceso tras 50 registros y recuperar




B. Artifacts de GitHub por etapas

	

0 € dentro de cuota

	

Medio

	

Descargar checkpoint desde otra ejecución




C. dlt para carga incremental

	

0 €

	

Medio-alto

	

Importar dos lotes solapados sin duplicados

Referencias:

D1 Database API, consultada el 02/12/2026. Admite grupos de operaciones transaccionales. 
Cloudflare D1 docs

actions/upload-artifact, consultado el 02/12/2026. Los artefactos modernos son inmutables. 
actions/upload-artifact · GitHub
+1

dlt y su histórico de versiones, activos en 2026. Dispone de cursores incrementales y fusión por clave primaria. 
GitHub
+1

Para tu generador Python existente elegiría D1, sin incorporar dlt de momento.

Estados persistentes

Cada libro tendrá su identidad estable: ISBN normalizado o identificador canónico del catálogo para los libros sin ISBN.

SQL
CREATE TABLE IF NOT EXISTS book_jobs (
    book_id TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    state TEXT NOT NULL,
    payload_json TEXT,
    attempts INTEGER DEFAULT 0,
    lease_until TEXT,
    updated_at TEXT NOT NULL,
    last_error TEXT,
    PRIMARY KEY (book_id, content_hash)
);

La combinación de identificador y hash permite distinguir entre un duplicado y una modificación real de la ficha.

Python
Ejecutar
import hashlib
import json




def content_hash(book):
    canonical = json.dumps(
        book,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":")
    )
    return hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()

Excluir del hash campos volátiles como la hora de consulta o el contador de reintentos.

Reglas imprescindibles

Guardar cada página obtenida de la API antes de avanzar su cursor.

Confirmar cada checkpoint después de persistir los datos.

Recuperar registros cuyo procesamiento quedó abandonado.

No marcar un libro como publicado hasta comprobarlo en producción.

Reconstruir PR a partir de datos normalizados, no de HTML antiguo en conflicto.

Si un proceso publica y muere antes de registrar el éxito, reconciliar contra Git y Cloudflare antes de repetir la operación.

Gestión automática de conflictos con main

Usaría una sola rama bot para los datos:

Texto sin formato
bot/catalogue-sync

Y una sola PR activa para esa rama.

peter-evans/create-pull-request permite crear y actualizar una PR existente. La versión principal v8 figura en la documentación consultada en noviembre de 2026. 
GitHub
+1

Si main avanza:

Obtener la última versión de main.

Consultar los registros persistentes del lote.

Aplicar nuevamente las modificaciones canónicas.

Regenerar fichas, índices y sitemap.

Actualizar exclusivamente la rama del bot.

Ejecutar nuevamente las comprobaciones necesarias.

Si no hay conflicto material, GitHub también ofrece un endpoint para actualizar la rama de una PR utilizando expected_head_sha. 
GitHub Docs

Bash
gh api --method PUT \
  repos/OWNER/REPO/pulls/NUMERO/update-branch \
  -f expected_head_sha="$PR_SHA"

No intentaría resolver mediante IA los conflictos sobre sitemaps, catálogos JSON o HTML generado. Esos archivos deben reconstruirse determinísticamente.

4. Vigilancia independiente de GitHub

Este sería el segundo sistema que implantaría, justo después de reducir las dependencias críticas.

Un monitor alojado en GitHub Actions no es un vigilante independiente de GitHub Actions. Por eso no utilizaría Upptime como mecanismo principal de recuperación, aunque sea útil para mostrar estadísticas.

Tres soluciones reales

Solución

	

Coste

	

Riesgo

	

Prueba en un día




A. Cloudflare Worker Cron + D1

	

0 €

	

Bajo-medio

	

Detectar una carga ausente y lanzarla




B. Healthchecks.io + Telegram

	

0 €

	

Bajo

	

Omitir un latido y recibir aviso




C. cron-job.org + endpoint de recuperación

	

0 €

	

Bajo-medio

	

Realizar una petición POST programada

Fuentes:

Cloudflare Cron Triggers, actualizado el 18/11/2026. Repositorio Workers SDK, con actividad en noviembre de 2026. 
Cloudflare Workers docs
+1

Healthchecks.io, versión 5.0.3 del 27/10/2026. Configuración de comprobaciones. 
GitHub
+1

cron-job.org, servicio activo con novedades publicadas el 12/06/2026 y código abierto. Admite peticiones HTTP personalizadas. 
cron-job.org
+1

Mi combinación: A + B. Un Worker comprueba y repara. Healthchecks vigila que el Worker haya cumplido su misión.

Horario del vigilante

01:17

Inicia la carga

Se crea el registro esperado de la noche.

03:30

Comprueba progreso

Detecta cron ausente, bloqueo o falta de avances.

04:00–05:00

Intenta recuperar

Un único intento de recuperación si procede.

07:00

Verifica producción

Comprueba manifiesto, cantidades y PR del lote.

07:05

Avisa si sigue fallando

Notificación móvil y registro de una incidencia.

Son horarios propuestos en hora local de Madrid, no los horarios actuales verificados de tu sistema.

Lógica de recuperación

Estado detectado

	

Acción




El cron nunca arrancó

	

workflow_dispatch




Carga en cola

	

Esperar mientras no supere el presupuesto temporal




Ejecución activa y con avances

	

No intervenir




Ejecución sin progreso y fuera de plazo

	

Cancelar si procede y recuperar desde checkpoint




Workflow fallido

	

Relanzar jobs fallidos o iniciar recuperación




PR desactualizada

	

Actualizar/reconstruir sobre main




PR fusionada, deploy ausente

	

Recuperar exclusivamente el deploy




Producción correcta

	

Registrar éxito y no enviar aviso




Segundo fallo

	

Registrar incidencia y enviar aviso

Relanzar desde fuera de GitHub

La API oficial de GitHub permite lanzar un workflow mediante su nombre de archivo. Documentación consultada el 02/12/2026. 
GitHub Docs

Bash
curl --request POST \
  --url "https://api.github.com/repos/OWNER/REPO/actions/workflows/reading-catalogue-sync.yml/dispatches" \
  --header "Authorization: Bearer $GH_TOKEN" \
  --header "Accept: application/vnd.github+json" \
  --header "X-GitHub-Api-Version: 2026-03-10" \
  --data '{
    "ref": "main",
    "inputs": {
      "batch_id": "2026-12-03",
      "resume": "true"
    }
  }'

El workflow deberá aceptar esos dos parámetros mediante workflow_dispatch.

Para relanzar exclusivamente los jobs fallidos de una ejecución existente:

Bash
gh run rerun "$RUN_ID" --failed

Documentación oficial de relanzamientos. 
GitHub Docs

Evitar que el vigilante entre en un bucle

Antes de realizar cualquier recuperación, reservar atómicamente el único intento disponible:

SQL
UPDATE nightly_runs
SET recovery_attempts = 1
WHERE batch_id = ?
  AND recovery_attempts = 0
  AND slo_met = 0;

En el Worker:

JavaScript
const result = await env.DB.prepare(`
  UPDATE nightly_runs
  SET recovery_attempts = 1
  WHERE batch_id = ?
    AND recovery_attempts = 0
    AND slo_met = 0
`).bind(batchId).run();

if (result.meta.changes !== 1) return;

// Ejecutar recuperación según el estado detectado.

Esto evita que dos comprobaciones simultáneas ordenen dos relanzamientos. Si la petición a GitHub devuelve un resultado ambiguo, se debe consultar primero si apareció una nueva ejecución.

Configurar el Worker para que se ejecute cada 15 minutos:

toml
[triggers]
crons = ["*/15 * * * *"]

El Worker calcula internamente la hora Europe/Madrid, incluidos los cambios de horario.

Una incidencia por fallo, no veinte avisos

Crear una tabla de incidencias con una clave única por lote y componente afectado.

SQL
CREATE TABLE incidents (
    incident_key TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    component TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    occurrences INTEGER DEFAULT 1,
    recovered_at TEXT,
    notified_at TEXT
);

Ejemplo:

Texto sin formato
2026-12-03:catalogue-sync

Si el fallo desaparece, actualizar esa incidencia como recuperada. Si continúa, incrementar el contador. No abrir una nueva por cada consulta.

Aviso móvil sin instalar infraestructura adicional

La opción más sencilla es conectar Telegram a Healthchecks.io. Configurar un check diario con el plazo de publicación, y que únicamente reciba el latido de éxito cuando se haya verificado Cloudflare.

Bash
curl -fsS "$HEALTHCHECKS_PING_URL"

También puedes utilizar ntfy, que tiene versiones publicadas el 27/11/2026. 
GitHub

Bash
curl -d "Carga nocturna no recuperada" \
  "https://ntfy.sh/TU_CANAL"

No enviaría avisos móviles por los 429 que se recuperan, los libros individuales en cuarentena o los relanzamientos exitosos. Todo eso debe aparecer en el informe diario, sin interrumpirte.

5. Eliminar el PC doméstico como punto único de fallo

Actualmente tienes una cadena de dependencias demasiado larga:

Texto sin formato
PC → Windows → Edge → CDP → sesión de ChatGPT
→ DOM → respuesta → validación → publicación

Basta con que falle una pieza para comprometer todo el proceso.

No intentaría hacer indestructible esa cadena. La mantendría como un consumidor opcional y sustituible.

Tres soluciones reales

Solución

	

Coste

	

Riesgo

	

Prueba en un día




A. Publicación desacoplada + cola D1

	

0 €

	

Bajo-medio

	

Apagar el PC durante una carga




B. Cloudflare Workers AI

	

0 € dentro de cuota

	

Medio

	

Generar y validar 50 fichas




C. Gemini API o Groq como respaldo

	

0 € dentro de cuota

	

Medio

	

Generar el mismo lote y comparar calidad

A. Cola editorial persistente

Separar tres operaciones:

Operación

	

¿Puede bloquear la publicación?




Validación de datos bibliográficos

	

Sí




Generación de HTML y comprobaciones estructurales

	

Sí




Redacción adicional mediante ChatGPT

	

No

En una ficha sin enriquecimiento, utilizar solamente los campos bibliográficos disponibles y contenido descriptivo determinista basado en evidencias reales. Si no alcanza el umbral mínimo de contenido útil, mantenerla como borrador o excluirla temporalmente del sitemap hasta que esté completa.

No rellenaría las fichas con párrafos genéricos para aparentar que están terminadas.

Tabla de trabajos editoriales:

SQL
CREATE TABLE IF NOT EXISTS editorial_queue (
    job_id TEXT PRIMARY KEY,
    entity_id TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    status TEXT DEFAULT 'pending',
    provider TEXT,
    attempts INTEGER DEFAULT 0,
    lease_until TEXT,
    next_attempt_at TEXT,
    result_json TEXT,
    created_at TEXT NOT NULL
);

El proceso local de Windows consulta trabajos disponibles, reserva uno temporalmente, genera el texto y devuelve el resultado validado.

Si Edge se cierra, el trabajo vuelve a estar disponible al expirar su reserva.

No dependería de un archivo JSON almacenado exclusivamente en el ordenador doméstico.

Alternativa de infraestructura: Cloudflare Queues

Desde el 04/02/2026, Cloudflare Queues está disponible también en Workers Free, con 10.000 operaciones diarias incluidas. Una novedad especialmente útil para tu arquitectura. 
Changelog
+1

Sin embargo, la retención del plan gratuito es de 24 horas. Por eso conservaría D1 como registro persistente de trabajos pendientes y utilizaría Queues solamente como mecanismo de entrega, si acaba siendo necesario. 
Cloudflare Queues docs

Enlaces:

Cloudflare Queues: precios.

Colas de mensajes fallidos.

Cloudflare Workers SDK.

B y C. APIs de IA alternativas

Cloudflare Workers AI

10.000 neuronas diarias gratuitas. Es mi primera elección para experimentar porque ya utilizas Cloudflare.

Precios por modelo · Documentación

Documentación actualizada en noviembre de 2026. 
Edge AI Inference Platform
+1

Gemini Developer API

Dispone de modelos con generación gratuita dentro de sus cuotas. Adecuado para resúmenes y extracción estructurada.

Precios oficiales · Cuotas · Google AI Studio

Tarifas publicadas en noviembre de 2026. La capacidad efectiva depende del modelo y de la cuenta. 
Google AI

GroqCloud

API rápida con plan gratuito, límites publicados por modelo y generación de salidas estructuradas.

Límites · Structured Outputs

Documentación consultada el 02/12/2026. 
GroqDocs
+1
Orden de proveedores
Texto sin formato
1. ChatGPT local, si está operativo.
2. Workers AI, para trabajos pendientes.
3. Gemini o Groq, si hay cuota disponible.
4. Cola persistente hasta el siguiente ciclo.

No probaría los tres proveedores consecutivamente ante cada error individual. Si uno empieza a devolver 429 de manera reiterada, se suspende temporalmente y se pasa al siguiente.

Todos deben compartir el mismo esquema JSON y las mismas comprobaciones editoriales.

Prueba comparativa de un día

Seleccionar 50 fichas ya redactadas y validadas. Entregar las mismas evidencias a los tres proveedores y medir:

Métrica

	

Objetivo inicial




JSON válido

	

100 %




Campos obligatorios completos

	

100 %




Cifras inventadas

	

0




Nombres propios sin respaldo

	

0




Incumplimientos de longitud

	

0




Textos aceptados al primer intento

	

≥95 %




Coste adicional

	

0 €

No está verificado que las cuotas gratuitas permitan redactar todas tus novedades diarias con tus prompts actuales. Eso dependerá especialmente del volumen de evidencias, los tokens por ficha y el modelo elegido. La prueba de 50 fichas permitirá extrapolarlo.

La decisión arquitectónica importante es que, aunque fallen los cuatro proveedores, la carga bibliográfica continúe y el trabajo editorial quede pendiente.

6. Qué procesos sobran y cuáles fusionaría

Con 34 workflows por PR y 10–15 PR de código diarios, estás generando entre 340 y 510 ejecuciones de workflows potenciales, antes de contar las cargas de datos y los reintentos.

GitHub confirma que el plan Free tiene 20 jobs simultáneos para runners estándar. 
GitHub Docs

La solución no es paralelizar más. Es ejecutar menos trabajo redundante.

Tres soluciones reales

Solución

	

Coste

	

Riesgo

	

Prueba en un día




A. dorny/paths-filter

	

0 €

	

Bajo

	

Diferenciar una PR de datos de una de código




B. Consolidar CI y checks obligatorios

	

0 €

	

Medio

	

Ejecutar las mismas pruebas con menos jobs




C. Separar CI crítica y auditoría periódica

	

0 €

	

Bajo-medio

	

Comparar tiempos antes y después

Fuentes:

dorny/paths-filter, versión principal v4 y ejecuciones públicas de agosto de 2026. 
GitHub
+1

GitHub Actions: sintaxis de workflows, consultada el 02/12/2026. 
GitHub Docs

GitHub: resolución de problemas con checks obligatorios, consultada el 02/12/2026. 
GitHub Enterprise Cloud Docs

Distribución de workflows que buscaría
Objetivo de reducción de workflows por PR de datos

Actual

34

Objetivo

3
Reducción objetivo
91 %
Duración objetivo del CI de datos
10–15 min
Objetivos propuestos, no resultados medidos. Reducir workflows no implica automáticamente reducir el mismo porcentaje de tiempo.

Workflow

	

PR de datos

	

PR de código

	

Periódico




Validación de catálogo y esquemas

	

Sí

	

Sí

	

—




Build y comprobación estructural

	

Sí

	

Sí

	

—




Tests unitarios completos

	

Selectivo

	

Sí

	

—




Accesibilidad de páginas modificadas

	

Sí

	

Sí

	

—




Accesibilidad de todo el sitio

	

—

	

—

	

Semanal




Lighthouse de plantillas representativas

	

—

	

Sí

	

Semanal




Enlaces externos

	

—

	

Selectivo

	

Semanal




Análisis de dependencias

	

—

	

Si cambian

	

Semanal




Análisis estático de código

	

—

	

Sí

	

Semanal




Revisores automáticos de código

	

—

	

Sí

	

—




Caos

	

—

	

Si cambia el pipeline

	

Semanal




Deploy

	

Tras merge

	

Tras merge

	

—




Verificación de producción

	

Sí

	

Sí

	

Diaria

Lo que eliminaría de la ruta crítica

CodeRabbit, Codex y otros revisores de código para PR exclusivamente bibliográficas.

Lighthouse sobre cientos de páginas cuando comparten la misma plantilla sin modificaciones.

Comprobaciones completas de enlaces externos para cada nueva ficha.

Instalaciones repetidas de las mismas dependencias.

Builds completos duplicados entre varios jobs.

Cron de recuperación que se pisan entre sí.

Revisiones periódicas que vuelven a analizar código que no ha cambiado.

No significa eliminar esas herramientas del repositorio. Significa ejecutarlas cuando aporten información nueva.

Un único check obligatorio de entrada

La arquitectura ideal es un workflow que se ejecuta siempre y decide internamente qué pruebas necesita.

YAML
name: Catalogue CI

on:
  pull_request:

permissions:
  contents: read
  pull-requests: read

concurrency:
  group: ci-${{ github.event.pull_request.number }}
  cancel-in-progress: true

jobs:
  classify:
    runs-on: ubuntu-latest

    outputs:
      code: ${{ steps.filter.outputs.code }}

    steps:
      - uses: actions/checkout@v6

      - uses: dorny/paths-filter@v4
        id: filter
        with:
          filters: |
            code:
              - 'scripts/**'
              - 'src/**'
              - 'templates/**'
              - 'tests/**'
              - '.github/**'
              - 'requirements*.txt'
              - 'pyproject.toml'

  catalogue:
    runs-on: ubuntu-latest
    timeout-minutes: 20

    steps:
      - uses: actions/checkout@v6
      - run: bash scripts/ci-catalogue.sh

  code:
    needs: classify
    if: needs.classify.outputs.code == 'true'
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v6
      - run: bash scripts/ci-code.sh

  gate:
    name: catalogue-ci-gate
    needs: [classify, catalogue, code]
    if: always()
    runs-on: ubuntu-latest

    steps:
      - name: Validate results
        env:
          CLASSIFY: ${{ needs.classify.result }}
          CATALOGUE: ${{ needs.catalogue.result }}
          CODE: ${{ needs.code.result }}
          EXPECT_CODE: ${{ needs.classify.outputs.code }}
        run: |
          test "$CLASSIFY" = "success"
          test "$CATALOGUE" = "success"

          if [ "$EXPECT_CODE" = "true" ]; then
            test "$CODE" = "success"
          else
            test "$CODE" = "success" ||
            test "$CODE" = "skipped"
          fi

Configurar catalogue-ci-gate como check obligatorio, una vez comprobado que reproduce todas las validaciones críticas actuales.

El motivo de hacerlo así es importante: GitHub documenta que un workflow obligatorio omitido mediante filtros de rutas puede permanecer en estado pendiente y bloquear la fusión. 
GitHub Enterprise Cloud Docs

Los scripts y rutas del ejemplo son propuestas que deben adaptarse al repositorio real. La clasificación debe considerar cualquier ruta desconocida como cambio de código, no como dato inocuo.

También comprobaría con qué identidad se abren las PR automáticas. La documentación actual de GitHub indica que determinadas PR creadas mediante GITHUB_TOKEN pueden dejar las ejecuciones en estado pendiente de aprobación. Una GitHub App propia es una alternativa para mantener el flujo autónomo. 
GitHub Docs

7. Un problema adicional que detecto: el crecimiento de Cloudflare

Este merece prioridad P0 y no estaba entre tus seis preguntas.

La documentación de Cloudflare actualizada el 25/11/2026 y el 28/11/2026 confirma que:

Plataforma

	

Archivos estáticos en Free




Cloudflare Pages

	

20.000




Workers Static Assets

	

20.000 por versión

Fuentes: límites de Pages, límites de Workers y anuncio del 23/01/2026. 
Cloudflare Pages docs
+2

Tienes 18.656 URL en el sitemap. Eso no equivale necesariamente a 18.656 archivos, pero indica que debes comprobar el margen disponible inmediatamente.

Calculadora de capacidad de Cloudflare
Supuesto: una única unidad de despliegue gratuito.
Archivos estáticos actuales
Archivos nuevos al día
Capacidad utilizada

93.3 %

Archivos disponibles
1344
Días completos de crecimiento
6
Los valores iniciales son ilustrativos. Sustituye el número de URL por el recuento real de archivos de cada despliegue.

Comprobación:

Bash
find dist -type f | wc -l

Adaptar dist al directorio que realmente despliegas.

Añadiría una comprobación preventiva en CI al alcanzar 18.000 archivos y un aviso de capacidad cuando la previsión de crecimiento indique menos de 14 días disponibles.

Si realmente estás cerca del límite, estudiaría dividir los archivos entre varios proyectos de Cloudflare o servir una parte de las fichas dinámicamente desde un Worker y almacenamiento persistente, manteniendo las URL públicas.

De poco sirve conseguir 30 noches perfectas si el sistema se queda sin capacidad de publicación la segunda semana.

8. Plan de implantación ordenado por rentabilidad

Los tiempos son estimaciones de esfuerzo técnico, no plazos de trabajo comprometidos.

Prioridad

	

Tarea

	

Esfuerzo estimado

	

Beneficio




P0

	

Contar archivos y prever capacidad

	

15 min

	

Muy alto




P0

	

Auditar los 34 workflows y sus triggers

	

1 h

	

Muy alto




P0

	

Reducir CI de datos

	

2–4 h

	

Muy alto




P0

	

Publicación independiente del navegador

	

2–6 h

	

Muy alto




P0

	

Manifiesto de producción

	

1 h

	

Alto




P0

	

Healthchecks + Telegram

	

20 min

	

Alto




P0

	

Worker vigilante

	

2–4 h

	

Muy alto




P0

	

Checkpoints D1

	

3–6 h

	

Muy alto




P1

	

Recuperación de PR y conflictos

	

2–3 h

	

Alto




P1

	

Tests de caos

	

2–4 h

	

Alto




P1

	

Proveedores IA alternativos

	

2–3 h

	

Medio-alto




P2

	

Cuadro de mando

	

1–2 h

	

Medio

Plan de pruebas de aceptación
Checklist de autonomía
0/15
Ejecutar dos veces el mismo lote sin duplicados
Apagar el PC y completar la publicación
Simular HTTP 429 y recuperar automáticamente
Simular HTTP 503 y recuperar automáticamente
Cancelar el runner al 40 % y reanudar
Introducir un libro defectuoso sin perder el lote
Provocar un conflicto contra main
Omitir deliberadamente el cron de GitHub
Simular un deploy fallido
Comprobar que solo se produce un relanzamiento
Comprobar que solo se registra una incidencia por fallo
Comprobar que el móvil solo avisa si no se recupera
Verificar el límite de archivos de Cloudflare
Confirmar la publicación real desde un servicio externo
Registrar 30 noches consecutivas sin intervención humana
Copiar checklist
9. Herramientas finales que instalaría

No incorporaría quince servicios nuevos para solucionar un problema provocado, en parte, por tener demasiadas piezas.

Me quedaría con estas seis tecnologías:

Tecnología

	

Responsabilidad




GitHub Actions

	

Ejecutar el pipeline y validar cambios




Cloudflare D1

	

Checkpoints, histórico, cola editorial e incidencias




Cloudflare Worker Cron

	

Vigilancia y recuperación externa




Healthchecks.io

	

Verificar que se ha cumplido el plazo




pytest + RESPX

	

Pruebas automatizadas de resiliencia




dorny/paths-filter

	

Reducir ejecuciones innecesarias

Opcionales: Workers AI como respaldo editorial y Toxiproxy para pruebas de red avanzadas.

10. Prompt listo para Codex

Le encargaría la implantación por fases con este prompt, en lugar de pedirle que añada herramientas indiscriminadamente.

Escritura

Actúa como ingeniero senior SRE, DevOps y especialista en pipelines Python. Audita el repositorio completo y modifica la infraestructura existente para conseguir 30 noches consecutivas de cargas automáticas de catálogo sin intervención humana.

OBJETIVO PRINCIPAL

La carga debe llegar a producción antes de las 07:00 Europe/Madrid. Un fallo recuperado automáticamente dentro del plazo cuenta como éxito. Un workflow verde sin publicación verificada no cuenta como éxito.

Presupuesto adicional: 0 €. Reutiliza GitHub Actions, Cloudflare y el generador Python existente. Evita nuevas dependencias innecesarias.

FASE P0 — AUDITORÍA

Inventaría los workflows, triggers, jobs, checks obligatorios, dependencias, tiempos y causas de bloqueo.

Analiza las ejecuciones disponibles de los últimos 30 días.

Identifica duplicidades, builds redundantes, cron solapados, conflictos y dependencia del navegador.

Cuenta los archivos estáticos de cada despliegue Cloudflare y calcula el margen frente a 20.000 archivos.

Genera un diagnóstico con evidencias, rutas de archivos y prioridades.

FASE P0 — SIMPLIFICACIÓN

Reduce el CI de PR exclusivamente bibliográficas a un máximo objetivo de tres workflows.

Utiliza clasificación de cambios y un check final obligatorio que siempre se ejecute.

Conserva todas las comprobaciones críticas de integridad.

Traslada las auditorías costosas que no dependen de cada ficha a ejecuciones periódicas.

Evita ejecutar revisores automáticos de código sobre PR exclusivamente de datos.

FASE P0 — RESILIENCIA

Desacopla completamente la generación editorial mediante navegador del pipeline de publicación bibliográfica.

Implementa una cola editorial persistente con reservas temporales, reintentos y cuarentena.

Implementa checkpoints duraderos con Cloudflare D1 o reutiliza un sistema persistente equivalente si ya existe.

Garantiza idempotencia por identificador canónico y hash de contenido.

Conserva una única PR activa de carga bibliográfica.

Resuelve conflictos sobre archivos generados reconstruyéndolos desde el último main.

No marques un registro como publicado hasta confirmar su presencia en producción.

Genera un manifiesto de publicación accesible desde la web.

FASE P0 — AUTORRECUPERACIÓN

Implementa un Cloudflare Worker independiente de GitHub que compruebe el estado nocturno.

Permite como máximo una recuperación externa por lote, reservada atómicamente.

Distingue entre carga ausente, runner activo, fallo de CI, PR bloqueada y deploy fallido.

Implementa una incidencia deduplicada por lote y componente.

Integra Healthchecks.io para emitir un aviso únicamente si la recuperación no cumple el plazo.

Registra las noches esperadas incluso si GitHub no llega a iniciar ninguna ejecución.

FASE P1 — CAOS

Implementa tests aislados mediante pytest, mocks HTTP y repositorios Git temporales.

Simula 429, 5xx, timeout, ENOSPC, JSON corrupto, cancelación, conflictos Git, indisponibilidad de IA y deploy fallido.

Comprueba que dos ejecuciones del mismo lote producen exactamente el mismo resultado final.

Verifica que un fallo individual no derriba el lote.

Ejecuta las pruebas de caos sin acceso de escritura a producción.

FASE P1 — OBSERVABILIDAD

Registra frescura, cobertura, corrección, duración, libros publicados, cuarentena, reintentos, recuperaciones e intervenciones manuales.

Genera un informe móvil con el cumplimiento de las últimas 30 noches.

Distingue noches correctas al primer intento, recuperadas automáticamente y fallidas.

CRITERIOS DE ENTREGA

No inventes rutas, estados, métricas ni resultados.

Aprovecha las implementaciones existentes antes de crear otras.

Entrega cambios incrementales mediante PR independientes.

Incluye tests reproducibles y comandos exactos.

No suprimas validaciones críticas para acelerar el CI.

Marca como pendiente cualquier configuración externa que deba realizar el propietario.

No declares logrado el objetivo de 30 noches hasta disponer de 30 registros reales consecutivos que lo demuestren.

Documenta archivos modificados, resultados de pruebas, tiempos antes y después, riesgos pendientes y procedimiento de recuperación.

Conclusión

Las cuatro modificaciones que probablemente eliminarán más intervenciones humanas son:

Que ChatGPT y Edge dejen de condicionar la carga nocturna.

Que una PR bibliográfica no dispare 34 workflows.

Que las ejecuciones puedan morir y reanudarse sin perder trabajo.

Que un servicio externo compruebe la publicación y recupere los fallos.

No migraría ahora a Airflow, Prefect, Kubernetes, Temporal ni a otra plataforma completa de orquestación. Para tu volumen y arquitectura, añadirían más infraestructura de la necesaria.

Alcance de la investigación: he contrastado documentación oficial, repositorios activos, versiones y cuotas disponibles en 2025–2026. No he auditado directamente los 34 workflows de tu repositorio en esta respuesta, ni ejecutado los ejemplos contra tu infraestructura. Los horarios, umbrales, esquemas y tiempos propuestos son decisiones de diseño que requieren validación mediante las pruebas indicadas.

El éxito final no se acredita instalando herramientas, sino obteniendo 30 noches consecutivas verificadas en producción, cero intervenciones humanas y cero registros perdidos o duplicados.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High