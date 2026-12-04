ChatGPT dijo:
Auditoría del equipo automatizado de GitHub — diciembre de 2026

Mi conclusión: tienes demasiados supervisores generalistas, demasiadas ejecuciones de CI y ningún supervisor externo que garantice la continuidad del proceso nocturno.

Con 10–15 PR diarias y 34 workflows por PR, estás generando entre 340 y 510 ejecuciones diarias potenciales, sin contar las actualizaciones de las ramas, los reintentos y las tareas programadas.

No contrataría más «empleados» indiscriminadamente. Reorganizaría sus funciones y eliminaría duplicidades.

Workflows actuales por PR
34
Demasiadas comprobaciones independientes
Objetivo por PR
3–5
Con comprobaciones internas selectivas
Ejecuciones diarias potenciales
340–510
Objetivo de reducción de runs
85–91 %

La reducción es un objetivo de arquitectura calculado a partir de tus cifras, no una medición de rendimiento. Consolidar workflows solo ahorrará tiempo de cómputo si también reduces los jobs y las comprobaciones redundantes.

Investigación documental: 2 de diciembre de 2026. Distingo entre funcionalidades verificadas en documentación pública y comportamiento pendiente de probar en tu repositorio.

1. Qué haría con tus empleados actuales

Empleado

	

Decisión

	

Nueva función




Codex

	

Mantener

	

Programación y revisión de cambios complejos




CodeRabbit

	

Mantener como reserva

	

Segunda opinión bajo demanda




CodeQL

	

Mantener

	

Seguridad especializada




SonarCloud

	

Mantener

	

Calidad y regresiones del código




DeepSource

	

Prescindir inicialmente

	

Solapamiento con SonarCloud




Gemini Code Assist

	

Retirar

	

Inactivo según tu experiencia




Jules

	

Retirar del circuito crítico

	

No resuelve incidencias de forma autónoma en tu configuración




Autorreparación nocturna

	

Reforzar

	

Reparaciones controladas




Revisión diaria de código

	

Reducir frecuencia

	

Auditoría semanal o selectiva




Dependabot

	

Sustituir o reconfigurar

	

Dependencias agrupadas




ntfy

	

Mantener

	

Canal central de notificaciones




Agente programador

	

Mantener

	

Resolver excepciones, no perseguir bots

El error organizativo es utilizar varios revisores generalistas para detectar los mismos problemas. Cada empleado debería tener una responsabilidad diferenciada y un criterio claro para intervenir.

A. Revisores automáticos de PR

Hay una diferencia fundamental entre un revisor que intenta detectar errores mediante IA y uno que ejecuta comprobaciones reproducibles. Necesitas ambos, pero no cinco versiones del primero.

Tres candidatos que probaría

1. Sourcery — primera incorporación

GitHub App externa · 0 €/mes para repositorios públicos

Revisa automáticamente las PR y admite Python y otros lenguajes. No consume un runner propio de GitHub Actions para realizar la revisión.

Instalar desde Marketplace · Configuración · Precios

Riesgo: bajo. No he encontrado una garantía de latencia ni un cupo numérico público para tu caso.

2. Reviewdog — el revisor determinista

Código abierto · 0 € · Sin API de IA

Convierte los resultados de linters y herramientas de análisis en comentarios y anotaciones de PR. Permite concentrar varios controles existentes en un único proceso.

Repositorio · Versiones

Riesgo: bajo. Depende de la disponibilidad del runner, pero no de cuotas de modelos.

3. PR-Agent — revisor de IA bajo tu control

Código abierto · Software gratuito · Modelo de IA aparte

Puedes ejecutarlo como GitHub Action o como aplicación propia, configurando proveedor y criterios de revisión.

Repositorio · Instalación

Riesgo: medio. Añade mantenimiento y puede sufrir límites del proveedor del modelo. Coste cero condicionado al modelo elegido.

Sourcery sigue ofreciendo revisiones gratuitas para proyectos públicos. Reviewdog publicó la versión 0.21.2 el 19 de septiembre de 2026 y PR-Agent presenta actividad reciente en su repositorio y paquete de Python. 
Sourcery
+4

Característica

	

Sourcery

	

Reviewdog

	

PR-Agent




Revisión automática

	

Sí

	

Sí

	

Sí




Inteligencia artificial

	

Sí

	

No

	

Sí




Independiente de Actions

	

Sí

	

No, normalmente

	

Si lo alojas aparte




Cuota de IA

	

Sin confirmar

	

No tiene

	

Según proveedor




Revisión de PR de bots

	

Por probar

	

Configurable

	

Configurable




