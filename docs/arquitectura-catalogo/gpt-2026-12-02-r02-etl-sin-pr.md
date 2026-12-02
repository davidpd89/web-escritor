ChatGPT dijo:
Ronda 2 — Rediseño del ETL nocturno: carga autónoma, idempotente y sin PR

Investigación: 2 de diciembre de 2026. Fuentes: documentación oficial, repositorios públicos, código de workflows y novedades técnicas de 2025-2026. Las horas indicadas son estimaciones de adaptación a tu arquitectura, no tiempos medidos.

1. Diagnóstico: por qué llevas un mes sin una carga nocturna estable

El problema principal no es GitHub Actions, Python, Pagefind ni el volumen del catálogo por separado. Es que has convertido una operación rutinaria de incorporación de contenido en una operación de integración de software.

Actualmente, añadir un libro exige superar prácticamente el mismo proceso que modificar la arquitectura de la web. Eso crea dependencias innecesarias entre datos, código, pruebas, generación, Git y despliegue.

Indicador

	

Situación actual




Ficheros versionados

	

46.359




Ficheros desplegados

	

40.207




Tamaño del sitio

	

881 MB




Libros

	

~17.300




Crecimiento nocturno

	

~900 libros




Crecimiento estimado por noche

	

46,8 MB




CI por PR

	

60–75 min




Espera en cola

	

30–60 min




Comprobaciones de CI

	

~40




Presupuesto

	

0 €

Al ritmo de crecimiento indicado, quedan aproximadamente tres noches de margen en GitHub Pages si el tamaño por libro se mantiene. Es una proyección lineal, no una medición del próximo despliegue.

La arquitectura debe separar cuatro operaciones:

CI de código: comprueba cambios en generadores, plantillas, scripts y funcionalidades.

ETL de datos: incorpora libros, normaliza, deduplica, valida y pone registros defectuosos en cuarentena.

Construcción: genera el HTML y los índices a partir de versiones concretas de código y datos.

Publicación: despliega una construcción validada sin necesidad de fusionar una PR.

Arquitectura actual
Arquitectura propuesta

Una novedad especialmente relevante: GitHub introdujo el 7 de mayo de 2026 la opción queue: max para grupos de concurrencia. Permite conservar hasta 100 ejecuciones pendientes en lugar de reemplazar continuamente la ejecución pendiente anterior. Esto afecta directamente a uno de tus ocho fallos. 
GitHub Changelog
+1

La publicación desde artefactos también está soportada directamente por GitHub Pages mediante sus acciones oficiales, sin necesidad de versionar el HTML generado. 
GitHub Docs
+1

2. Los ocho fallos: 24 soluciones concretas

Todas las fuentes sin fecha explícita de publicación se han consultado el 02/12/2026. Las alternativas de cada apartado pueden combinarse, aunque marco en negrita la que implantaría primero.

P0. Fallo 1 — No hay diferencias y el pipeline reintenta durante cuatro horas

La ausencia de cambios debe ser un resultado satisfactorio del ETL, no una excepción.

Solución

	

Adaptación

	

Riesgo




A. Comprobar git diff --cached --quiet antes del commit.

	

30–60 min

	

Muy bajo




B. Hash determinista del catálogo antes y después del ETL.

	

1–2 h

	

Bajo




C. Reintentos selectivos mediante Tenacity, exclusivamente para errores transitorios.

	

2–3 h

	

Bajo

Implementaciones y referencias:

A: Open Jobs Data — workflow real de actualización, 2026. He comprobado que distingue explícitamente la ausencia de cambios del commit efectivo. 
GitHub

B: OWID/etl, consultado en diciembre de 2026. Pipeline basado en dependencias y contenido. 
GitHub

C: Tenacity, repositorio y documentación, consultados en diciembre de 2026. 
GitHub

Implementación inmediata:

Bash
set -euo pipefail

git add -- data/

if git diff --cached --quiet; then
    echo "NO_CHANGES: ejecución correcta"
    echo "changed=false" >> "$GITHUB_OUTPUT"
    exit 0
fi

git commit -m "data: actualización nocturna"
git push

echo "changed=true" >> "$GITHUB_OUTPUT"

No utilizaría git commit || exit 0 indiscriminadamente: también podría ocultar errores reales de Git.

El ETL debe distinguir al menos estos estados:

Resultado

	

Comportamiento




SUCCESS

	

Continuar




NO_CHANGES

	

Terminar correctamente




PARTIAL_SUCCESS

	

Publicar registros válidos




TRANSIENT_ERROR

	

Reintentar la operación concreta




PERMANENT_ERROR

	

Detener esa operación y registrar la causa




SYSTEM_ERROR

	

Conservar la publicación anterior

Nunca se debe reejecutar durante cuatro horas un error determinista.

P0. Fallo 2 — Un ISBN duplicado tumba toda la carga

El ISBN repetido es una situación normal cuando consultas varias fuentes o repites una extracción.

Solución

	

Adaptación

	

Riesgo




A. Diccionario Python indexado por ISBN normalizado.

	

1–3 h

	

Bajo




B. SQLite con clave primaria y UPSERT.

	

4–8 h

	

Bajo




C. DuckDB con deduplicación previa y ON CONFLICT.

	

5–9 h

	

Medio

Implementaciones:

A: Pydantic, versiones publicadas en noviembre de 2026, para normalizar y validar registros antes de fusionarlos. 
GitHub

B: sqlite-utils, versión 4.0 del 07/07/2026, y SQLite UPSERT. 
GitHub
+1

C: DuckDB y documentación de INSERT, consultados el 02/12/2026. 
DuckDB

Ejemplo SQLite:

SQL
CREATE TABLE IF NOT EXISTS books (
    isbn TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    content_hash TEXT NOT NULL
);

INSERT INTO books (isbn, payload, content_hash)
VALUES (?, ?, ?)
ON CONFLICT(isbn) DO UPDATE SET
    payload = excluded.payload,
    content_hash = excluded.content_hash
WHERE books.content_hash != excluded.content_hash;

