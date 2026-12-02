ChatGPT dijo:
Ronda 5 — Testeo intensivo y fallos posibles del pipeline

La solución no consiste en ejecutar una carga nocturna simulada en cada PR. Consiste en construir un laboratorio de fallos determinista que reproduzca los puntos de ruptura del pipeline sin descargar 900 libros, regenerar 18.000 páginas ni desplegar nada.

Para tu arquitectura establecería tres niveles:

PR rápida: pruebas de contratos, inyección de fallos, recuperación y concurrencia. Objetivo: 6–9 minutos.

Pruebas de integración: simulación de APIs, Git, GitHub Actions y sistema de ficheros. Objetivo: 15–30 minutos, ejecutadas bajo demanda o en una programación independiente.

Pruebas de resistencia nocturnas: carga sintética grande, interrupciones reales, recuperación de checkpoints y validación del resultado completo.

Una condición importante: las pruebas de la PR deben utilizar fixtures pequeños y representativos, pero con los mismos scripts de producción. No conviene mantener una implementación simplificada del ETL exclusivamente para testearlo.

1. Fallos de APIs, respuestas HTTP y recursos externos

Casos: API caída, timeout, respuesta parcial, JSON corrupto, paginación incompleta y portadas 404.

Solución 1. pytest + Responses: inyección determinista
Mi primera elección

Repositorio: getsentry/responses.

Es una biblioteca específica para simular respuestas HTTP de requests. Permite inyectar excepciones, códigos HTTP, cuerpos JSON y respuestas dinámicas.

La versión 0.26.3 tiene una publicación fechada el 26 de agosto de 2026. 【turn839918search4】

Implementación en tu ETL:

Crear tests/chaos_fast/test_api_failures.py con estos escenarios:

Fallo

	

Respuesta simulada

	

Resultado esperado




API caída

	

ConnectionError

	

Reintento limitado




Timeout

	

Timeout

	

Reintento con backoff




HTTP 429

	

Rate limit

	

Respetar Retry-After




HTTP 500

	

Error servidor

	

Reintento limitado




JSON truncado

	

HTTP 200 + JSON incompleto

	

Rechazar respuesta




JSON corrupto

	

HTTP 200 + contenido inválido

	

No actualizar catálogo




Página incompleta

	

Falta cursor o página

	

No marcar carga completa




Portada 404

	

HTTP 404

	

Registrar portada ausente

Ejemplo:

Python
Ejecutar
import requests
import responses
import pytest


API_URL = "https://api.example.test/books"


@responses.activate
def test_api_corrupta_no_actualiza_catalogo():
    responses.get(
        API_URL,
        body='{"books": [{"isbn": "9780000000000"',
        status=200,
    )


    with pytest.raises(ValueError):
        fetch_and_validate(API_URL)


@responses.activate
def test_api_caida_no_contamina_catalogo():
    responses.get(
        API_URL,
        body=requests.ConnectionError("Connection refused"),
    )


    with pytest.raises(ProviderUnavailable):
        fetch_and_validate(API_URL)

La condición importante es comprobar que el catálogo anterior permanece intacto cuando una descarga falla.

Para las portadas, simularía también 404, 403, 429 y 500. La comprobación de imágenes debe contemplar que algunos servidores no responden correctamente a HEAD y requieren GET.

Coste: 3–4 horas.

Riesgo: bajo. La principal dependencia es que el cliente HTTP utilice requests; para otros clientes habrá que adaptar el mecanismo de interceptación.

Solución 2. VCR.py: grabar y reproducir APIs reales

Repositorio: kevin1024/vcrpy.

Documentación: VCR.py.

VCR.py graba interacciones HTTP en archivos YAML llamados cassettes. Después reproduce las respuestas sin conectarse a Internet.

Sus ventajas son especialmente relevantes aquí:

Reproducir respuestas auténticas de Todostuslibros.

Reproducir respuestas auténticas de Amazon Creators API.

Mantener fixtures representativos de distintas páginas y formatos.

Detectar cambios en la estructura de las respuestas.

Ejecutar pruebas sin depender de la disponibilidad de los proveedores.

La documentación confirma que permite pruebas deterministas y sin tráfico HTTP durante la reproducción. 【turn706805view3】

Organización propuesta:

Texto sin formato
tests/
  fixtures/
    api/
      todostuslibros/
        book_detail.yaml
        search_page_1.yaml
        search_page_2.yaml
      amazon/
        product_detail.yaml
        search_results.yaml
  chaos_fast/
    test_provider_contracts.py

Regla de integración: las grabaciones deben actualizarse deliberadamente. No se deben regenerar automáticamente durante una PR, porque entonces una modificación del proveedor podría cambiar el fixture y ocultar una regresión.

Coste: 2–3 horas.