Mi prioridad

	

P0

	

P1

	

P2

Cómo probarlos en un día

Herramienta

	

Prueba de aceptación




Sourcery

	

Instalar y abrir cinco PR, incluyendo dos creadas por bots. Medir cobertura y latencia.




Reviewdog

	

Integrar Ruff y comprobar que señala un error introducido deliberadamente.




PR-Agent

	

Ejecutar tres revisiones con el mismo diff que Sourcery y comparar hallazgos útiles y coste.

No instalaría PR-Agent permanentemente si Sourcery funciona bien: tendrías otra vez dos empleados haciendo el mismo trabajo.

Automatiza también Codex, que ya tienes

OpenAI mantiene documentada la revisión automática de PR desde los ajustes de Codex.

Abre Configuración de Code Review.

Selecciona tu repositorio.

Activa la revisión automática.

Selecciona la opción que cubra todas las PR que te permita tu configuración.

Comprueba específicamente las PR abiertas por tus automatizaciones.

Fuente: documentación oficial de Codex y GitHub, consultada el 02/12/2026. 
ChatGPT Learn

CodeRabbit: automatizar la petición

La documentación de CodeRabbit de noviembre de 2026 confirma que los repositorios públicos con menos de diez estrellas tienen que solicitar las revisiones manualmente mediante comentario. 
kb.coderabbit.ai

Puedes automatizar la publicación del comentario integrándolo en el script que ya abre tus PR:

Bash
PR_URL=$(gh pr create \
  --title "$PR_TITLE" \
  --body "$PR_BODY")

gh pr comment "$PR_URL" \
  --body "@coderabbitai review"

Para Codex, si no funciona la revisión automática:

Bash
gh pr comment "$PR_URL" \
  --body "@codex review"

No obstante, que los servicios acepten estos comentarios cuando el autor es otro bot está sin verificar. Haz la prueba con la identidad concreta que utiliza tu generador. No añadiría otro workflow únicamente para publicar comentarios.

Fuente: FAQ oficial de CodeRabbit, noviembre de 2026.

Importante: las PR abiertas por tus bots

La documentación actual de GitHub indica que las PR creadas o actualizadas por workflows usando GITHUB_TOKEN pueden generar ejecuciones que requieren aprobación.

Para un sistema verdaderamente autónomo utilizaría una GitHub App propia para crear las PR y emitir los eventos correspondientes.

Herramienta oficial: actions/create-github-app-token.

YAML
- uses: actions/create-github-app-token@v3
  id: app-token
  with:
    client-id: ${{ vars.APP_CLIENT_ID }}
    private-key: ${{ secrets.APP_PRIVATE_KEY }}

- name: Crear PR
  env:
    GH_TOKEN: ${{ steps.app-token.outputs.token }}
  run: |
    gh pr create \
      --title "Actualización automática" \
      --body "Datos actualizados"

El token también debe utilizarse en las operaciones Git que actualizan la rama, cuando corresponda.

Fuentes: GITHUB_TOKEN y eventos de Actions, consultadas el 02/12/2026. 
GitHub Docs
+1

No existe evidencia de que un revisor de IA gratuito vaya a entregar siempre todas las revisiones. Por eso ninguna revisión externa de IA debería bloquear indefinidamente una fusión si las comprobaciones obligatorias han pasado.

B. Reducir la cola de GitHub Actions

GitHub Free permite 20 jobs simultáneos en runners estándar. Con tu arquitectura estás saturando esa capacidad continuamente. 
Documentación de GitHub

Tres soluciones principales

Solución

	

Coste

	

Riesgo

	

Prioridad




Consolidación, concurrencia y filtros

	

0 €

	

Bajo

	

P0




Skip Duplicate Actions y caché

	

0 €

	

Bajo-medio

	

P0




CircleCI como capacidad adicional

	

0 € dentro del cupo

	

Medio

	

P1

B1. Reorganizar los 34 workflows

Esta sería mi estructura objetivo:

Arquitectura de CI propuesta

Nueva PR o actualización

Clasificador de cambios

Código · Datos · Plantillas · Configuración

CI código

Pytest, Ruff, contratos

CI catálogo

JSON, ISBN, integridad

CI frontend

HTML, SEO, accesibilidad

Seguridad

CodeQL y controles selectivos

CI Gate

Resultado obligatorio para fusionar

Fuera del circuito de PR

Auditoría nocturna completa, enlaces externos, análisis profundo y mantenimiento.

Distribuiría las comprobaciones según el tipo de cambio:

Comprobación

	

PR código

	

PR datos

	

PR frontend

	

Nocturno/semanal