Antes del UPSERT debes aplicar una política determinista de combinación: preservar las correcciones editoriales, no sustituir campos válidos por vacíos y resolver discrepancias según la prioridad de las fuentes.

Así, procesar dos veces los mismos 900 libros produce el mismo catálogo, no 1.800 registros ni un error.

P0. Fallo 3 — Un contrato incumplido elimina los 900 libros del lote

Hay que separar los contratos por registro de los contratos globales del sistema.

Solución

	

Adaptación

	

Riesgo




A. Validación individual con Pydantic y cuarentena JSONL.

	

4–6 h

	

Bajo




B. Pandera con validación diferida e identificación de filas defectuosas.

	

4–8 h

	

Bajo-medio




C. Bisección automática del lote cuando los contratos antiguos no identifican el ISBN.

	

3–6 h

	

Medio

Implementaciones:

A: Pydantic — repositorio y versiones, noviembre de 2026.

B: Pandera — lazy validation y releases, consultados el 02/12/2026. 
GitHub
+1

C: Hypothesis, como referencia para reducción de casos defectuosos. La adaptación mediante bisección de lotes es una implementación propia, no una funcionalidad directa de esa biblioteca.

Con 900 candidatos, si fallan 14 registros y no existe un problema global, deben incorporarse 886 y conservarse los otros 14 para su reparación posterior.

La bisección sería un puente temporal para reutilizar los contratos existentes. No la utilizaría como mecanismo permanente para validaciones que pueden ejecutarse directamente por ISBN.

P0. Fallo 4 — La PR de datos queda detrás de main y repite 75 minutos de CI

Solución

	

Adaptación

	

Riesgo




A. Rama de datos independiente, commit directo validado y despliegue desde artefacto.

	

5–10 h

	

Bajo-medio




B. Repositorio independiente para el catálogo.

	

6–12 h

	

Bajo-medio




C. Mantener temporalmente la PR, pero dividir los checks por tipo de modificación.

	

3–6 h

	

Medio

Implementaciones:

A: actions/deploy-pages y workflows personalizados de GitHub Pages, documentación vigente. 
GitHub Docs

B: simonwillisonblog-backup, con actividad constatada en octubre de 2026 y datos mantenidos separadamente. 
GitHub

C: dorny/paths-filter, con actividad verificada en agosto de 2026, para ejecutar comprobaciones según los ficheros afectados. 
GitHub

Un detalle importante: un commit realizado con GITHUB_TOKEN no inicia automáticamente otro workflow de tipo push. Por eso conviene que el mismo workflow continúe hacia construcción y publicación, o que se utilice workflow_dispatch explícitamente. 
GitHub Docs

La incorporación rutinaria de libros no debería tocar nunca main.

P1. Fallo 5 — Colas de GitHub Actions de 30–60 minutos

Solución

	

Adaptación

	

Riesgo




A. Reducir ejecuciones y concentrar el ETL en un workflow programado fuera de las horas punta.

	

1–3 h

	

Bajo




B. Runner autoalojado en tu PC, con programación local o GitHub Actions.

	

3–5 h

	

Medio; depende del PC




C. Cloudflare Cron como supervisor externo que comprueba el estado y solicita recuperación.

	

3–6 h

	

Medio; no elimina la cola de GitHub

Implementaciones:

A: GitHub Events — schedule, documentación vigente. GitHub confirma que la programación puede retrasarse bajo carga elevada. 
GitHub Docs

B: actions/runner y documentación de runners autoalojados.

C: Cloudflare Workers SDK, actividad en noviembre de 2026, y Cron Triggers. 
GitHub
+1

Programación inicial sugerida:

YAML
on:
  schedule:
    - cron: '17 1 * * *'
  workflow_dispatch:

Las 01:17 UTC corresponden a las 02:17 en horario peninsular de invierno y las 03:17 en verano.

Mi objetivo no sería ejecutar tres cargas completas cada noche, sino una carga principal y una recuperación condicionada a que queden operaciones pendientes.

P0. Fallo 6 — Ficheros demasiado grandes para GitHub

Aquí confluyen el tamaño de los datos, el crecimiento del histórico Git y el tamaño de la publicación. No son el mismo problema.

Solución

	

Adaptación

	

Riesgo




A. Mantener el JSON troceado y sacar HTML/Pagefind del versionado Git.

	

4–8 h

	

Bajo-medio




B. Guardar snapshots comprimidos en Cloudflare R2.

	

5–9 h

	

Medio




C. Guardar snapshots como artefactos de Actions y respaldarlos mediante almacenamiento persistente.

	

3–6 h

	

Medio

Implementaciones:

A: actions/upload-pages-artifact y GitHub — archivos grandes. 
GitHub
+1

B: Cloudflare R2 — precios, actualizado el 30/10/2026, y Workers SDK.

C: actions/upload-artifact y actions/download-artifact, con funcionalidades nuevas publicadas el 26/02/2026. 
GitHub Changelog

Tu división en 64 ficheros por hash ya es una buena solución para el catálogo. Con 48 MB de JSON, el tamaño medio actual de cada fragmento sería de 750 KB.

El siguiente paso es dejar de almacenar en Git los miles de ficheros que pueden reconstruirse desde los datos originales.

No obstante, eliminar el HTML del repositorio no reduce por sí solo el tamaño del sitio desplegado. A 900 libros diarios, la migración de la publicación completa fuera de GitHub Pages también es prioritaria.

P0. Fallo 7 — Runs cancelados por concurrencia

Solución

	

Adaptación

	

Riesgo




A. queue: max y cancel-in-progress: false.

	

15–30 min

	

Muy bajo




B. Grupos de concurrencia distintos para datos, CI y publicación.

	

1–2 h

	

Bajo




C. Bloqueo de escritura con control de versión en R2 o persistencia transaccional.

	

4–8 h

	

Medio

Implementaciones:

A: GitHub Changelog, 07/05/2026.

B: GitHub Actions — control de concurrencia.

C: R2 — operaciones condicionales y modelo de consistencia, actualizado el 10/11/2026. 
Cloudflare R2 docs

Configuración para el escritor único del catálogo:

YAML
concurrency:
  group: catalogue-writer
  cancel-in-progress: false
  queue: max

Y para CI de las PR de código:

YAML
concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true

El comportamiento es deliberadamente distinto. Una carga de contenido debe conservar su trabajo; una comprobación de código obsoleta puede sustituirse por otra más reciente.

P1. Fallo 8 — Playwright agota los 35–40 minutos

Solución

	

Adaptación

	

Riesgo




A. Suite específica de contenido: contratos exhaustivos y navegador sobre una muestra representativa.

	

5–8 h

	

Bajo-medio




B. Dividir Playwright en 4–6 shards paralelos.

	

2–4 h

	

Bajo




C. Separar pruebas rápidas y exhaustivas; ejecutar estas últimas periódicamente y en cambios de código.

	

3–6 h

	

Bajo-medio

Implementaciones:

A: Playwright — buenas prácticas y CI.

B: Playwright — sharding, documentación vigente. 
Playwright

C: dorny/paths-filter y Playwright — integración continua. 
GitHub

Configuración inicial para la suite completa:

YAML
strategy:
  fail-fast: false
  max-parallel: 4
  matrix:
    shard: [1, 2, 3, 4]

steps:
  # Checkout, instalación y recuperación del build
  - run: |
      npx playwright test \
        --shard=${{ matrix.shard }}/4

El sharding reduce el tiempo de ejecución cuando hay runners disponibles, pero puede incrementar la espera si las colas están saturadas.

No probaría con navegador las 18.431 fichas todas las noches. Comprobaría sus invariantes estructurales mediante Python y utilizaría Playwright para detectar fallos de navegación, renderizado, búsqueda, accesibilidad e interacción en páginas representativas.

3. Comparativa: dónde almacenar los datos

No sustituiría el JSON inmediatamente. El formato actual, dividido en 64 fragmentos, permite separar los datos del código con un coste de migración reducido.

Almacenamiento

	

Adaptación

	

Persistencia

	

Historial

	

Encaje




Rama catalogue-data

	

3–5 h

	

Permanente

	

Git

	

Excelente




Repositorio de datos

	

5–8 h

	

Permanente

	

Git

	

Excelente




Cloudflare R2

	

5–9 h

	

Permanente

	

Snapshots propios

	

Muy bueno




SQLite en artefacto

	

4–8 h

	

Temporal

	

Snapshots

	

Bueno




Dolt

	

10–16 h

	

Según almacenamiento

	

Versionado SQL

	

Excesivo ahora




DuckDB en artefacto

	

6–10 h

	

Temporal

	

Snapshots

	

Bueno para análisis

Rama independiente: mi primera elección

Estructura propuesta:

main

scripts/

templates/

tests/

.github/workflows/

requirements.txt

catalogue-data

catalogue/ — 64 fragmentos

quarantine/

checkpoints/

manifests/

state.json

Artefacto generado

recomendaciones/

pagefind/

assets/

index.html

build-manifest.json

La rama de datos no se fusiona nunca con main. El workflow descarga ambas versiones en carpetas separadas:

YAML
- uses: actions/checkout@v6
  with:
    ref: ${{ github.sha }}
    path: app

- uses: actions/checkout@v6
  with:
    ref: catalogue-data
    path: dataset

Ventajas: conservas Python, los 64 JSON actuales, el historial y el mecanismo de recuperación mediante Git. No necesitas contratar ni mantener infraestructura adicional.

Repositorio de referencia: actions/checkout.

Repositorio de datos independiente

Sería el destino final si quieres reducir también el peso del repositorio de código y separar completamente ambos ciclos de vida.

Texto sin formato
web-escritor/
web-escritor-data/

El segundo repositorio contiene exclusivamente datos, manifiestos, cuarentena y estado del ETL.

El primero descarga una revisión concreta del segundo y genera la web. El despliegue registra ambos SHA.

Es el patrón más cercano a los repositorios independientes de datos de Simon Willison.

Cloudflare R2

R2 es especialmente interesante para copias comprimidas, respuestas originales de las APIs, checkpoints y versiones desplegables.

Según la documentación actualizada el 30/10/2026, incluye mensualmente:

Almacenamiento
10 GB
GB-mes incluidos
Operaciones clase A
1 millón
Principalmente escrituras
Operaciones clase B
10 millones
Principalmente lecturas
Transferencia saliente
0 €
Sin coste de egreso directo

Fuente: Cloudflare R2 Pricing. 
Cloudflare R2 docs

En tu caso, la estructura podría ser:

Texto sin formato
catalogue/
  snapshots/<sha256>.json.gz
  raw/<source>/<date>/<batch>.json.gz
  quarantine/<date>.jsonl.gz
  manifests/<run_id>.json
  state/latest.json

R2 soporta escrituras condicionales atómicas. Esto permite actualizar latest.json solo si nadie ha modificado la versión anterior mientras se procesaba el catálogo.

Fuente: R2 Consistency Model, 10/11/2026.

Lo utilizaría para respaldos y recuperación, no como dependencia imprescindible de la primera versión del nuevo ETL. Su coste será de 0 € mientras el consumo permanezca dentro de las cantidades incluidas; no lo consideraría un servicio de coste cero garantizado sin control de consumo.

SQLite, Dolt y DuckDB

Característica

	

SQLite

	

Dolt

	

DuckDB




Claves únicas

	

Sí

	

Sí

	

Sí




Actualizaciones idempotentes

	

Sí

	

Sí

	

Sí




Transacciones

	

Sí

	

Sí

	

Sí




Historial integrado por versiones

	

No

	

Sí

	

No




Python

	

Excelente

	

Bueno

	

Excelente




Facilidad de migración

	

Alta

	

Media

	

Alta




Análisis masivo

	

Bueno

	

Bueno

	

Excelente

SQLite: es mi elección si el JSON empieza a complicar las actualizaciones, la deduplicación y la cuarentena. sqlite-utils.

Dolt: interesante si necesitas ramas, diferencias y versiones a nivel de filas SQL. Para tu catálogo actual, introduce más complejidad de la necesaria. Dolt — versiones activas. 
GitHub