Riesgo: medio. Las grabaciones antiguas no detectan por sí solas cambios recientes en los proveedores. Hay que mantener una pequeña prueba de actualización real.

Solución 3. WireMock + Toxiproxy: laboratorio de red

Repositorios:

WireMock.

Shopify Toxiproxy.

Documentación: WireMock: Simulating Faults.

Son complementarios:

WireMock simula respuestas HTTP, errores, demoras y comportamientos variables.

Toxiproxy simula problemas de transporte TCP, latencia, interrupciones y limitaciones de ancho de banda.

Toxiproxy permite modificar de forma determinista las conexiones y aplicar latencia y pérdida de paquetes. 【turn924557view6】 WireMock permite introducir respuestas HTTP defectuosas y retrasos controlados. 【turn319282search7】

Lo montaría mediante Docker Compose, con tres servicios:

Texto sin formato
pytest
  |
  +-- WireMock
  |     +-- API 200
  |     +-- API 429
  |     +-- API 500
  |     +-- JSON corrupto
  |     +-- respuesta lenta
  |
  +-- Toxiproxy
        +-- conexión cortada
        +-- latencia
        +-- ancho de banda limitado

Además, incorporaría una pequeña prueba de disponibilidad real, programada 15–30 minutos antes de la carga nocturna:

Una petición de prueba a cada proveedor.

Comprobación de estructura y campos obligatorios.

Comprobación de paginación.

Muestreo de 20–50 portadas existentes.

Informe independiente, sin modificar el catálogo.

Coste: 4–6 horas.

Riesgo: medio. Requiere Docker y añade complejidad operativa. No lo introduciría en todas las PR.

2. Fallos de integridad, contratos y normalización de datos

Casos: ISBN duplicado, campos nuevos, fechas futuras, títulos en mayúsculas y datos inconsistentes.

Aquí hay un problema importante: no basta con comprobar que el JSON se puede abrir. Hay que verificar que representa un catálogo coherente.

Solución 1. Pydantic + JSON Schema + Hypothesis

Repositorios:

Pydantic.

python-jsonschema.

Hypothesis.

Documentación: Hypothesis: Stateful Testing.

Esta sería mi elección para la capa principal de contratos.

Separaría dos modelos:

Modelo de entrada del proveedor: tolera campos nuevos, pero comprueba los campos esenciales.

Python
Ejecutar
class ProviderBook(BaseModel):
    model_config = ConfigDict(extra="allow")


    isbn: str
    title: str

Modelo interno del catálogo: exige que nuestros datos normalizados respeten el contrato.

Python
Ejecutar
class CatalogBook(BaseModel):
    model_config = ConfigDict(extra="forbid")


    isbn13: str
    title: str
    author: str

La diferencia es deliberada. Si Amazon añade un campo, no debería romper toda la importación. Si nuestro generador produce un campo inesperado, sí debemos detectar la desviación.

Pydantic documenta expresamente los comportamientos allow, ignore y forbid para campos adicionales. 【turn319282search12】

Hypothesis generaría datos para comprobar propiedades que no se cubren bien con ejemplos manuales.

Fallo

	

Propiedad que comprobar




ISBN repetido

	

Deduplicación determinista




ISBN con guiones

	

Normalización estable




ISBN inválido

	

Rechazo o cuarentena




Campo nuevo

	

Compatibilidad del adaptador




Fecha futura

	

Coherencia temporal




Texto en mayúsculas

	

Normalización sin perder acrónimos




Título vacío

	

Rechazo del registro




Autor vacío

	

Aplicación de la regla de negocio

Ejemplo:

Python
Ejecutar
@given(st.text())
def test_normalizacion_idempotente(text):
    first = normalize_text(text)
    second = normalize_text(first)


    assert first == second

Añadiría estas invariantes:

La normalización de ISBN debe ser idempotente.

La fusión de dos registros debe ser determinista.

Dos registros con el mismo ISBN normalizado no deben generar dos fichas.

La normalización de texto no debe destruir siglas como ISBN, NASA o API.

Un campo desconocido del proveedor no debe alterar el resultado normalizado.

Importante con las fechas: no rechazaría automáticamente una fecha de publicación futura. Un libro anunciado para 2027 puede ser perfectamente válido. Sí comprobaría que las fechas de captura y actualización no superen la fecha de ejecución, con una tolerancia explícita.

Mutation testing: incorporaría mutmut para comprobar si las pruebas detectan cambios deliberados en la normalización, deduplicación y validación.

Su versión 3.8.0 se publicó el 12 de septiembre de 2026. Permite limitar las mutaciones a módulos y funciones concretos. 【turn223714search0】【turn706805view1】

Ejemplo:

Bash
pip install hypothesis mutmut
pytest -q tests/etl_fast
mutmut run "nombre_del_modulo.nombre_de_funcion*"

No ejecutaría todos los mutantes en cada PR: reservaría esa ejecución para una tarea nocturna o semanal.

Coste: 4–6 horas.

Riesgo: bajo-medio. Requiere definir correctamente qué campos son obligatorios y cuáles admiten extensiones.

Solución 2. Pandera: contratos tabulares

Repositorio: unionai-oss/pandera.

Documentación: Pandera.

Es especialmente útil cuando los datos se convierten en DataFrames para procesarlos.

En tu caso, podría validar los registros una vez transformados a una estructura tabular.

Comprobaría:

ISBN no nulo.

ISBN normalizado y único.

Título no vacío.

Tipo de dato de páginas correcto.

Fechas con formato válido.

Valores de género pertenecientes al catálogo permitido.

Distribuciones anómalas de campos vacíos.

Ejemplo orientativo:

Python
Ejecutar
import pandera.pandas as pa


schema = pa.DataFrameSchema(
    {
        "isbn13": pa.Column(
            str,
            nullable=False,
            unique=True,
        ),
        "title": pa.Column(
            str,
            nullable=False,
        ),
    },
    strict=True,
)


validated = schema.validate(df, lazy=True)

Pandera admite validación diferida, que permite obtener varios errores en una misma ejecución, en lugar de detenerse ante el primero. 【turn656571search4】

Coste: 2–4 horas.

Riesgo: bajo-medio. No lo introduciría si el ETL trabaja exclusivamente con diccionarios y JSON y no necesita DataFrames. En ese caso, Pydantic es más directo.

Solución 3. Soda Core o Great Expectations: contratos de lote

Repositorios:

Soda Core.

Great Expectations.

Documentación:

Soda Core.

Great Expectations: Checkpoints.

Estas herramientas sirven para pasar de validar registros individuales a validar el comportamiento del conjunto.

Por ejemplo:

Control de lote

	

Condición




Libros importados

	

Dentro del intervalo esperado




ISBN duplicados

	

0




ISBN inválidos

	

0




Títulos vacíos

	

0




Portadas ausentes

	

Por debajo del umbral




Registros sin autor

	

Por debajo del umbral




Campos desconocidos

	

Registrados




Variación de categorías

	

Sin desviaciones inesperadas

Soda permite definir contratos y controles en YAML. Great Expectations utiliza Validation Definitions y Checkpoints para ejecutar validaciones agrupadas. 【turn839918search5】【turn249961view8】

Mi criterio: no instalaría las dos. Elegiría Soda si interesa declarar controles sencillos en YAML. Elegiría Great Expectations si quieres un sistema más completo de validaciones y resultados históricos.

Coste: 4–8 horas.

Riesgo: medio-alto. Es una capa adicional que puede resultar excesiva para un catálogo JSON de 48 MB. La incorporaría solo si las métricas globales empiezan a ser difíciles de mantener mediante contratos Python.

3. Fallos de Git, GitHub Actions y automatización

Casos: git push rechazado, conflicto de PR, cancelación del runner y errores de configuración de workflows.

Aquí conviene distinguir entre probar los scripts y probar el comportamiento de GitHub Actions. No son exactamente lo mismo.

Solución 1. act: ejecutar workflows localmente

Repositorio: nektos/act.

Instalación y documentación: act User Guide.

La versión 0.2.91 aparece en el historial del proyecto con fecha 28 de octubre de 2026. 【turn256972search3】

act utiliza Docker para ejecutar localmente los jobs definidos en .github/workflows/. Permite obtener resultados sin subir cambios a GitHub. 【turn249961view2】

En tu proyecto lo utilizaría para ejecutar individualmente:

Preparación de la carga.

Validación del JSON.

Generación de la PR de datos.

Recuperación de errores.

Pasos de publicación.

Ejemplo:

Bash
act pull_request \
  -W .github/workflows/reading-catalogue-sync.yml \
  -j etl-smoke \
  -e .github/act/etl-pr.json

Crearía un evento local pequeño, con un número reducido de libros y sin credenciales reales.

No intentaría ejecutar toda la CI de 40 comprobaciones con act en cada PR. Lo reservaría para modificaciones de workflows y pruebas locales específicas.

Coste: 2–4 horas.

Riesgo: medio. Docker y las diferencias entre el runner local y GitHub pueden producir resultados distintos. Tampoco reproduce íntegramente el plano de control de GitHub.

Solución 2. Repositorio Git bare + simulación de GitHub CLI

Esta es la prueba más útil para tus fallos de publicación.

No necesita ningún servicio externo.

Se crea un repositorio remoto temporal:

Bash
git init --bare remote.git
git clone remote.git worker_a
git clone remote.git worker_b