Pytest

	

Sí

	

Selectivo

	

Selectivo

	

Completo




Ruff

	

Sí

	

—

	

—

	

—




Validación de catálogo

	

Selectivo

	

Sí

	

—

	

Completa




CodeQL

	

Sí

	

—

	

Selectivo

	

Sí




SonarCloud

	

Sí

	

—

	

Sí

	

—




Accesibilidad

	

—

	

—

	

Sí

	

Muestreo




Lighthouse

	

—

	

—

	

Sí

	

Sí




Enlaces externos

	

—

	

Selectivo

	

—

	

Sí




SEO

	

Selectivo

	

Sí

	

Sí

	

Completo




Revisión IA

	

Sí

	

—

	

Sí

	

Selectiva

Una actualización de datos que incorpora nuevos libros no necesita una revisión de seguridad completa del generador ni una evaluación de todas las dependencias.

Configuración inmediata de concurrencia para CI de PR:

YAML
concurrency:
  group: ${{ github.workflow }}-pr-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true

Si el agente modifica una PR mientras se ejecutan sus pruebas, se cancela la versión antigua y se procesa la nueva.

Para la carga nocturna, que no debe interrumpirse:

YAML
concurrency:
  group: catalogue-nightly
  cancel-in-progress: false
  queue: max

La opción queue: max permite conservar múltiples ejecuciones pendientes. Sin ella, GitHub mantiene por defecto una sola ejecución pendiente por grupo. Está documentada actualmente y admite hasta 100 ejecuciones en cola por grupo. 
GitHub Docs
+1

Para los filtros de archivos:

dorny/paths-filter

Sintaxis oficial de workflows

YAML
- uses: dorny/paths-filter@v4
  id: changes
  with:
    filters: |
      python:
        - '**/*.py'
        - '**/requirements*.txt'
        - '**/pyproject.toml'
      data:
        - 'data/**'
      frontend:
        - '**/*.css'
        - '**/*.js'
        - 'templates/**'

- name: Python tests
  if: steps.changes.outputs.python == 'true'
  run: python -m pytest -q

Adaptaría estas rutas a tu árbol real. Para PR masivas de catálogo, preferiría clasificar mediante git diff local completo.

El workflow obligatorio debe ejecutarse siempre, aunque algunas comprobaciones internas se omitan. De lo contrario, los filtros a nivel de workflow pueden dejar un check obligatorio pendiente. 
GitHub
+1

Prueba en un día: consolidar cinco workflows pequeños y abrir una PR de datos, otra de código y otra de documentación. Verificar que cada una ejecuta exclusivamente las pruebas pertinentes.

B2. Eliminar ejecuciones duplicadas y aprovechar caché

Skip Duplicate Actions permite detectar ejecuciones equivalentes ya completadas. Su repositorio registra actividad de compilación en julio de 2026. 
GitHub

YAML
- uses: fkirc/skip-duplicate-actions@v5
  id: skip
  with:
    skip_after_successful_duplicate: 'true'
    concurrent_skipping: 'never'

- name: Ejecutar pruebas
  if: steps.skip.outputs.should_skip != 'true'
  run: python -m pytest -q

Complementaría esto con caché de dependencias:

YAML
- uses: actions/setup-python@v6
  with:
    python-version: '3.12'
    cache: 'pip'
    cache-dependency-path: '**/requirements*.txt'

Aplicaría la deduplicación a pruebas deterministas. No la usaría indiscriminadamente en comprobaciones de producción, consultas a APIs o auditorías programadas cuyo resultado puede cambiar sin cambios de código.

Prueba en un día: ejecutar el mismo árbol de código dos veces, después modificar un archivo relevante y verificar que las pruebas vuelven a ejecutarse.

Fuentes: Skip Duplicate Actions, Setup Python. La implementación concreta con tus workflows queda pendiente de prueba.

B3. Runners adicionales gratuitos

Servicio

	

Capacidad gratuita documentada

	

Qué trasladaría




CircleCI

	

400.000 créditos mensuales para proyectos Linux de código abierto

	

Pytest y compilaciones




Blacksmith

	

3.000 minutos mensuales equivalentes a 2 vCPU

	

Pruebas seleccionadas




Self-hosted GitHub Runner

	

Software gratuito

	

Procesos en un equipo propio disponible

CircleCI es mi primera alternativa externa. Tiene capacidad específica para proyectos públicos y no depende de la misma cola de runners de GitHub. 
CircleCI Docs
+3

Configuración inicial de .circleci/config.yml:

YAML
version: 2.1