DuckDB: excelente para análisis del catálogo, detección de anomalías, clasificación masiva y procesamiento de Parquet. DuckDB — versiones.

No conservaría la única copia de ninguna de estas bases de datos en artefactos temporales de Actions. Los usaría como medio de transporte entre jobs, con una copia persistente independiente.

4. Comparativa de publicación sin PR

Método

	

Adaptación

	

Riesgo

	

Resultado




Commit directo a rama de datos

	

3–5 h

	

Bajo

	

Elimina PR y rebase




Despliegue directo desde artefacto

	

4–8 h

	

Bajo-medio

	

Elimina versionado del HTML




Commit de HTML a rama de publicación

	

3–5 h

	

Medio

	

Elimina PR, conserva peso de Git

Mi elección es combinar los dos primeros: commit directo únicamente para datos y publicación del HTML desde el artefacto generado.

GitHub Pages permite seleccionar GitHub Actions como fuente de publicación en Settings → Pages → Build and deployment. El contenido se publica usando upload-pages-artifact y deploy-pages.

Documentación oficial con ejemplos YAML, consultada el 02/12/2026.

El problema inmediato de Cloudflare

Actualmente no basta con repartir Pagefind. También debes empezar a repartir las fichas HTML: tienes 18.431 en /recomendaciones/, por lo que un único Worker que las contenga dejará de ser suficiente en breve.

Propondría esta distribución:

Texto sin formato
web-core
web-books-00
web-books-01
web-books-02
...
web-search-00
web-search-01
web-search-02
...

La asignación debe ser determinista, mediante prefijo o hash de la ruta. Un manifiesto debe identificar qué Worker sirve cada grupo.

Cloudflare confirma el soporte para dividir aplicaciones entre Workers mediante service bindings. 
Cloudflare Workers docs
+1

Además, la publicación de varios Workers debe respetar el orden de dependencias:

Texto sin formato
1. Preparar todos los fragmentos.
2. Publicar los nuevos fragmentos.
3. Verificar las rutas de cada fragmento.
4. Activar la nueva versión del enrutador.
5. Conservar temporalmente la versión anterior.

Para que esto sea realmente consistente, los nuevos fragmentos no deben sobrescribir los que sigue utilizando la versión anterior. Hay que mantener generaciones compatibles o destinos versionados. En caso contrario, el despliegue del enrutador al final no garantiza atomicidad.

Fuente: Cloudflare — Version skew and static assets, consultada el 02/12/2026.

5. Diseñar un ETL que se recupere solo

La propiedad importante no es que el pipeline nunca falle. Es que un fallo no obligue a volver a empezar.

Para ello, cada fase debe tener entradas, salidas, identificadores y estados persistentes.

Una recuperación reutiliza los checkpoints válidos y continúa desde la primera fase incompleta.
5.1. Manifiesto persistente de ejecución

Cada lote debe conservar un fichero como este:

JSON
{
  "schema_version": 1,
  "batch_id": "2026-12-02-todostuslibros-001",
  "status": "PARTIAL_SUCCESS",
  "code_sha": "git-sha",
  "base_data_sha": "git-sha",
  "candidate_data_sha": "git-sha",
  "stages": {
    "extract": "complete",
    "normalize": "complete",
    "validate": "complete",
    "commit": "complete",
    "build": "pending",
    "publish": "pending"
  },
  "metrics": {
    "fetched": 900,
    "inserted": 870,
    "updated": 14,
    "unchanged": 7,
    "quarantined": 9
  },
  "attempts": {
    "extract": 1,
    "build": 0,
    "publish": 0
  }
}

Los valores son ilustrativos.

El hash de cada fase debe depender de sus entradas reales: versión de datos, versión de código, configuración y versión del esquema. Si cambia un generador, puede ser necesario repetir el build, pero no volver a consultar las APIs.

No guardes estos checkpoints exclusivamente en el disco del runner. Si GitHub cancela la ejecución, perderías precisamente la información necesaria para recuperarla.

5.2. Política de reintentos

Fallo

	

Acción automática




HTTP 429

	

Respetar Retry-After




HTTP 500–599

	

Reintento limitado con espera exponencial




Timeout de conexión

	

Reintentar esa petición




ISBN duplicado

	

Combinar registros




ISBN inválido

	

Cuarentena




Contrato individual incumplido

	

Cuarentena




Contrato global incumplido

	

Bloquear publicación




Sin diferencias

	

Éxito sin cambios




Build defectuoso

	

Conservar datos validados




Despliegue defectuoso

	

Mantener versión anterior




Run cancelado

	

Recuperar desde checkpoint

Ejemplo con Tenacity y HTTPX:

Python
Ejecutar
import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)




class TransientAPIError(Exception):
    pass




@retry(
    retry=retry_if_exception_type(
        (TransientAPIError, httpx.TransportError)
    ),
    stop=stop_after_attempt(4),
    wait=wait_random_exponential(
        multiplier=2,
        max=60,
    ),
    reraise=True,
)
def fetch_json(url):
    response = httpx.get(url, timeout=30)


    if 500 <= response.status_code <= 599:
        raise TransientAPIError(
            f"HTTP {response.status_code}"
        )


    response.raise_for_status()
    return response.json()

El tratamiento de HTTP 429 debe implementarse separadamente para interpretar Retry-After y persistir la hora del siguiente intento si la espera excede el presupuesto temporal de la ejecución.

Referencia: Tenacity — documentación de reintentos.

5.3. Dead-letter queue por ISBN

No necesitas RabbitMQ, Kafka ni Redis para gestionar 900 libros cada noche. Una cola persistente en JSONL o SQLite resulta suficiente.

JSON
{
  "isbn": "9780000000000",
  "source": "todostuslibros",
  "stage": "validate",
  "error_code": "INVALID_ISBN_CHECKSUM",
  "attempts": 1,
  "first_seen": "2026-12-02T01:17:00Z",
  "next_retry_at": null,
  "payload_ref": "raw/batch-001.json.gz",
  "status": "quarantined"
}