Después se preparan escenarios controlados:

Escenario A: push rechazado

Dos clones parten del mismo commit.

El primero modifica y publica un fichero.

El segundo intenta publicar una modificación incompatible.

El remoto rechaza el segundo push.

Se comprueba que el ETL recupera el estado remoto y no pierde datos.

Escenario B: conflicto de PR

Dos ramas modifican el mismo manifiesto.

Se intenta fusionarlas.

Git devuelve un conflicto.

Se comprueba que el proceso detecta el conflicto y no marca la carga como publicada.

Escenario C: GitHub devuelve 409

Si el código utiliza la API REST mediante Python, responses puede devolver un HTTP 409 simulado.

Si utiliza gh como subprocess, se puede crear un ejecutable falso llamado gh que devuelva respuestas controladas.

La prueba debe comprobar que:

Se reconoce el rechazo.

Se conserva el estado local.

No se ejecuta una fusión destructiva.

Se informa correctamente del motivo.

Se puede reanudar la operación.

Coste: 4–6 horas.

Riesgo: bajo. Reproduce Git de verdad y permite repetir los conflictos sin consumir minutos de Actions.

Solución 3. actionlint + zizmor: auditoría estática de workflows

Repositorios:

rhysd/actionlint.

zizmorcore/zizmor.

Son complementarios.

actionlint comprueba:

Sintaxis YAML de workflows.

Expresiones ${{ }}.

Entradas y salidas de acciones.

Dependencias needs.

Configuración de matrices.

Referencias a propiedades inexistentes.

Expresiones y comandos de ejecución.

【turn706805view6】

zizmor analiza configuraciones de GitHub Actions y detecta problemas en permisos, referencias y patrones de ejecución. 【turn706805view7】

Ejecución local:

Bash
actionlint

zizmor .github/workflows/

Lo añadiría a las pruebas rápidas de cualquier PR que modifique workflows.

Coste: 1–2 horas.

Riesgo: bajo. No simula fallos durante la ejecución; complementa las pruebas dinámicas.

4. Checkpoints, interrupciones y concurrencia

Casos: checkpoint corrupto, runner cancelado a mitad de ejecución y dos cargas simultáneas.

Esta clase es especialmente importante. Un ETL que se recupera después de una interrupción puede ser más peligroso que uno que falla limpiamente: puede producir registros duplicados, páginas incompletas o un manifiesto que anuncia datos que todavía no existen.

Solución 1. Escritura atómica + puntos de interrupción controlados

Es una solución de arquitectura que implementaría independientemente de las bibliotecas elegidas.

El patrón consiste en no sobrescribir nunca directamente el checkpoint válido.

En su lugar:

Escribir un checkpoint temporal.

Validar su estructura.

Calcular su SHA-256.

Ejecutar fsync.

Sustituir atómicamente el checkpoint anterior mediante os.replace.

Continuar la carga.

Ejemplo:

Python
Ejecutar
import json
import os
import hashlib
from pathlib import Path


def save_checkpoint(path, payload):
    path = Path(path)
    temporary = path.with_suffix(".tmp")


    data = json.dumps(
        payload,
        sort_keys=True,
    ).encode("utf-8")


    checksum = hashlib.sha256(data).hexdigest()


    envelope = {
        "schema_version": 1,
        "checksum": checksum,
        "payload": payload,
    }


    encoded = json.dumps(
        envelope,
        sort_keys=True,
    ).encode("utf-8")


    with open(temporary, "wb") as f:
        f.write(encoded)
        f.flush()
        os.fsync(f.fileno())


    os.replace(temporary, path)

El código es orientativo: añadiría también sincronización del directorio en sistemas POSIX y validación del checksum al recuperar el estado.

Para el checkpoint guardaría:

JSON
{
  "schema_version": 1,
  "run_id": "test-run-001",
  "last_processed_isbn": "9780000000000",
  "processed_count": 250,
  "source_page": 5,
  "completed": false
}

Prepararía puntos de interrupción después de cada operación importante:

Descarga.

Validación.

Normalización.

Escritura del JSON.

Generación HTML.

Actualización del índice.

Preparación del commit.

Publicación.

En cada punto mataría el proceso y lo volvería a ejecutar.

Qué debe cumplirse: el resultado recuperado debe ser equivalente al resultado de una ejecución completa sin interrupciones.

Probaría tres tipos de señal:

SIGINT.

SIGTERM.

SIGKILL.

GitHub documenta que la cancelación comienza con SIGINT, continúa con SIGTERM si el proceso no termina y finalmente puede matar el árbol de procesos. 【turn771876view0】

Coste: 3–5 horas.

Riesgo: bajo. Exige modificar el mecanismo de checkpoint si actualmente se escribe directamente sobre el fichero existente.