jobs:
  test:
    docker:
      - image: cimg/python:3.12
    steps:
      - checkout
      - run: pip install -r requirements.txt
      - run: python -m pytest -q

workflows:
  test-code:
    jobs:
      - test

Conecta el repositorio en app.circleci.com, ejecuta las mismas pruebas en ambas plataformas y compara la latencia. Cuando CircleCI funcione correctamente, retira su equivalente de GitHub Actions.

Blacksmith lo reservaría para pruebas concretas. No trasladaría todo el sistema sin medir antes el consumo y confirmar la disponibilidad para tu cuenta personal.

¿Y una merge queue?

La cola de fusiones nativa de GitHub está disponible para repositorios públicos pertenecientes a organizaciones, no para tu modalidad actual de repositorio personal. 
GitHub Docs

Tienes dos alternativas:

Alternativa

	

Coste

	

Decisión




Crear una organización gratuita y transferir el repo

	

0 €

	

No lo haría todavía




Mergify

	

0 € según su oferta para código abierto

	

Probar tras optimizar CI

Mergify ofrece fusiones automáticas y merge queue en su servicio gratuito para proyectos de código abierto. 
Mergify
+1

Prueba: instalarlo, crear tres PR compatibles y comprobar que las fusiona en orden después de las comprobaciones obligatorias.

La cola de fusiones puede añadir validaciones sobre el estado combinado de varias PR. Por eso la instalaría después de reducir los workflows, no antes.

C. Vigilancia 24/7 de la carga nocturna y autorreparación

Este es el hueco más importante de todo tu equipo. Actualmente tienes un empleado que intenta reparar las incidencias, pero necesitas otro, independiente, que compruebe que el primero está trabajando y que el resultado llega a producción.

Tres soluciones

Servicio

	

Coste

	

Función

	

Riesgo




Healthchecks.io

	

0 €

	

Detectar cargas ausentes o fallidas

	

Bajo




Cloudflare Workers + Cron + KV

	

0 € dentro del cupo

	

Supervisor externo y reintentos

	

Medio




GitHub workflow_run + API

	

0 €

	

Diagnóstico y reparación automática

	

Bajo-medio

Las tres son complementarias.

C1. Healthchecks.io: contrataría este empleado hoy

Healthchecks.io

Monitor externo de tareas programadas. Detecta tanto una ejecución fallida como una que nunca llegó a comenzar. Su plan gratuito permite monitorizar 20 procesos.

Crear cuenta · Precios · Integración con GitHub

Healthchecks.io
+1

Crearía estos cinco monitores:

Monitor

	

Qué detecta




catalogue-start

	

La carga nocturna no comienza




catalogue-fetch

	

Falla la adquisición de datos




catalogue-validated

	

No se completa la validación




catalogue-merged

	

La PR no llega a main




catalogue-production

	

La actualización no llega a la web

No basta con que GitHub muestre un workflow verde. El último monitor debe confirmar que los datos nuevos están realmente publicados.

Ejemplo para incorporar al job existente, sin crear nuevos runners:

YAML
- name: Notificar inicio
  env:
    HC_URL: ${{ secrets.HC_CATALOGUE }}
  run: |
    curl -fsS --max-time 10 --retry 3 "$HC_URL/start"

# Pasos actuales de carga y validación

- name: Notificar éxito
  if: success()
  env:
    HC_URL: ${{ secrets.HC_CATALOGUE }}
  run: |
    curl -fsS --max-time 10 --retry 3 "$HC_URL"

- name: Notificar fallo
  if: failure()
  env:
    HC_URL: ${{ secrets.HC_CATALOGUE }}
  run: |
    curl -fsS --max-time 10 --retry 3 "$HC_URL/fail"

En un workflow con múltiples jobs, la notificación final debe depender de todos los jobs críticos.

Prueba en un día: simular tres situaciones: ejecución correcta, fallo deliberado y ausencia de señal. Debes recibir las alertas correspondientes aunque GitHub esté saturado.

C2. Cloudflare Worker: el jefe de operaciones

Utilizaría Cloudflare para que el supervisor no compita con los 34 workflows de GitHub.

Fuentes oficiales, consultadas el 02/12/2026:

Cloudflare Cron Triggers · Límites de Workers · Workers KV · API de ejecuciones de GitHub.

Cloudflare Worker

Comprobación cada 15 minutos
Consultar GitHub API y estado real del catálogo

Correcto

No intervenir

Fallo temporal

Un reintento

Fallo persistente

Issue y reparación
KV registra los incidentes y evita alertas y reintentos repetidos.

Configuración base de wrangler.toml:

toml
name = "catalogue-watchdog"
main = "src/index.js"
compatibility_date = "2026-12-02"