La clave de cuarentena debe combinar la identidad del registro o de la fuente, el hash de su contenido y la versión de la regla que lo rechazó. De esta manera, no acumulas cientos de copias del mismo error.

Ejemplo de validación individual:

Python
Ejecutar
from pydantic import BaseModel, ValidationError, field_validator




class Book(BaseModel):
    isbn: str
    title: str


    @field_validator("isbn")
    @classmethod
    def validate_isbn(cls, value):
        value = value.replace("-", "").replace(" ", "")


        if len(value) != 13 or not value.isascii():
            raise ValueError("Invalid ISBN length")


        if not value.isdecimal():
            raise ValueError("Invalid ISBN characters")


        checksum = sum(
            int(n) * (1 if i % 2 == 0 else 3)
            for i, n in enumerate(value)
        )


        if checksum % 10 != 0:
            raise ValueError("Invalid ISBN checksum")


        return value


    @field_validator("title")
    @classmethod
    def validate_title(cls, value):
        value = value.strip()


        if not value:
            raise ValueError("Empty title")



Es un núcleo de ejemplo: en producción debes incorporar el esquema real del libro, preservar el resto de los campos, validar los prefijos ISBN correspondientes y normalizar ISBN-10 cuando proceda.

Simulador del efecto de la cuarentena
Libros recibidos
900
Registros defectuosos
14

ETL actual

0 libros incorporados

ETL con cuarentena

886 libros válidos

Válidos
Cuarentena: 14
Porcentaje de candidatos recuperables, suponiendo que son nuevos, únicos y que no existe un fallo global
98.4 %
5.4. Autorrecuperación sin bucles infinitos

Cada entrada en cuarentena debe pertenecer a una de tres categorías operativas:

Categoría

	

Ejemplo

	

Recuperación




Reparación automática

	

ISBN con guiones

	

Normalizar inmediatamente




Reparación diferida

	

Campo ausente que puede aportar otra fuente

	

Reconsultar posteriormente




Reparación editorial o técnica

	

Regla semántica incumplida

	

Reprocesar cuando cambie la fuente o el validador

Para detectar un fallo sistémico propondría un umbral inicial del 10 % de registros rechazados. Si se supera, no se promociona el nuevo catálogo hasta evaluar el motivo.

Ese porcentaje es una decisión de diseño ajustable, no un estándar externo.

No interesa que una API cambie su estructura, el ETL rechace todos los libros y termine informando de un éxito aparente.

6. Comparación de orquestadores: Dagster, Prefect, Airflow, Kestra y Mage

He localizado repositorios públicos de los cinco proyectos. La cuestión no es cuál tiene más funcionalidades, sino cuál aporta recuperación real sin aumentar el mantenimiento ni el coste.

Orquestador

	

Patrón destacado

	

Adaptación estimada

	

Riesgo para tu caso




Python + Actions

	

Checkpoints propios, jobs y persistencia

	

12–20 h

	

Bajo




Prefect

	

Flows, tareas, caché y reintentos

	

8–16 h

	

Bajo-medio




Dagster

	

Assets, particiones y dependencias

	

16–28 h

	

Medio




Airflow

	

DAG, backfill y gestión de tareas

	

24–40 h

	

Alto




Kestra

	

YAML, reintentos y replay

	

12–24 h

	

Medio-alto




Mage

	

Bloques visuales de transformación

	

12–24 h

	

Medio-alto

Estas horas representan la adaptación del sistema de orquestación, partiendo de scripts ETL existentes. No incluyen todas las correcciones anteriores.

Esfuerzo estimado de adopción (punto medio, horas)

Prefect

12 h

Python + Actions

16 h

Kestra

18 h

Mage

18 h

Dagster

22 h

Airflow

32 h

Prefect — El candidato más razonable si quieres un framework

Repositorio: PrefectHQ/prefect.

Actividad verificada: versión 3.9.6 publicada el 30/11/2026. 
GitHub

Puedes transformar los scripts actuales en tareas sin rehacer necesariamente su lógica interna:

Python
Ejecutar
from prefect import flow, task




@task(retries=3, retry_delay_seconds=30)
def extract():
    return fetch_candidates()




@task
def transform(raw):
    return normalize_and_validate(raw)




@task
def persist(result):
    return save_catalogue(result)




@flow(name="nightly-catalogue")
def nightly_catalogue():
    raw = extract()
    result = transform(raw)
    persist(result)




if __name__ == "__main__":
    nightly_catalogue()

Se puede ejecutar como proceso Python dentro de GitHub Actions.

Prefect permite cachear resultados mediante políticas y claves de caché. Para recuperaciones entre runners necesitas almacenamiento persistente, no la caché local efímera.

Documentación de caching de Prefect.

Dagster — El mejor modelo conceptual para datos derivados

Repositorio: dagster-io/dagster, actividad reciente verificada en 2026.

Su enfoque permite modelar el catálogo y sus derivados como activos:

Texto sin formato
raw_books
    ↓
normalized_books
    ↓
validated_catalogue
    ├── book_pages
    ├── genre_pages
    ├── author_pages
    ├── sitemap
    └── pagefind_index

Cada activo tiene dependencias, materializaciones y comprobaciones.

Es especialmente interesante si quieres evolucionar hacia un sistema incremental que reconstruya solo los componentes afectados.

Para la carga nocturna actual adoptaría este patrón arquitectónico sin instalar necesariamente Dagster.

Airflow — Robusto, pero sobredimensionado

Repositorio: apache/airflow.

La documentación de buenas prácticas de Airflow 3.4.0, vigente a diciembre de 2026, recomienda diseñar tareas repetibles y utilizar actualizaciones idempotentes en lugar de inserciones que puedan duplicar datos. 
Airflow 3.4.0 Documentation

Es una referencia excelente para diseñar tus scripts. No veo justificación para mantener su infraestructura completa únicamente para este catálogo.

Kestra — El mejor para orquestación declarativa y recuperación visual

Repositorio: kestra-io/kestra, con actividad constatada en 2026.

Ofrece reintentos, ejecución de scripts Python y repetición desde tareas concretas.