Solución 2. Hypothesis Stateful Testing: probar secuencias de ejecución

Repositorio: Hypothesis.

Documentación: Rule-Based Stateful Testing.

En vez de escribir diez pruebas independientes, se define una máquina de estados que genera secuencias de operaciones.

Por ejemplo:

Texto sin formato

INICIO
  |
  v
DESCARGAR
  |
  v
VALIDAR
  |
  v
GUARDAR REGISTROS
  |
  +----> INTERRUMPIR
  |         |
  |         v
  |       RECUPERAR
  |         |
  +---------+
  |
  v
ACTUALIZAR CHECKPOINT
  |
  v
FINALIZAR
  |
  v
COMPROBAR INVARIANTES


Definiría estas acciones:

Acción generada

	

Comportamiento




start_run

	

Iniciar carga




fetch_page

	

Descargar página




save_batch

	

Guardar registros




commit_checkpoint

	

Confirmar progreso




crash

	

Interrumpir proceso




corrupt_checkpoint

	

Alterar checkpoint




resume

	

Recuperar ejecución




replay_page

	

Repetir página




finish

	

Finalizar carga

Y estas invariantes:

Nunca se pierde un registro ya confirmado.

Nunca se publican registros no confirmados.

Repetir una página no duplica ISBN.

Recuperar dos veces produce el mismo resultado.

Un checkpoint corrupto nunca se interpreta como válido.

La carga final es independiente del orden de reanudaciones.

Hypothesis dispone de máquinas de estados que generan secuencias de acciones y buscan combinaciones que rompen las invariantes. 【turn656571search5】【turn118314view5】

Coste: 4–6 horas.

Riesgo: medio. Hay que diseñar un modelo de estados representativo, pero el resultado tiene mucho valor para descubrir errores difíciles de reproducir manualmente.

Solución 3. Pruebas de concurrencia + bloqueo de publicación

Aquí probaría dos ejecuciones simultáneas reales mediante subprocess.

No basta con comprobar que GitHub Actions tiene un concurrency configurado. También hay que comprobar que los scripts no pisan los mismos ficheros.

Propuesta:

Texto sin formato
Carga A ------------------+
                          |
                          +---- catálogo compartido
                          |
Carga B ------------------+

La prueba debe verificar que:

Ambas cargas pueden comenzar.

Solo una puede modificar el estado compartido.

No se sobrescriben checkpoints.

No se mezclan manifiestos.

La segunda ejecución recupera el estado correcto.

Solo existe una publicación final coherente.

Utilizaría un bloqueo de escritor mediante fcntl.flock en el runner Ubuntu, o un mecanismo equivalente si se necesita compatibilidad multiplataforma.

Para GitHub Actions, además, configuraría un grupo común para las operaciones que modifican el catálogo:

YAML
concurrency:
  group: catalogue-writer
  queue: max

La documentación actual de GitHub permite hasta 100 ejecuciones pendientes por grupo con queue: max. No se puede combinar con cancel-in-progress: true. 【turn924557view0】

Esto encaja mejor con una carga nocturna que no debe ser cancelada porque haya aparecido otra ejecución.

Separaría los grupos de concurrencia de los tests de PR y de las operaciones que realmente modifican el catálogo.

Coste: 2–4 horas.

Riesgo: bajo. La parte importante es utilizar el mismo mecanismo de bloqueo en todas las rutas que escriben el catálogo, no solamente en el workflow nocturno.

5. Disco lleno, límites de tamaño y explosión de ficheros

Casos: ENOSPC, fichero superior a 100 MB, exceso de ficheros por Worker y crecimiento del árbol generado.

Aquí aprovecharía las particularidades de tu infraestructura: tienes muchos ficheros pequeños y una parte importante del trabajo consiste en generar y publicar artefactos.

Solución 1. pyfakefs: simular un disco lleno

Repositorio: pytest-dev/pyfakefs.

Documentación: Setting the file system size.

Esta herramienta sustituye el sistema de ficheros de Python por uno simulado en memoria.

Tiene una funcionalidad especialmente útil: permite limitar el espacio disponible y provocar errores ENOSPC auténticos dentro de la simulación.

Ejemplo de su documentación:

Python
Ejecutar
import errno
import os


def test_disk_full(fs):
    fs.set_disk_usage(100)


    os.mkdir("/catalogue")


    with pytest.raises(OSError) as exc:
        with open("/catalogue/output.json", "w") as f:
            f.write("x" * 200)


    assert exc.value.errno == errno.ENOSPC

Aplicaría esta técnica a:

Escritura del catálogo.

Escritura de páginas HTML.

Escritura de índices.

Creación de checkpoints.

Generación de manifiestos.

Escritura de ficheros temporales.