[triggers]
crons = ["*/15 * * * *"]

Esto supone 96 comprobaciones diarias externas, sin añadir 96 ejecuciones a Actions.

El Worker debería consultar:

HTTP
GET https://api.github.com/repos/OWNER/REPO/actions/workflows/WORKFLOW/runs?per_page=5

Cuando detecte un fallo recuperable, puede solicitar:

HTTP
POST https://api.github.com/repos/OWNER/REPO/actions/runs/RUN_ID/rerun-failed-jobs

Y cuando falte una ejecución completa, activar workflow_dispatch si corresponde.

La política de recuperación que implementaría:

Situación

	

Actuación automática




Workflow en cola

	

Esperar hasta superar el umbral




Error temporal de API

	

Reintentar una vez




Fallo de validación JSON

	

Abrir incidencia, no publicar




Fallo repetido de código

	

Activar agente reparador




PR bloqueada demasiado tiempo

	

Registrar motivo y alertar




Producción desactualizada

	

Alertar y comprobar despliegue




Incidente resuelto

	

Cerrar incidencia y notificar recuperación

El Worker debe guardar una clave como workflow:run_id:tipo_error en KV y no repetir la misma actuación. También debe comprobar que no existe otra carga activa antes de iniciar una nueva.

Prueba de aceptación: cancelar una ejecución de prueba, comprobar la detección externa y verificar que se activa exactamente un reintento.

Los componentes y endpoints están verificados documentalmente. El Worker específico requiere implementación y prueba con tu repositorio.

C3. Autorreparación mediante GitHub

Conservaría tu agente reparador actual, pero lo activaría únicamente cuando tenga una incidencia concreta que resolver.

Puedes utilizar las siguientes herramientas existentes:

Herramienta

	

Función




workflow_run

	

Detectar finalización




GitHub REST API

	

Obtener estado, logs y solicitar reintentos




create-issue-from-file

	

Registrar incidencias




create-pull-request

	

Publicar reparaciones

Para evitar diez issues por el mismo fallo, usaría un único issue abierto por proceso.

Ejemplo con GitHub CLI:

Bash
TITLE="[AUTO] Incidencia carga nocturna"

EXISTING=$(gh issue list \
  --state open \
  --label "auto-incident" \
  --json number,title \
  --jq ".[] | select(.title == \"$TITLE\") | .number" \
  | head -n 1)

if [ -n "$EXISTING" ]; then
  gh issue comment "$EXISTING" \
    --body "Nuevo fallo: $RUN_URL"
else
  gh issue create \
    --title "$TITLE" \
    --label "auto-incident" \
    --body "Ejecución fallida: $RUN_URL"
fi

Esto requiere crear previamente la etiqueta auto-incident, configurar GH_TOKEN y definir RUN_URL.

Para evitar duplicados por ejecuciones simultáneas, centralizaría esta operación en un único supervisor.

Prueba en un día: provocar dos fallos consecutivos, confirmar que solo existe un issue y comprobar que la reparación abre como máximo una PR.

El objetivo final es que ntfy te avise únicamente cuando el sistema no pueda resolver el problema por sí mismo.

D. Mantenimiento automático

Aquí buscaría reducir el número de PR generadas, no aumentar el número de automatizaciones.

Tres soluciones reales

Herramienta

	

Coste

	

Función

	

Riesgo




Mend Renovate

	

0 €

	

Gestión avanzada de dependencias

	

Bajo-medio




Dependabot agrupado

	

0 €

	

Actualizaciones nativas

	

Bajo




Actions/Stale + limpieza nativa

	

0 €

	

Eliminación de trabajo obsoleto

	

Bajo

D1. Renovate: mi elección para tu volumen de trabajo

Mend mantiene una versión alojada gratuita que permite agrupar actualizaciones, programarlas, limitar PR y automatizar fusiones. 
Renovate · GitHub
+2

Instalar Renovate · Repositorio · Documentación.

Propuesta de renovate.json:

JSON
{
  "extends": ["config:recommended"],
  "timezone": "Europe/Madrid",
  "schedule": ["before 6am on sunday"],
  "prConcurrentLimit": 2,
  "prHourlyLimit": 1,
  "dependencyDashboard": true,
  "rebaseWhen": "conflicted",
  "packageRules": [
    {
      "matchManagers": ["pip_requirements", "pep621"],
      "matchUpdateTypes": ["minor", "patch"],
      "groupName": "Python non-major"
    },
    {
      "matchManagers": ["github-actions"],
      "matchUpdateTypes": ["minor", "patch"],
      "groupName": "GitHub Actions non-major"
    },
    {
      "matchUpdateTypes": ["major"],
      "automerge": false
    },
    {
      "matchUpdateTypes": ["patch"],
      "automerge": true
    }
  ]
}