Sus tres conceptos más aprovechables son:

Reintentos por tarea.

Replay desde una fase determinada.

Checkpoints dentro de scripts.

El problema es que su mayor valor aparece cuando mantienes un servicio de orquestación operativo y persistente.

Mage — Adecuado para ETL visual

Repositorio: mage-ai/mage-ai, consultado el 02/12/2026.

Su estructura por bloques facilita separar extracción, transformación, exportación y comprobación de datos.

Sin embargo, no he confirmado una versión reciente de 2026 del núcleo con la misma claridad que en Prefect, Dagster o Kestra. No lo priorizaría sin comprobar primero su historial de commits y versiones.

Veredicto sobre los cinco frameworks

Para este proyecto, usaría Python y GitHub Actions, adoptando los patrones de Prefect, Dagster y Airflow.

Los frameworks no solucionan por sí mismos la disponibilidad de runners de GitHub, los conflictos de publicación ni la persistencia de checkpoints. Antes de instalar uno hay que resolver esas tres cuestiones.

7. Cómo lo hacen proyectos públicos reales

Esta es probablemente la parte más útil de la investigación: hay proyectos que procesan cantidades considerables de datos sin convertir cada actualización en una PR de software.

Simon Willison — Git Scraping

Patrón: extracción programada, comparación y commit directo.

Repositorio plantilla · Artículo original del 09/10/2020 · Publicaciones y ejemplos de 2025

El patrón consiste en descargar datos, normalizarlos para obtener diferencias legibles y guardar los cambios en Git automáticamente. Es el equivalente conceptual de tus 64 fragmentos JSON.

Datasette y Simon Willison Blog Backup

Patrón: datos versionados y despliegue derivado.

Workflow real de backup · Web oficial de Datasette

He comprobado el código del workflow de backup, con actividad del repositorio constatada en octubre de 2026.

Tiene una fase de copia de datos que detecta cambios y una fase posterior de construcción y despliegue que se ejecuta condicionalmente. No necesita una PR para incorporar cada actualización. 
GitHub

Además, el script de construcción de datasette.io recupera información procedente de otros repositorios.

Es uno de los mejores ejemplos para adaptar a tu proyecto.

GitHub OCTO — Flat Data

Patrón: ETL programado con transformación y commit automático.

Repositorio Flat · Flat Data Marketplace

Hay una novedad importante: GitHub archivó el repositorio de Flat el 6 de agosto de 2026. He comprobado el aviso directamente en GitHub. 
GitHub

Su arquitectura sigue siendo una referencia válida, pero no incorporaría esta acción como nueva dependencia del proyecto.

Our World in Data — ETL

Patrón: grafo de dependencias y procesamiento basado en contenido.

owid/etl · Descripción técnica del proyecto

Su arquitectura representa el procesamiento mediante un grafo de operaciones y permite gestionar las dependencias entre los distintos productos de datos.

El patrón que copiaría es la identificación del contenido y sus dependencias, no toda su infraestructura.

OWID sigue utilizando PR para determinados cambios. No sería correcto presentarlo como un ejemplo de eliminación absoluta de PR. 
GitHub

Open Jobs Data

Patrón: catálogo de decenas de miles de registros y actualización automática.

Repositorio · Workflow de actualización diaria

Su documentación registra aproximadamente 37.000 ofertas de empleo de 378 empresas en agosto de 2026.

He verificado que el workflow actualiza el conjunto de datos, comprueba si existen diferencias y realiza un commit directo cuando corresponde.

Su README registra una ejecución completa de aproximadamente 102 segundos, aunque ese tiempo no es extrapolable a tu generación de HTML, pruebas e indexación. Tampoco he comprobado que todas sus ejecuciones diarias posteriores a agosto hayan terminado correctamente. 
GitHub
+1

Qué copiar de cada proyecto

Proyecto

	

Técnica que incorporaría




Git Scraping

	

Commit únicamente cuando cambian datos




Datasette

	

Datos independientes de su presentación




Flat Data

	

Extracción y transformación programadas




OWID

	

Hashes y dependencias de productos derivados




Open Jobs Data

	

Actualización rutinaria sin PR




Airflow

	

Tareas idempotentes




Prefect

	

Reintentos y caché por tarea




Kestra

	

Recuperación desde checkpoints

8. Workflow YAML propuesto para tu arquitectura

El objetivo es sustituir la PR nocturna por un workflow independiente que pueda guardar datos válidos aunque posteriormente falle la generación o el despliegue.

Nombre sugerido:

Texto sin formato
.github/workflows/catalogue-nightly.yml
YAML
name: Catalogue nightly ETL

on:
  schedule:
    - cron: '17 1 * * *'
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: catalogue-writer
  cancel-in-progress: false
  queue: max