La condición más importante: si se llena el disco durante una escritura, la versión anterior debe permanecer válida.

La documentación de pyfakefs incluye expresamente la simulación de espacio limitado y errores ENOSPC. 【turn924557view5】

Coste: 1–2 horas.

Riesgo: bajo. Es especialmente apropiado para tus scripts Python. Las bibliotecas que acceden al disco directamente mediante extensiones C necesitarían pruebas adicionales.

Solución 2. Control de ficheros de más de 100 MB

Repositorio: pre-commit-hooks.

Documentación: check-added-large-files.

GitHub aplica un límite de 100 MB por objeto individual y recomienda mantener los objetos por debajo de 1 MB. 【turn924557view3】

Yo establecería un umbral preventivo de 95 MiB, antes de llegar al límite.

Configuración:

YAML
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v6.0.0
    hooks:
      - id: check-added-large-files
        args:
          - --maxkb=97280
          - --enforce-all

Además, crearía un test Python para el límite de los ficheros generados:

Python
Ejecutar
MAX_FILE_BYTES = 95 * 1024 * 1024


def validate_file_size(path):
    size = path.stat().st_size


    if size > MAX_FILE_BYTES:
        raise ValueError(
            f"Fichero demasiado grande: {path} ({size} bytes)"
        )

Casos de prueba:

1 byte por debajo del umbral.

Exactamente el umbral.

1 byte por encima.

Fichero disperso creado con truncate.

Fichero generado durante una ejecución interrumpida.

El hook check-added-large-files permite controlar el tamaño y comprobar también todos los ficheros enumerados, no solamente los añadidos al staging. 【turn938554search0】

Coste: 1–2 horas.

Riesgo: bajo. Hay que complementar el hook con el control de los artefactos generados que no se añaden al commit.

Solución 3. git-sizer + presupuesto de artefactos

Repositorio: github/git-sizer.

Es una herramienta desarrollada para analizar las dimensiones de un repositorio Git:

Tamaño total.

Número de objetos.

Tamaño de los blobs.

Número de entradas de los árboles.

Tamaño máximo de un objeto.

Complejidad del historial.

【turn938554search1】

Instalación y ejecución:

Bash
git-sizer --verbose

git-sizer --json > git-size-report.json

Pero para tu caso añadiría un comprobador propio del manifiesto de despliegue.

No basta con controlar el tamaño del repositorio Git. También necesitas controlar el árbol final que se publica.

Establecería estos límites iniciales, según los presupuestos que has indicado:

Magnitud

	

Objetivo

	

Fallo




GitHub Pages

	

900 MB

	

Superar el presupuesto




Ficheros por Worker

	

10.000

	

Superar el objetivo




Ficheros por Worker

	

20.000

	

Superar el límite indicado




Objeto Git individual

	

95 MiB

	

Superar el umbral




Manifiesto de despliegue

	

100 % coherente

	

Ficheros ausentes

El límite de 900 MB para Pages sería un umbral preventivo que deja margen respecto a tu presupuesto de 1 GB, no una nueva cuota oficial.

Crearía una prueba sintética con:

10.000 ficheros pequeños.

10.001 ficheros.

Un manifiesto con un fragmento ausente.

Un fragmento declarado dos veces.

Un fragmento que apunta a otro Worker.

Un fichero por encima del umbral.

Una suma de tamaños superior al presupuesto.

El resultado debe ser un informe que identifique exactamente qué fragmento o Worker ha excedido su presupuesto.

Coste: 2–3 horas.

Riesgo: medio. El análisis de Git y el manifiesto deben mantenerse separados: el primero mide el repositorio y el segundo mide el despliegue real.

6. Cómo conseguir que todo corra en menos de 10 minutos por PR

Esta es la parte que determina si la propuesta será útil o terminará convirtiéndose en otra CI de una hora.

No metería todas las herramientas anteriores en cada PR. Distribuiría las pruebas según su coste y lo que realmente pueden detectar.

6.1. Estructura de directorios

Propongo esta organización:

Texto sin formato
tests/
  fixtures/
    api/
      todostuslibros/
      amazon/
    catalog/
      valid/
      invalid/
      edge_cases/

  etl_fast/
    test_ingestion.py
    test_normalization.py
    test_isbn.py
    test_dates.py
    test_catalog_contract.py

  chaos_fast/
    test_api_failures.py
    test_corrupt_json.py
    test_cover_errors.py
    test_checkpoint_recovery.py
    test_disk_full.py
    test_git_rejection.py
    test_concurrent_runs.py
    test_size_limits.py

  integration/
    test_wiremock.py
    test_toxiproxy.py
    test_act_workflows.py

  stateful/
    test_etl_state_machine.py