Renovate es especialmente útil porque dispone de un panel de dependencias en un issue y permite controlar con precisión los grupos de actualizaciones y la frecuencia de creación de PR.

Fuente: opciones oficiales, consultadas el 02/12/2026.

Prueba en un día: aprobar su PR inicial de configuración, solicitar una actualización desde Dependency Dashboard y confirmar que agrupa los paquetes según lo establecido.

Desactivaría las actualizaciones ordinarias de Dependabot cuando Renovate esté operativo. Mantendría las alertas de dependencias vulnerables y decidiría qué herramienta gestiona sus actualizaciones para evitar duplicidades.

D2. Dependabot agrupado: alternativa sin instalar nada

Dependabot ya permite agrupar incluso actualizaciones de diferentes ecosistemas en una sola PR. 
GitHub Docs

Si no quieres cambiarlo, puedes mejorar significativamente su configuración.

YAML
version: 2

updates:
  - package-ecosystem: pip
    directory: "/"
    schedule:
      interval: weekly
    open-pull-requests-limit: 2
    groups:
      python-minor-patch:
        patterns:
          - "*"
        update-types:
          - minor
          - patch

  - package-ecosystem: github-actions
    directory: "/"
    schedule:
      interval: weekly
    open-pull-requests-limit: 1
    groups:
      github-actions:
        patterns:
          - "*"

Referencia de configuración · Actualizaciones multiecosistema.

Capacidad

	

Dependabot

	

Renovate




Agrupar dependencias

	

Sí

	

Sí




Programar actualizaciones

	

Sí

	

Sí




Panel central de dependencias

	

Menos completo

	

Sí




Control fino de reglas

	

Medio

	

Alto




Instalación adicional

	

No

	

Sí




Fusiones automáticas configurables

	

Mediante GitHub u otra automatización

	

Integradas

Prueba en un día: modificar la configuración y solicitar una comprobación de actualizaciones desde Dependabot. Verificar que no genera una PR por cada paquete.

Me quedaría con Renovate por su mayor control, aunque Dependabot agrupado supone menos trabajo de migración.

D3. El empleado de limpieza

Activaría primero la opción nativa:

Settings → General → Pull Requests → Automatically delete head branches

Documentación oficial.

Después incorporaría actions/stale al mantenimiento semanal existente, exclusivamente para PR automáticas abandonadas.

YAML
- uses: actions/stale@v10
  with:
    days-before-issue-stale: -1
    days-before-pr-stale: 14
    days-before-pr-close: 7
    only-pr-labels: "automated"
    exempt-pr-labels: "keep,blocked,critical"
    stale-pr-message: "PR automática sin actividad."
    close-pr-message: "Cerrada por inactividad."
    delete-branch: true
    debug-only: true

La primera ejecución sería de simulación. Tras revisar los resultados, cambiaría debug-only a false.

Fuentes: repositorio y parámetros, versiones publicadas, consultados el 02/12/2026. 
GitHub
+1

No cerraría PR humanas ni issues pendientes simplemente porque lleven varios días sin actividad.

E. Qué empleado nuevo añadiría y cuál sobra

En una web de recomendaciones de libros, el valor de una automatización no se mide únicamente por cuántos errores de programación encuentra. También importa si consigue que las páginas se publiquen correctamente, sean indexables y reciban tráfico.

Los tres empleados especializados que más valor aportan

1. Auditor SEO conectado a Search Console

Coste: 0 € · Prioridad P0

Detecta problemas de indexación, canónicas incorrectas, páginas huérfanas, regresiones de tráfico y fichas que no aportan resultados.

Search Console API · URL Inspection API

Riesgo: bajo. Requiere desarrollar un auditor adaptado a tu catálogo.

2. Lychee

Coste: 0 € · Prioridad P1

Detecta enlaces rotos, recursos desaparecidos y problemas de navegación. Especialmente útil cuando el catálogo crece de forma automática.

Repositorio · GitHub Action

Riesgo: bajo. Algunos servidores externos pueden producir falsos positivos.

3. Lighthouse CI + axe-core

Coste: 0 € · Prioridad P1

Comprueba rendimiento, accesibilidad, SEO técnico y regresiones de las plantillas.

Lighthouse CI · axe-core

Riesgo: bajo. Debe trabajar sobre páginas representativas, no sobre todo el catálogo en cada PR.