jobs:
  etl:
    runs-on: ubuntu-latest
    timeout-minutes: 90

    permissions:
      contents: write

    outputs:
      data_sha: ${{ steps.persist.outputs.data_sha }}

    steps:
      - name: Checkout application
        uses: actions/checkout@v6
        with:
          ref: ${{ github.sha }}
          path: app

      - name: Checkout catalogue
        uses: actions/checkout@v6
        with:
          ref: catalogue-data
          path: dataset

      - name: Setup Python
        uses: actions/setup-python@v6
        with:
          python-version: '3.12'

      - name: Install dependencies
        run: |
          pip install -r app/requirements.txt

      - name: Resume or start ETL
        run: |
          python app/scripts/nightly_etl.py \
            --data-dir dataset \
            --resume

      - name: Validate catalogue
        run: |
          python app/scripts/validate_catalogue.py \
            --data-dir dataset

      - name: Persist catalogue
        id: persist
        working-directory: dataset
        shell: bash
        run: |
          set -euo pipefail

          git config user.name "catalogue-bot"
          git config user.email "catalogue-bot@users.noreply.github.com"

          git add -- .

          if git diff --cached --quiet; then
            echo "NO_CHANGES"
          else
            git commit -m "data: nightly catalogue refresh"
            git push origin HEAD:catalogue-data
          fi

          echo "data_sha=$(git rev-parse HEAD)" \
            >> "$GITHUB_OUTPUT"

  build:
    needs: etl
    runs-on: ubuntu-latest
    timeout-minutes: 60

    steps:
      - uses: actions/checkout@v6
        with:
          ref: ${{ github.sha }}
          path: app

      - uses: actions/checkout@v6
        with:
          ref: ${{ needs.etl.outputs.data_sha }}
          path: dataset

      - uses: actions/setup-python@v6
        with:
          python-version: '3.12'

      - name: Install dependencies
        run: pip install -r app/requirements.txt

      - name: Generate website
        run: |
          python app/scripts/build_site.py \
            --data-dir dataset \
            --output dist

      - name: Validate generated site
        run: |
          python app/scripts/validate_build.py \
            --site-dir dist

      - name: Content smoke tests
        run: |
          python app/scripts/smoke_test_content.py \
            --site-dir dist

      - name: Upload validated build
        uses: actions/upload-artifact@v4
        with:
          name: validated-site
          path: dist/
          retention-days: 2

  publish:
    needs: [etl, build]
    runs-on: ubuntu-latest
    timeout-minutes: 30
    environment: production

    concurrency:
      group: site-publication
      cancel-in-progress: false
      queue: max

    steps:
      - uses: actions/checkout@v6
        with:
          ref: ${{ github.sha }}
          path: app

      - uses: actions/download-artifact@v4
        with:
          name: validated-site
          path: dist

      - name: Deploy validated build
        run: |
          bash app/scripts/deploy_cloudflare.sh dist

Estado de verificación: la sintaxis fundamental de Actions, las acciones de checkout, artefactos y concurrencia están respaldadas por la documentación consultada. No he ejecutado este workflow contra tu repositorio. Los nombres de scripts y argumentos son interfaces propuestas que hay que adaptar a los que existen realmente.

Hay cuatro detalles imprescindibles en esa adaptación:

nightly_etl.py debe guardar checkpoints durante la extracción, no solamente cuando termina.

build_site.py debe incluir la generación de Pagefind y sus dependencias.

La publicación de código y la nocturna deben compartir un coordinador de publicación que impida activar una revisión obsoleta. El grupo de concurrencia por sí solo no garantiza esa comprobación.

Si no hay datos nuevos, debe comprobarse si queda alguna revisión validada pendiente de publicación. No debe repetirse el build si el par código/datos ya está publicado correctamente.

Publicación adicional en GitHub Pages

Mientras el tamaño lo permita, puedes añadir estas operaciones al job de construcción y otro job de publicación:

YAML
- name: Prepare Pages artifact
  uses: actions/upload-pages-artifact@v4
  with:
    path: dist
YAML
deploy-pages:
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
    - name: Deploy Pages
      id: deployment
      uses: actions/deploy-pages@v4

Fuentes oficiales: upload-pages-artifact, deploy-pages y configuración completa.

Por el tamaño de tu web, no utilizaría GitHub Pages como condición imprescindible para considerar correcta la carga nocturna.

9. Cómo reducir los 40 checks sin perder calidad

No eliminaría pruebas: cambiaría dónde y cuándo se ejecutan.

Comprobación

	

PR de código

	

ETL nocturno

	

Auditoría semanal




Tests unitarios Python

	

Sí

	

Específicos

	

Sí




Esquema de libros

	

Sí

	

Todos

	

Sí




ISBN duplicados

	

Sí

	

Todos

	

Sí




Contratos editoriales

	

Sí

	

Nuevos y modificados

	

Todos




Referencias cruzadas

	

Sí

	

Todos

	

Sí




Generación HTML

	

Sí

	

Sí

	

Sí




Integridad de Pagefind

	

Sí

	

Sí

	

Sí




Playwright funcional

	

Completo

	

Muestra

	

Completo




Reflow responsive

	

Completo

	

Muestra

	

Completo




pa11y

	

Completo

	

Muestra

	

Completo




Enlaces internos

	

Sí

	

Sí

	

Sí




Enlaces externos

	

Según cambio

	

No bloqueante

	

Sí




Despliegue y smoke test

	

Sí

	

Sí

	

Sí

Muestra nocturna inicial: entre 30 y 50 fichas

Seleccionadas de forma determinista para cubrir libros nuevos, libros antiguos, modificaciones, diferentes géneros, títulos extensos, caracteres especiales, ausencia de portada, diferentes formatos y casos límite del catálogo.

El resto de fichas se valida mediante contratos estructurales rápidos.

Una precisión importante: playwright test --only-changed selecciona archivos de pruebas afectados; no descubre automáticamente qué ISBN ha cambiado. Para tu sistema necesitas un manifiesto de fichas nuevas y modificadas que alimente la selección de URLs.

Referencias: Playwright CI y sharding.

10. Supervisor automático y recuperación

Separaría el workflow nocturno de otro proceso ligero que comprueba su estado:

Texto sin formato
catalogue-nightly.yml
catalogue-recovery.yml
catalogue-audit-weekly.yml
ci-code.yml

El supervisor no debería lanzar otra carga si la anterior sigue ejecutándose.

Su lógica sería:

Python
Ejecutar
if active_run_exists():
    return "ALREADY_RUNNING"


if current_release_is_published():
    return "ALREADY_PUBLISHED"


if recoverable_checkpoint_exists():
    return resume_incomplete_stage()


if retry_budget_exhausted():
    return "NEEDS_REPAIR"


return start_new_batch()

GitHub CLI permite consultar las últimas ejecuciones:

Bash
gh run list \
  --workflow catalogue-nightly.yml \
  --limit 10 \
  --json databaseId,status,conclusion,createdAt

Y solicitar una ejecución manual:

Bash
gh workflow run catalogue-nightly.yml \
  --ref main

Documentación: gh run list y gh workflow run.

Si necesitas independencia del propio programador de GitHub, Cloudflare Cron puede actuar como supervisor externo. Eso no elimina la cola de ejecución de Actions, pero permite detectar que una carga no se ha iniciado o finalizado.

11. Pruebas de aceptación: cómo demostrar que se ha arreglado