Los directorios etl_fast y chaos_fast constituyen la batería obligatoria de PR.

integration y stateful contienen pruebas más costosas.

6.2. Configuración de Hypothesis para CI

En tests/conftest.py:

Python
Ejecutar
import os
from datetime import timedelta


from hypothesis import settings


settings.register_profile(
    "ci",
    max_examples=20,
    derandomize=True,
    deadline=timedelta(milliseconds=1000),
)


settings.register_profile(
    "nightly",
    max_examples=200,
    derandomize=True,
    deadline=None,
)


settings.load_profile(
    os.environ.get("HYPOTHESIS_PROFILE", "ci")
)

La elección de 20 ejemplos para PR tiene una justificación razonable: un estudio empírico publicado en 2026 encontró que el 76 % de las mutaciones detectadas por los tests property-based evaluados aparecía dentro de los primeros 20 ejemplos. No es una garantía para tu ETL, pero sí un buen punto de partida para limitar el coste de ejecución. 【turn603158search0】

6.3. Workflow rápido propuesto

Crearía un workflow específico, independiente de la CI completa.

YAML

name: ETL Fast Chaos Tests

on:
  pull_request:
    paths:
      - "scripts/**"
      - "src/**"
      - "tests/etl_fast/**"
      - "tests/chaos_fast/**"
      - ".github/workflows/reading-catalogue-sync.yml"
      - "requirements-test.txt"
      - "pyproject.toml"

permissions:
  contents: read

jobs:
  fast-chaos:
    runs-on: ubuntu-latest
    timeout-minutes: 10

    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: requirements-test.txt

      - name: Install test dependencies
        run: |
          python -m pip install -r requirements-test.txt

      - name: Validate workflow syntax
        run: actionlint

      - name: Run ETL and chaos tests
        env:
          HYPOTHESIS_PROFILE: ci
          ETL_TEST_MODE: "1"
        run: |
          python -m pytest \
            tests/etl_fast \
            tests/chaos_fast \
            -q \
            --maxfail=1 \
            --timeout=45

      - name: Validate generated budgets
        run: |
          python scripts/check_catalogue_budgets.py


pytest-timeout debe estar incluido en requirements-test.txt.

También incluiría en etl_fast una comprobación completa de los 64 fragmentos JSON del catálogo actual. Son 48 MB según tu contexto: no tiene sentido regenerar las 18.431 fichas HTML para comprobar los contratos de los datos.

La generación HTML se prueba con un conjunto reducido de registros representativos.

6.4. Presupuesto temporal

Este sería mi objetivo inicial:

Fase

	

Tiempo objetivo




Instalación de dependencias con caché

	

1:30




Validación de los 64 JSON

	

1:00




Pruebas HTTP y APIs simuladas

	

1:30




Contratos y normalización

	

1:00




Hypothesis, 20 ejemplos

	

1:00




Checkpoints, interrupciones y ENOSPC

	

1:00




Git bare y concurrencia

	

1:00




actionlint y presupuestos

	

0:30




Margen de ejecución

	

1:00




Total objetivo

	

9:30

Son estimaciones de diseño, no mediciones realizadas en tu repositorio. Hay que cronometrar el primer prototipo y ajustar el paralelismo.

Qué no ejecutaría en cada PR

Herramienta

	

Frecuencia




Responses

	

Cada PR




Contratos Pydantic/JSON Schema

	

Cada PR




Pandera, si se incorpora

	

Cada PR




Hypothesis, 20 ejemplos

	

Cada PR




pyfakefs

	

Cada PR




Git bare

	

Cada PR




actionlint

	

Cada PR




zizmor

	

Cada PR que modifique workflows




act

	

Local y PR que modifique workflows




VCR.py

	

Cada PR




WireMock

	

Integración programada




Toxiproxy

	

Integración programada




Hypothesis Stateful, 200 ejemplos

	

Nocturno




mutmut

	

Nocturno o semanal




Gran carga sintética

	

Nocturno

La idea es evitar que el testeo preventivo reproduzca precisamente el problema que intentas solucionar: saturación de runners y ejecuciones innecesarias.

7. Matriz de cobertura: los 15 fallos que deben quedar controlados

Esta es la matriz que utilizaría para aceptar la nueva batería de pruebas.

Fallo solicitado

	

Prueba principal

	

Nivel




API caída

	

Responses

	

PR




Respuesta parcial

	

Responses + contrato de paginación

	

PR




JSON corrupto

	

Parser + fixture

	

PR




ISBN repetido

	

Hypothesis + contrato

	

PR




Campos nuevos

	

Pydantic

	

PR




Fechas futuras

	

Validador temporal

	

PR




Textos en mayúsculas

	

Normalizador + Hypothesis

	

PR




Portadas 404

	

Responses + canary

	