Lighthouse CI publicó la versión 0.16.1 el 11 de noviembre de 2026. Lychee también registra ejecuciones recientes en noviembre de 2026. Ambos siguen activos. 
GitHub
+2

E1. Auditor SEO: mi elección como nuevo especialista

No añadiría otra plataforma de análisis generalista. Crearía un bot propio apoyado en Search Console y en tu generador Python.

Su trabajo diario sería comprobar:

Control

	

Actuación




URL del sitemap que devuelve 404

	

Issue automático




Canonical incorrecta

	

Bloquear publicación si es una regresión




Ficha huérfana

	

Identificar enlace interno necesario




ISBN duplicado

	

Validar ediciones y registros




Ficha sin datos esenciales

	

Excluir de publicación hasta completar




Schema Book/Person incorrecto

	

Proponer reparación




Descenso de impresiones

	

Identificar páginas afectadas




Páginas no indexadas

	

Clasificar y priorizar mejoras




Enlaces comerciales rotos

	

Registrar para sustitución

Utilizaría la API oficial de Google:

HTTP
POST https://www.googleapis.com/webmasters/v3/sites/{siteUrl}/searchAnalytics/query

Consulta de ejemplo:

JSON
{
  "startDate": "2026-11-01",
  "endDate": "2026-11-28",
  "dimensions": ["page"],
  "rowLimit": 25000
}

Y para inspeccionar URL concretas:

HTTP
POST https://searchconsole.googleapis.com/v1/urlInspection/index:inspect
JSON
{
  "inspectionUrl": "URL_DE_LA_FICHA",
  "siteUrl": "PROPIEDAD_VERIFICADA",
  "languageCode": "es-ES"
}

Fuentes: Search Analytics y URL Inspection, documentación consultada el 02/12/2026. 
Google for Developers
+1

Prueba en un día: analizar 100 fichas existentes, identificar problemas reales y generar un único informe priorizado.

Los datos de Search Console no son instantáneos. Para detectar errores inmediatamente después de publicar, usaría las comprobaciones HTTP y HTML propias.

E2. Lychee: inspector de enlaces

Lo integraría en la auditoría nocturna, no en las 15 PR diarias.

YAML
- uses: lycheeverse/lychee-action@v2
  with:
    args: >-
      --no-progress
      --max-concurrency 8
      --max-retries 2
      --timeout 20
      --cache
      './public/**/*.html'
    fail: false

public es una ruta de ejemplo que debes sustituir por el directorio real de salida.

Dividiría las comprobaciones entre enlaces internos, que sí pueden bloquear una publicación, y enlaces externos, que inicialmente deberían generar un informe.

Prueba en un día: introducir tres enlaces rotos y verificar su detección sin volver a comprobar miles de URL externas innecesariamente.

Un ejemplo de uso real es OpenTelemetry, que utiliza Lychee dentro de su proceso de validación. 
OpenTelemetry

E3. Lighthouse CI y axe-core

Seleccionaría entre 8 y 12 páginas representativas: portada, fichas de libro, autores, géneros, búsquedas, listados y páginas con diferentes plantillas.

Bash
npm install --save-dev \
  @lhci/cli \
  @axe-core/playwright \
  @playwright/test

Establecería presupuestos iniciales:

Métrica

	

Objetivo




Lighthouse SEO

	

≥ 95




Accesibilidad automatizada

	

≥ 95




Lighthouse Performance

	

≥ 90




CLS

	

≤ 0,1




Errores críticos de axe

	

0

Son objetivos propuestos, no resultados medidos de tu web. Primero obtendría una línea base y después bloquearía las regresiones.

Prueba en un día: analizar las plantillas principales, eliminar deliberadamente un atributo accesible y comprobar que el test detecta el problema.

¿Quién sobra?

DeepSource sería el primer candidato a salir. Ya tienes SonarCloud, CodeQL y revisores de IA. Mantener todos esos servicios solo está justificado si aportan hallazgos diferentes.

Antes de eliminarlo definitivamente, compararía durante diez PR:

Hallazgos válidos y exclusivos.

Hallazgos duplicados.

Falsos positivos.

Tiempo hasta recibir la revisión.

Incidencias importantes que otros revisores no detectaron.

Si DeepSource no aporta hallazgos exclusivos relevantes, fuera. Aplicaría el mismo criterio a CodeRabbit si Sourcery ofrece mejor cobertura y latencia.

6. Equipo definitivo que montaría

Codex — director técnico

Programación, arquitectura y resolución de excepciones

OPERACIONES

Cloudflare Watchdog

Supervisión continua y recuperación

Healthchecks.io

Vigilancia independiente

ntfy