No consideraría terminado el rediseño hasta superar estos escenarios provocados deliberadamente.

Checklist de aceptación
0/13
Ejecutar dos veces el mismo lote: idéntico catálogo final.
Introducir ISBN duplicados: no falla la carga ni aumenta incorrectamente el catálogo.
Introducir diez libros defectuosos: se guardan los restantes.
Procesar un lote sin cambios: termina correctamente.
Simular HTTP 429 y 503: reintentos limitados.
Interrumpir la extracción: continúa desde el checkpoint.
Interrumpir el build: no repite la extracción.
Fallar el despliegue: mantiene la versión anterior.
Fusionar una PR de código durante el ETL: no repite la CI de datos.
Solicitar tres ejecuciones simultáneas: no se pisan.
Detectar un fallo global: bloquea la publicación.
Publicar una actualización: navegación, búsqueda y fichas funcionan.
Reprocesar cuarentena: incorpora los registros ya reparados.
Copiar checklist

También conservaría un registro histórico de métricas para evaluar la estabilidad durante siete noches consecutivas.

Métrica

	

Objetivo inicial




Noches con ejecución satisfactoria

	

7 de 7




PR automáticas de datos

	

0




Duplicados publicados

	

0




Reintentos por ausencia de cambios

	

0




Pérdida de registros válidos por fallos individuales

	

0




Repeticiones de extracción por fallo de build

	

0




Tiempo de validación específica de contenido

	

5–15 min




Tiempo de construcción y publicación

	

15–40 min




Tiempo total activo

	

Menos de 60 min, como objetivo

Los tiempos son objetivos de rendimiento, todavía sin verificar sobre tu web.

12. Proyección del crecimiento

Existe un problema de capacidad que el rediseño del ETL hará más evidente: cuando vuelva a funcionar correctamente, el catálogo crecerá muy deprisa.

Simulador de crecimiento del catálogo
Base actual: 17.300 libros y 881 MB desplegados.
Libros diarios

900

Peso por libro

52 KB

Horizonte

30 días

Catálogo previsto
44.300
libros
Tamaño previsto
2.29 GB
Sin optimizaciones
Margen estimado hasta 1 GB
2.5 días
Modelo lineal en unidades decimales. No incluye borrados, compresión adicional ni cambios de arquitectura.

Con las cifras actuales, en 30 días tendrías aproximadamente 44.300 libros y 2,29 GB de contenido. En 90 días, unos 98.300 libros y 5,09 GB.

Por eso no invertiría tiempo en perfeccionar una arquitectura basada en almacenar todo el HTML en Git.

13. Recomendación final ordenada por impacto/esfuerzo

Este sería mi orden de implementación. Las estimaciones se solapan parcialmente con las alternativas anteriores; no representan 24 proyectos independientes.

Orden

	

Prioridad

	

Actuación

	

Horas

	

Impacto




1

	

P0

	

Corregir NO_CHANGES

	

0,5

	

Muy alto




2

	

P0

	

Corregir concurrencia y activar queue: max

	

0,5

	

Muy alto




3

	

P0

	

Deduplicación determinista por ISBN

	

2

	

Muy alto




4

	

P0

	

Reintentos exclusivamente transitorios

	

2

	

Muy alto




5

	

P0

	

Cuarentena individual y contratos globales

	

5

	

Muy alto




6

	

P0

	

Separar rama de datos de main

	

4

	

Muy alto




7

	

P0

	

Eliminar las PR nocturnas

	

3

	

Muy alto




8

	

P0

	

Repartir fichas HTML entre Workers

	

6

	

Muy alto




9

	

P1

	

Despliegue desde artefactos

	

5

	

Muy alto




10

	

P1

	

Checkpoints persistentes y supervisor

	

6

	

Alto




11

	

P1

	

Dividir CI de código y contenido

	

5

	

Alto




12

	

P1

	

Retirar HTML y Pagefind del versionado

	

4

	

Alto




13

	

P2

	

Copias persistentes en R2

	

5

	

Medio




14

	

P2

	

Migrar a SQLite si resulta necesario

	

8

	

Medio




15

	

P2

	

Incorporar Prefect o Dagster

	

12–24

	

Bajo actualmente

Distribución orientativa del esfuerzo

P0 · Estabilidad y capacidad

23 h

P1 · Recuperación y rendimiento

20 h

P2 · Evolución opcional

25–37 h

Arquitectura definitiva que elegiría

Componente

	

Tecnología




Orquestación

	

GitHub Actions




ETL

	

Python existente




Reintentos

	

Tenacity




Validación

	

Contratos propios + Pydantic




Catálogo

	

JSON fragmentado en rama independiente




Deduplicación

	

ISBN normalizado + hash




Cuarentena

	

JSONL persistente




Checkpoints

	

Manifiestos versionados




Construcción

	

Generadores Python existentes




Búsqueda

	

Pagefind




Transporte del build

	

Artefactos de Actions




Hosting principal

	

Cloudflare Workers fragmentados




Hosting secundario

	

GitHub Pages mientras resulte viable




Copias de recuperación

	

Git y, opcionalmente, R2




Coste adicional previsto

	

0 €, controlando el consumo

Conclusión: no necesitas introducir Airflow, montar un servidor de bases de datos ni reescribir todo el proyecto. Necesitas desacoplar el catálogo del código, incorporar validación individual y convertir la carga en un proceso recuperable.

Si una noche llegan 900 candidatos, 14 son defectuosos y el despliegue falla, el comportamiento correcto es conservar los 886 válidos, guardar los 14 defectuosos y repetir exclusivamente la publicación pendiente.

Ese es el cambio de arquitectura que evitaría otro mes sin incorporar libros.

Alcance de la verificación: he consultado fuentes públicas actuales y workflows reales. No he inspeccionado tus logs privados, medido los tiempos de tus scripts ni ejecutado las propuestas contra tu repositorio. Los umbrales de cuarentena, horarios, tamaños de muestra y estimaciones de esfuerzo son decisiones de diseño propuestas. No he publicado ni modificado ningún recurso externo.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High