PR / nocturno




Git push rechazado

	

Git bare

	

PR




PR en conflicto

	

Git bare + simulación API 409

	

PR




Runner cancelado a mitad

	

Killpoints + recuperación

	

PR




Checkpoint corrupto

	

SHA-256 + recuperación

	

PR




Carrera entre dos cargas

	

Dos subprocess + bloqueo

	

PR




Disco lleno

	

pyfakefs

	

PR




Fichero superior a 100 MB

	

Guard de tamaño

	

PR

Añadiría dos pruebas complementarias que considero importantes:

Comprobar que una página HTML no se publica si su registro no está confirmado en el catálogo.

Comprobar que el manifiesto no declara completo un Worker cuando falta alguno de sus fragmentos.

8. Qué implementaría primero

Mi recomendación no es instalar todas las herramientas. Es construir primero las protecciones que evitan corrupción de datos y publicaciones incorrectas.

Orden recomendado de implementación

P0 — Inyección HTTP y contratos

Máxima prioridad

Responses + Pydantic + fixtures + validación de los 64 fragmentos.

Esfuerzo estimado: 5–7 horas. Impacto: evita que una API defectuosa contamine el catálogo.

P0 — Recuperación atómica

Checkpoint temporal, checksum, interrupciones SIGINT/SIGTERM/SIGKILL y reanudación.

Esfuerzo: 3–5 horas. Impacto: evita pérdidas y estados parcialmente publicados.

P0 — Disco y límites

pyfakefs, umbral de 95 MiB y comprobación del manifiesto de despliegue.

Esfuerzo: 2–3 horas. Impacto: evita fallos tardíos durante generación y publicación.

P1 — Git y conflictos

Git bare, push rechazado, conflicto real y simulación de respuestas 409.

Esfuerzo: 4–6 horas. Impacto: evita PR de datos rotas y publicaciones inconsistentes.

P1 — Concurrencia y pruebas de estados

Bloqueo de escritor, Hypothesis Stateful y grupo de concurrencia de Actions.

Esfuerzo: 4–6 horas. Impacto: evita carreras entre cargas y checkpoints.

P2 — Laboratorio avanzado

act, WireMock, Toxiproxy, Great Expectations o Soda y mutmut.

Esfuerzo: 4–8 horas adicionales. Impacto: amplía la cobertura y descubre regresiones menos habituales.

9. Mi selección tecnológica definitiva

Para no introducir dependencias innecesarias, me quedaría con este conjunto:

Función

	

Herramienta elegida




Tests generales

	

pytest




Fallos HTTP

	

Responses




Grabaciones reales

	

VCR.py




Contratos JSON

	

Pydantic + JSON Schema




Datos tabulares

	

Pandera, si procede




Pruebas generativas

	

Hypothesis




Mutaciones

	

mutmut




Sistema de ficheros

	

pyfakefs




Git local

	

Repositorio bare




Workflows locales

	

act




Análisis de workflows

	

actionlint + zizmor




Fallos de red

	

Toxiproxy




Simulación HTTP avanzada

	

WireMock




Calidad global del lote

	

Soda Core, si llega a ser necesario




Tamaño del repositorio

	

git-sizer

No instalaría inicialmente Great Expectations y Soda simultáneamente. Tampoco incorporaría WireMock y Toxiproxy a la CI rápida.

10. Verificación y límites de lo comprobado

He contrastado la documentación y los repositorios públicos disponibles a fecha de 2 de diciembre de 2026. Entre las versiones recientes comprobadas están Hypothesis 6.170.27 (30 de noviembre), act 0.2.91 (28 de octubre), Responses 0.26.3 (26 de agosto) y mutmut 3.8.0 (12 de septiembre). 【turn256972search7】【turn256972search3】【turn839918search4】【turn223714search0】

No he ejecutado estas pruebas contra tu repositorio ni he medido sus tiempos reales. Los ejemplos de integración son propuestas técnicas, no cambios verificados en producción.

Para verificar el resultado cuando se implemente:

Ejecutar localmente pytest tests/etl_fast tests/chaos_fast.

Medir con pytest --durations=20.

Ejecutar los workflows modificados mediante act.

Comprobar que cada fallo inyectado produce el resultado esperado.

Repetir diez veces las pruebas de concurrencia y recuperación.

Confirmar que ninguna ejecución fallida modifica el catálogo válido.

Conclusión: empezaría por Responses, Pydantic, Hypothesis, pyfakefs y escritura atómica. Son las cinco piezas que más protección aportan por hora de implementación. Después incorporaría Git bare y concurrencia.

El objetivo no es que el ETL nunca falle. Es que, cuando falle, no publique datos incompletos, no pierda el progreso confirmado y pueda reanudarse sin duplicar trabajo.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High