Notificaciones

CALIDAD

Sourcery

Revisión automática

SonarCloud

Calidad del código

CodeQL

Seguridad

INFRAESTRUCTURA

GitHub Actions

CI consolidada

CircleCI

Capacidad adicional

Mergify

Fusiones automáticas, si aporta valor

PRODUCTO

Auditor SEO

Visibilidad y catálogo

Lychee

Integridad de enlaces

Lighthouse + axe

Rendimiento y accesibilidad

MANTENIMIENTO

Renovate + agente autorreparador

Dependencias agrupadas y solución de incidencias

Los servicios nuevos no tienen que convertirse en nuevos workflows independientes. Varios deben compartir un mismo proceso y otros funcionar completamente fuera de Actions.

7. Cuánto podrías ahorrar
Simulador de reducción de ejecuciones
PR diarias

12

Workflows nuevos por PR

4

Arquitectura actual (34)

408 runs/día

Nueva arquitectura

48 runs/día

Ejecuciones evitadas al mes
10.800
Reducción teórica
88.2 %
Estimación para 30 días y una ejecución por workflow y PR. No incluye reintentos, commits adicionales ni jobs internos.
8. Plan de implantación por prioridades
Lista de implantación
0 de 13

P0 — Inmediato

Inventariar los 34 workflows y detectar duplicidades
Activar concurrencia con cancelación en PR
Consolidar pruebas y separar PR de datos
Configurar Healthchecks.io
Instalar y probar Sourcery
Activar revisión automática de Codex

P1 — Segunda fase

Implementar supervisor externo en Cloudflare
Agrupar dependencias o migrar a Renovate
Activar eliminación automática de ramas
Crear auditor SEO conectado a Search Console
Probar CircleCI como capacidad adicional

P2 — Optimización posterior

Evaluar Mergify
Retirar revisores redundantes
Copiar plan de implantación
9. Qué objetivos exigiría al nuevo equipo

Indicador

	

Objetivo propuesto




Workflows por PR

	

3–5




Jobs ejecutados por PR de datos

	

1–3, según validaciones




Espera de CI

	

Menos de 2 minutos




CI ordinaria de PR

	

Menos de 5 minutos




Detección de incidencia nocturna

	

Menos de 15 minutos tras superar el plazo previsto




Reintentos automáticos

	

Máximo 1 por incidencia




Issues duplicados

	

0




PR de reparación simultáneas por incidencia

	

Máximo 1




Intervención humana

	

Solo incidencias no recuperables




Gasto mensual objetivo

	

0 €

Para medir el resultado antes y después de los cambios, exportaría las últimas ejecuciones con:

Bash
gh run list --limit 500 \
  --json databaseId,workflowName,event,status,conclusion,createdAt,startedAt,updatedAt,headSha \
  > ci-baseline.json

Así podrás comparar número de ejecuciones, tiempos de espera, duplicidades y frecuencia de fallos con datos reales.

10. Ranking final de incorporaciones

Healthchecks.io

10/10

Detecta fallos que hoy pueden pasar inadvertidos

Consolidación de CI

10/10

Ataca directamente el cuello de botella

Cloudflare Watchdog

9/10

Reduce la dependencia de supervisión humana

Sourcery

9/10

Revisión externa sin ocupar runners propios

Auditor SEO

9/10

Impacto directo sobre el producto y su visibilidad

Renovate

8/10

Menos PR de mantenimiento

CircleCI

7/10

Capacidad de ejecución independiente

Mergify

6/10

Reduce trabajo manual de fusiones

Reviewdog

6/10

Comentarios deterministas y reproducibles

PR-Agent

4/10

Interesante, pero añade otro revisor generalista
Puntuación propia de utilidad para tu arquitectura, no valoración comercial ni medición experimental.

Empezaría por Healthchecks.io, Sourcery y la reducción de los 34 workflows. Después incorporaría el supervisor de Cloudflare y el auditor SEO.

No contrataría tres revisores adicionales ni trasladaría toda la CI a otra plataforma. Primero eliminaría trabajo innecesario.

La investigación se ha realizado sobre documentación oficial, repositorios públicos y publicaciones recientes disponibles a 2 de diciembre de 2026. No he instalado herramientas ni ejecutado las configuraciones en tu repositorio. Quedan por verificar la cobertura de PR creadas por bots en Sourcery, los tiempos efectivos de revisión, la elegibilidad concreta de los servicios externos y la reducción real de la cola.

La arquitectura propuesta persigue que el agente programador vuelva a dedicarse a mejorar la web, en lugar de ejercer continuamente de administrador de sistemas.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High