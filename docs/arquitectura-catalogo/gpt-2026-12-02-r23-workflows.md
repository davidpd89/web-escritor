ChatGPT dijo:
1. Inventario de workflows de pull_request
Ficheros YAML en main
102
Frente a los 76 estimados
Workflows con trigger de PR
77
No todos se ejecutan en cada PR
Checks obligatorios
6
Jobs actuales por PR (dato facilitado)
~34

Fuente: Directorio real de workflows de main, consultado mediante GitHub el 02/12/2026. Se han recuperado los 102 ficheros YAML individualmente.

1.1. Checks obligatorios

Fichero

	

Jobs en PR

	

Qué valida

	

Duplicado con

	

Decisión

	

Motivo




required-merge-gate.yml

	

2

	

Contratos universales, publicación, congelación

	

tool-tests, content-index-check, public-artifact-contract

	

Mantener

	

Es la puerta contractual central de todo el repositorio.




public-artifact-contract.yml

	

1

	

Construcción y límites del artefacto

	

required-merge-gate

	

Mantener inicialmente

	

Obligatorio y referenciado expresamente por el publicador automático nocturno.




sitewide-reflow-qa.yml

	

10

	

Reflow, tamaños, accesibilidad visual

	

QA visuales específicos

	

Mantener, matriz dinámica

	

Ocho shards resultan excesivos para contenido generado sin cambios estructurales.




pa11y-baseline.yml

	

5

	

Accesibilidad WCAG

	

tools-structure-browser-qa, parcialmente

	

Mantener, matriz dinámica

	

Tres shards reservan runners innecesariamente durante la vía rápida.




lighthouse-ci.yml

	

1

	

Rendimiento y presupuestos Lighthouse

	

Lighthouse de secciones específicas

	

Mantener

	

Ya incorpora una vía rápida para contenido generado.




visual-regression-qa.yml

	

1

	

Comparación de capturas

	

sitewide-reflow, parcialmente

	

Mantener, optimizar

	

Debe distinguir cambios de plantilla frente a fichas generadas.

Estos seis workflows representan 20 jobs potencialmente ejecutados por PR, antes de contar las comprobaciones opcionales. No cuento el job de captura manual de baselines de visual-regression-qa.yml.

1.2. Workflows generales, contratos y calidad

En las tablas, todos los nombres de fichero corresponden al directorio anterior y a la rama main. «Duplicado parcial» significa que comparten comprobaciones, no que pueda eliminarse toda su cobertura.

Fichero

	

Jobs

	

Qué valida

	

Duplicado con

	

Decisión

	

Motivo




tool-tests.yml

	

2

	

Todos los tests Python y Node

	

required-merge-gate

	

Fusionar cobertura con gate

	

Las mismas suites ya están en la puerta obligatoria.




content-index-check.yml

	

1

	

Índices, sitemap, RSS, Pagefind, catálogo

	

required-merge-gate, parcialmente

	

Mantener y depurar

	

Conserva verificaciones específicas que la puerta no ejecuta expresamente.




broken-links.yml

	

1

	

Enlaces internos y externos

	

Parcial con content-index-check

	

Mantener, alcance incremental

	

Los enlaces nuevos pueden romperse aunque la plantilla permanezca intacta.




codeql.yml

	

3

	

Python, JavaScript, Actions

	

—

	

Mantener en PR

	

Ya filtra por código y tiene ejecución semanal.




higiene-repo.yml

	

3

	

Actionlint, Zizmor, Gitleaks, OSV

	

—

	

Mantener en PR

	

Sus comprobaciones específicas no equivalen a los contratos funcionales.




performance-budget-qa.yml

	

1

	

Presupuestos deterministas

	

required-merge-gate

	

Fusionar con gate

	

El mismo comprobador ya se ejecuta en cada puerta.




third-party-integrations-qa.yml

	

1

	

Contratos de integraciones

	

required-merge-gate

	

Fusionar con gate

	

Duplica el comprobador y los tests universales existentes.




release-readiness-pre-main.yml

	

1

	

Evidencia previa a publicación

	

required-merge-gate

	

Pasar a manual

	

La puerta genera la evidencia consolidada en cada PR.




editorial-facts-check.yml

	

1

	

Hechos editoriales y estado de lanzamiento

	

required-merge-gate, parcial

	

Mantener en PR

	

Comprueba estados editoriales específicos además de los datos proyectados.




ortografia.yml

	

1

	

Ortografía española

	

—

	

Mantener filtros actuales

	

Ya excluye las principales familias de páginas generadas masivamente.




small-ui-audit.yml

	

1

	

Contratos estáticos de interfaz

	

Reflow, parcial

	

Pasar a schedule

	

Es consultivo y ya tiene cobertura nocturna independiente.




image-format-ladder-qa.yml

	

1

	

Formatos y escalera de imágenes

	

Tests universales, parcial

	

Mantener en PR

	

Incluye pruebas de navegador específicas para los formatos.




public-time-semantics-qa.yml

	

1

	

Semántica temporal pública

	

—

	

Mantener filtros actuales

	

Ya excluye contenido generado mediante la política compartida.




runtime-scoping-qa.yml

	

1

	

Aislamiento del runtime

	

Tests universales, parcial

	

Mantener, retirar push sobrante

	

Conserva comprobaciones de navegador y evita una rama especial obsoleta.




design-evidence-hardening.yml

	

1

	

Evidencia heredada de diseño

	

identity-public-browser-qa, parcial

	

Mantener en PR

	

No está demostrada equivalencia completa entre ambas auditorías visuales.

1.3. Workflows del catálogo, navegación e ingesta

Fichero

	

Jobs

	

Qué valida

	

Duplicado con

	

Decisión

	

Motivo




recommendations-browser-qa.yml

	

1

	

Catálogo, filtros, búsqueda, comercio, Lighthouse

	

Gate y QA específicos, parcial

	

Mantener, vía rápida

	

Ejecuta demasiadas pruebas de interacción para cada carga de datos.




reading-intake-qa.yml

	

1 + N

	

Tests offline de ingesta

	

required-merge-gate, parcial

	

Mantener en PR de código

	

Matriz dinámica de módulos especializados; no eliminar sin medir.




reading-general-catalogue-ux-qa.yml

	

1

	

UX y moderación de reseñas

	

required-merge-gate, parcial

	

Fusionar cobertura estática

	

Los contratos unitarios ya pertenecen a la batería universal.




reading-failure-resilience.yml

	

1

	

Fallos controlados del catálogo

	

recommendations-browser-qa

	

Fusionar con recomendaciones

	

Comparte cobertura de resiliencia ante fallos de scripts.




reading-pinterest-rss-qa.yml

	

1

	

RSS de Pinterest

	

Tests universales, parcial

	

Mantener en PR

	

Comprueba generación reproducible además de los tests unitarios.




reading-telegram-preview.yml

	

1

	

Previsualización de Telegram

	

reading-intake-qa, parcial

	

Pasar a manual o schedule

	

Las vistas previas no necesitan ejecutarse en cambios ajenos.




research-editoriales-offline.yml

	

1

	

Investigación editorial offline

	

required-merge-gate, parcial

	

Restringir PR a código pertinente

	

Su filtro data/reading*.json incluye numerosas cargas nocturnas.




navigation-roundtrip-audit.yml

	

1

	

Historial y navegación del catálogo

	

recommendations-browser-qa, parcial

	

Pasar a schedule

	

Es consultivo y ya dispone de programación nocturna.




navigation-menus-qa.yml

	

1

	

Menús multidispositivo

	

Reflow y navegación, parcial

	

Mantener filtros más precisos

	

El registro generado no debería lanzar toda la batería.




explore-territories-qa.yml

	

1

	

Navegación territorial

	

content-index-check, parcial

	

Mantener en PR

	

Conserva pruebas específicas de navegación mediante navegador.




global-discoverability-closure-qa.yml

	

2

	

Descubrimiento, grafo y navegación

	

content-index-check, parcial

	

Mantener con dependencia entre jobs

	

Debe superar los contratos baratos antes de iniciar navegador.




findability-browser-qa.yml

	

1

	

Descubrimiento y Lighthouse específico

	

global-discoverability, parcial

	

Fusionar si coinciden fixtures

	

Evita instalar navegadores dos veces para superficies relacionadas.




section-context-parity-qa.yml

	

4

	

Paridad contextual de secciones

	

Reflow, parcial

	

Mantener, revisar matriz

	

Cuatro shards deben justificarse con tiempos reales de ejecución.




assistant-hardening-qa.yml

	

2

	

Asistente, seguridad, Pagefind y navegación

	

Gate y tool-tests, parcial

	

Mantener con needs

	

Los contratos deben terminar antes del navegador costoso.




assistant-copy-qa.yml

	

1

	

Textos e interfaz del asistente

	

assistant-hardening, parcial

	

Fusionar con assistant-hardening

	

Ambos preparan un entorno de navegador para el asistente.




atlas-contract.yml

	

1

	

Esquemas y contratos Atlas

	

required-merge-gate, parcial

	

Mantener en PR

	

Es barato y sus rutas ya están acotadas.




atlas-catalogue-qa.yml

	

1

	

Catálogo Atlas en navegador

	

—

	

Mantener en PR

	

Comprueba una superficie diferenciada del catálogo general de libros.

1.4. QA visual, secciones y herramientas

Fichero

	

Jobs

	

Qué valida

	

Duplicado con

	

Decisión

	

Motivo




a11y-regressions-browser-qa.yml

	

1

	

Contraste, impresión, formularios

	

Pa11y, parcial

	

Mantener en PR

	

Comprueba regresiones que Pa11y no reproduce por sí solo.




autor-browser-qa.yml

	

1

	

Diseño de autor

	

identity-public-browser-qa

	

Fusionar con identity-public

	

Ejecuta el mismo script de identidad pública del navegador.




eventos-browser-qa.yml

	

1

	

Diseño de eventos

	

identity-public-browser-qa

	

Fusionar con identity-public

	

Repite la comprobación común de identidad antes del diseño.




prensa-browser-qa.yml

	

1

	

Diseño de prensa

	

identity-public-browser-qa

	

Fusionar con identity-public

	

Repite el mismo script común de identidad pública.




premios-browser-qa.yml

	

1

	

Premios y evidencias

	

identity-public-browser-qa

	

Fusionar con identity-public

	

Repite identidad pública y evidencias de premios ya comprobadas.




identity-public-browser-qa.yml

	

1

	

Identidad, premios y Lighthouse

	

Los cuatro anteriores

	

Mantener como consolidado

	

Centraliza preparación del navegador y comprobaciones comunes de identidad.




ferias-browser-qa.yml

	

1

	

Diseño de ferias

	

ferias-archive-parity-qa, parcial

	

Fusionar con ferias-archive

	

Comparte superficie y puede reutilizar la misma preparación.




ferias-archive-parity-qa.yml

	

2

	

Archivo, paridad y Lighthouse

	

ferias-browser-qa, parcial

	

Mantener como consolidado

	

Conserva las comprobaciones específicas del archivo y su rendimiento.




convocatorias-browser-qa.yml

	

1

	

Convocatorias y recursos profesionales

	

pro-resources-qa

	

Fusionar con pro-resources

	

Ejecuta también el comprobador común de recursos profesionales.




editoriales-browser-qa.yml

	

1

	

Diseño de editoriales

	

pro-resources-qa, parcial

	

Fusionar con pro-resources

	

Puede compartir navegador y servidor de los recursos profesionales.




metodologia-editorial-browser-qa.yml

	

1

	

Metodología editorial

	

pro-resources-qa, parcial

	

Mantener inicialmente

	

Tiene comprobaciones visuales específicas y rutas relativamente acotadas.




pro-resources-qa.yml

	

2

	

Editoriales, convocatorias y Lighthouse

	

QA anteriores

	

Mantener como consolidado

	

Reúne recursos profesionales pero debe separar su contexto Lighthouse.




cuaderno-browser-qa.yml

	

1

	

Artículos y diseño del Cuaderno

	

cuaderno-topics-browser-qa, parcial

	

Mantener, corregir push

	

Un mismo commit puede disparar push y pull_request.




cuaderno-topics-browser-qa.yml

	

1

	

Colecciones temáticas

	

cuaderno-browser-qa, parcial

	

Mantener, corregir push

	

Los dos triggers ejecutan comprobaciones repetidas sobre ramas abiertas.




content-parity-manecillas.yml

	

1

	

Paridad editorial y fragmentos

	

manecillas-fragments-nav-qa

	

Mantener como consolidado

	

Ya contiene los dos scripts específicos de navegación.




manecillas-fragments-nav-qa.yml

	

1

	

Fragmentos y hashes

	

content-parity-manecillas

	

Fusionar y borrar duplicado

	

Ejecuta dos scripts presentes en el workflow de paridad.




manecillas-buy-cta-qa.yml

	

1

	

CTA de compra

	

—

	

Mantener en PR

	

Es una comprobación comercial específica con rutas acotadas.




manecillas-funnel-qa.yml

	

1

	

Embudo de compra

	

buy-cta, parcial

	

Fusionar con buy-cta

	

Agrupa comprobaciones comerciales sin duplicar la instalación del navegador.




samuel-ecosystem-browser-qa.yml

	

1

	

Ecosistema de Samuel y Noveris

	

Reflow, parcial

	

Mantener en PR

	

Tiene contratos propios además de comprobaciones visuales compartidas.




home-editorial-fallback-qa.yml

	

1

	

Recuperación de portada

	

—

	

Mantener en PR

	

Verifica un comportamiento de recuperación específico de portada.




home-map-interaction-qa.yml

	

1

	

Interacciones del mapa

	

—

	

Mantener en PR

	

Su alcance estrecho evita afectar a cargas nocturnas.




tools-browser-qa.yml

	

1

	

Herramientas, manuscrito y lector

	

tool-tests, parcial

	

Mantener en PR

	

Los tests unitarios no sustituyen las comprobaciones de navegador.




tools-events-memory-browser-qa.yml

	

1

	

Herramientas de eventos y memoria

	

required-merge-gate, parcial

	

Mantener QA de navegador

	

Puede eliminar pruebas unitarias duplicadas sin perder comportamiento visual.




tools-publishing-browser-qa.yml

	

1

	

Herramientas de publicación

	

—

	

Mantener en PR

	

Comprueba metadatos, navegador y contenido de archivos ZIP.




tools-structure-browser-qa.yml

	

1

	

Personajes, nombres y POV

	

Pa11y, parcial

	

Mantener en PR

	

Conserva contratos de interacción específicos de herramientas estructurales.

1.5. Integraciones, producción y auditorías transversales

Fichero

	

Jobs en PR

	

Qué valida

	

Duplicado con

	

Decisión

	

Motivo




analytics-hostname-allowlist-qa.yml

	

1

	

Dominios permitidos de analítica

	

—

	

Mantener en PR

	

Tiene cobertura especializada y un filtro de rutas preciso.




analytics-taxonomy-qa.yml

	

1

	

Taxonomía de analítica

	

—

	

Restringir a archivos pertinentes

	

Un cambio documental no debería arrancar Chromium y analítica.




consent-banner-visual-viewport-qa.yml

	

1

	

Posición y foco del consentimiento

	

Reflow, parcial

	

Mantener en PR

	

Comprueba comportamiento específico del banner bajo distintos tamaños.




csp-public-shell-qa.yml

	

1

	

CSP del shell

	

Gate, parcial

	

Restringir a archivos pertinentes

	

El filtro negativo actual permite demasiados cambios documentales.




cross-engine-smoke.yml

	

1

	

Compatibilidad entre navegadores

	

postdeploy-deep-audit, parcial

	

Mantener filtros actuales

	

Ya tiene exclusiones para contenido generado y auditoría nocturna.




newsletter-consent-qa.yml

	

1

	

Newsletter y consentimiento

	

privacy-legal-browser-qa, parcial

	

Fusionar pruebas comunes

	

Ambos ejecutan el contrato de cliente de newsletter.




privacy-legal-browser-qa.yml

	

1

	

Privacidad y formularios

	

newsletter-consent, parcial

	

Mantener QA específico

	

Tiene validaciones propias que no cubre el contrato común.




machine-authority-check.yml

	

1

	

Descubrimiento para IA

	

content-index-check, parcial

	

Mantener en PR

	

Incluye benchmarks y pruebas específicas de autoridad semántica.




pwa-offline-qa.yml

	

1

	

Caché y funcionamiento offline

	

live-production-pwa, parcial

	

Mantener en PR

	

Prueba el cambio local antes de comprobar producción.




production-smoke-monitor.yml

	

1

	

Smoke de producción

	

postdeploy-deep-audit, parcial

	

Pasar a schedule

	

Una auditoría de producción no evalúa directamente el candidato.




live-compression-origin-audit.yml

	

1

	

Compresión del servidor real

	

Auditorías postdeploy, parcial

	

Pasar a schedule

	

La compresión de producción debe medirse después del despliegue.




live-security-headers-audit.yml

	

1

	

Cabeceras de producción

	

Auditorías postdeploy, parcial

	

Pasar a schedule

	

Las cabeceras públicas no cambian antes de desplegar.




sitewide-console-errors-qa.yml

	

1

	

Errores de consola

	

Auditorías de navegador, parcial

	

Mantener filtros actuales

	

Ya excluye contenido generado mediante la política compartida.




postdeploy-deep-audit.yml

	

2 de 7

	

Regresión estática y foco local

	

Gate y auditorías específicas

	

Separar PR de producción

	

Evita mezclar comprobaciones locales con auditorías de producción desplegada.

Hallazgo importante: el repositorio ya ha incorporado bastantes optimizaciones. No tiene sentido volver a recomendar caché de Playwright o cancelación de ejecuciones antiguas indiscriminadamente: la mayoría de los workflows ya las utilizan.

El problema dominante está ahora en la duplicación de contratos y en reservar runners completos para comprobaciones que después deciden saltarse casi todo su trabajo.

2. Los cinco cambios de mayor ahorro

He contrastado los YAML con ejecuciones reales. La PR de datos #1699, del 1 de diciembre de 2026, ofrece una referencia especialmente útil:

Workflow

	

Minutos de runner medidos




Tool engine tests

	

83,55




Reading intake offline

	

74,50




Required merge gate

	

60,60




Sitewide Reflow

	

45,20




Recommendations browser

	

28,85




Content indexes

	

22,17




Pa11y

	

8,20

Consumo de los principales workflows de la PR #1699

Tool engine tests

83.55 min

Reading intake

74.50 min

Required merge gate

60.60 min

Reflow

45.20 min

Recommendations

28.85 min

Content indexes

22.17 min

Pa11y

8.20 min

Duración acumulada de jobs, no tiempo de espera en cola.

En esa PR he contabilizado 45 jobs ejecutados y aproximadamente 400 minutos de runner, incluyendo los dos workflows lanzados mediante workflow_dispatch.

Es una ejecución más costosa que el rango habitual que indicas. Confirma que el margen de mejora es considerable.

Los siguientes diffs se han generado contra el contenido real recuperado de main. No los he aplicado ni ejecutado en GitHub.

P0 — Cambio 1. Matriz dinámica de Reflow

Fichero: sitewide-reflow-qa.yml.

Situación actual:

Código: ocho shards.

Contenido generado: ocho shards.

Documentación: ocho shards, aunque posteriormente se omita la auditoría.

Más un job de rotación y otro agregador.

El repositorio ya dispone del clasificador ci_content_lane.py, que limita el contenido generado a una muestra de hasta 60 páginas más tres índices.

También he comprobado que sitewide-reflow-browser.mjs:399-430 admite un número variable de shards mediante SHARD_TOTAL.

Propongo reutilizar el clasificador existente y decidir la matriz antes de reservar los runners.

Crear primero .github/actions/ci-shards/action.yml:

YAML
name: Plan CI shards
description: Select runner count from the trusted content lane

inputs:
  full-shards:
    description: Number of shards for a full audit
    required: true
  content-shards:
    description: Number of shards for generated content
    required: true
  head-sha:
    description: Commit to classify
    required: true

outputs:
  lane:
    description: Selected audit lane
    value: ${{ steps.plan.outputs.lane }}
  total:
    description: Number of shards
    value: ${{ steps.plan.outputs.total }}
  shards:
    description: JSON shard array
    value: ${{ steps.plan.outputs.shards }}

runs:
  using: composite
  steps:
    - id: plan
      shell: bash
      env:
        EVENT_NAME: ${{ github.event_name }}
        BASE_SHA: ${{ github.event.pull_request.base.sha || '' }}
        HEAD_SHA: ${{ inputs.head-sha }}
        HEAD_REF: ${{ github.head_ref || github.ref_name }}
        FULL_SHARDS: ${{ inputs.full-shards }}
        CONTENT_SHARDS: ${{ inputs.content-shards }}

      run: |
        set -euo pipefail

        lane=full
        count="$FULL_SHARDS"

        if [[ "$EVENT_NAME" == pull_request ]]; then
          if changed=$(git diff --name-only --no-renames \
              "$BASE_SHA" "$HEAD_SHA") &&
              [[ -n "$changed" ]] &&
              ! grep -qvE '^docs/.*\.md$' <<<"$changed"; then
            lane=docs
            count=1
          fi
        fi

        if [[ "$lane" == full &&
            ( "$EVENT_NAME" == pull_request ||
              ( "$EVENT_NAME" == workflow_dispatch &&
                "$HEAD_REF" == automation/reading-catalogue-* ) ) ]]; then

          base=$(mktemp -d "$RUNNER_TEMP/ci-shards.XXXXXX")
          trap 'rm -rf "$base"' EXIT

          if git archive "${BASE_SHA:-origin/main}" scripts |
              tar -x -C "$base" &&
              [[ -f "$base/scripts/ci_content_lane.py" ]] &&
              GITHUB_OUTPUT="$base/lane.out" \
              GITHUB_STEP_SUMMARY= \
              LANE_ROOT="$PWD" \
              python3 "$base/scripts/ci_content_lane.py" &&
              grep -qx 'lane=content' "$base/lane.out"; then

            lane=content
            count="$CONTENT_SHARDS"
          fi
        fi

        shards=$(python3 -c \
          'import json,sys; print(json.dumps(list(range(int(sys.argv[1])))))' \
          "$count")

        printf 'lane=%s\ntotal=%s\nshards=%s\n' \
          "$lane" "$count" "$shards" >> "$GITHUB_OUTPUT"

Diff de Reflow:

Diff
--- a/.github/workflows/sitewide-reflow-qa.yml
+++ b/.github/workflows/sitewide-reflow-qa.yml
@@ -42,4 +42,7 @@
     outputs:
       cursor: ${{ steps.pick.outputs.cursor }}
+      shards: ${{ steps.plan.outputs.shards }}
+      total: ${{ steps.plan.outputs.total }}
+      lane: ${{ steps.plan.outputs.lane }}
     steps:
       - name: Checkout script
@@ -49,6 +52,15 @@
             scripts/ci_reflow_rotation.py
             scripts/gh_listas.py
+            .github/actions/ci-shards
           sparse-checkout-cone-mode: false
+          fetch-depth: 0

+      - id: plan
+        uses: ./.github/actions/ci-shards
+        with:
+          full-shards: '8'
+          content-shards: '2'
+          head-sha: ${{ github.sha }}
+
       - name: Pick the detail cursor for this run
         id: pick
@@ -61,5 +73,5 @@

   reflow-shard:
-    name: reflow shard ${{ matrix.shard }}/8
+    name: reflow shard ${{ matrix.shard }}/${{ needs.rotation.outputs.total }}
     needs: rotation
     runs-on: ubuntu-24.04
@@ -69,5 +81,5 @@
       fail-fast: false
       matrix:
-        shard: [0, 1, 2, 3, 4, 5, 6, 7]
+        shard: ${{ fromJSON(needs.rotation.outputs.shards) }}

     steps:
@@ -108,4 +120,8 @@
           fi

+      - name: Reject inconsistent reduced scope
+        if: needs.rotation.outputs.total != '8' && steps.sel.outputs.run == 'true' && steps.lane.outputs.lane != 'content'
+        run: exit 1
+
       - name: Set up Node
         if: steps.sel.outputs.run == 'true'
@@ -174,5 +190,5 @@
           REFLOW_DETAIL_BUDGET: '1000'
           REFLOW_CURSOR: ${{ needs.rotation.outputs.cursor }}
-          SHARD_TOTAL: '8'
+          SHARD_TOTAL: ${{ needs.rotation.outputs.total }}
           SHARD_INDEX: ${{ matrix.shard }}
         timeout-minutes: 70
Jobs de Reflow antes y después

Código

Antes

10

Después

10

Datos

Antes

10

Después

4

Documentación

Antes

10

Después

3

Ahorro: seis runners por PR de datos y siete por PR documental. El check reflow-sitewide permanece intacto.

La reducción de minutos será proporcionalmente menor que la de jobs, puesto que se conservan las rutas auditadas.

P0 — Cambio 2. Pa11y con un único shard para datos

En pa11y-baseline.yml:87-96 ya existe una condición que deja todo el trabajo al shard 0 cuando la PR solo contiene datos.

Los shards 1, 2 y 3 arrancan para descubrir que no tienen nada que hacer.

Diff
--- a/.github/workflows/pa11y-baseline.yml
+++ b/.github/workflows/pa11y-baseline.yml
@@ -27,6 +27,26 @@

 jobs:
+  plan:
+    runs-on: ubuntu-24.04
+    timeout-minutes: 5
+    outputs:
+      shards: ${{ steps.plan.outputs.shards }}
+      total: ${{ steps.plan.outputs.total }}
+    steps:
+      - uses: actions/checkout@v7
+        with:
+          filter: blob:none
+          fetch-depth: 0
+          sparse-checkout: .github/actions/ci-shards
+      - id: plan
+        uses: ./.github/actions/ci-shards
+        with:
+          full-shards: '4'
+          content-shards: '1'
+          head-sha: ${{ github.event.pull_request.head.sha || github.sha }}
+
   pa11y-shard:
-    name: pa11y shard ${{ matrix.shard }}/4
+    needs: plan
+    name: pa11y shard ${{ matrix.shard }}/${{ needs.plan.outputs.total }}
     runs-on: ubuntu-24.04
@@ -36,5 +56,5 @@
       fail-fast: false
       matrix:
-        shard: [0, 1, 2, 3]
+        shard: ${{ fromJSON(needs.plan.outputs.shards) }}
     steps:
       - uses: actions/checkout@v7
@@ -96,4 +116,8 @@
           fi

+      - name: Reject inconsistent reduced scope
+        if: needs.plan.outputs.total != '4' && steps.scope.outputs.run == 'true' && steps.lane.outputs.lane != 'content'
+        run: exit 1
+
       - uses: actions/setup-node@v7
         if: steps.scope.outputs.run == 'true'

Tipo de PR

	

Antes

	

Después




Código

	

5

	

6




Datos

	

5

	

3




Documentación

	

5

	

3

El job adicional de planificación dura poco, pero añade un job a las PR de código. Es una decisión deliberada: favorece las numerosas cargas de datos.

El agregador obligatorio pa11y-baseline continúa comprobando el resultado de la matriz.

P0 — Cambio 3. Sacar tool-tests.yml de las PR

Mayor ahorro medido de esta revisión.

He comparado directamente:

tool-tests.yml:55-99.

required-merge-gate.yml:90-118.

run-python-contracts.sh.

run-node-contracts.sh.

main-contratos.yml.

Las tres familias de tests ya se ejecutan en la puerta obligatoria:

Familia

	

Tool tests

	

Required merge gate




tests/test-*.py

	

Sí

	

Sí




tests/test_*.py

	

Sí

	

Sí




tests/*.mjs

	

Sí

	

Sí

La ejecución universal posterior a las fusiones también existe.

Diff
--- a/.github/workflows/tool-tests.yml
+++ b/.github/workflows/tool-tests.yml
@@ -8,25 +8,6 @@

 on:
-  pull_request:
-    paths:
-      - 'assets/**'
-      - 'tests/**'
-      - 'asistente/**'
-      - 'herramientas/**'
-      - 'publicar-web/**'
-      - 'cloudflare-worker-assistant.js'
-      - 'data/assistant-source-registry.json'
-      - 'data/implementation-truth-ledger.json'
-      - 'data/tools-hub.json'
-      - 'docs/assistant-deploy.md'
-      - 'docs/IMPLEMENTATION-TRUTH-LEDGER-2026-08-27.md'
-      - 'migrations/assistant-quota.sql'
-      - 'scripts/audit-author-web.py'
-      - 'scripts/check-assistant-contract.py'
-      - 'scripts/brevo/snapshot-brevo.py'
-      - 'scripts/requirements.txt'
-      - 'wrangler.assistant.example.jsonc'
-      - 'lighthouserc.json'
-      - '.github/workflows/tool-tests.yml'
+  schedule:
+    - cron: '13 11 * * 0'
   workflow_dispatch:

@@ -42,4 +23,5 @@
   node-tests:
     runs-on: ubuntu-latest
+    timeout-minutes: 45
     steps:
       - uses: actions/checkout@v7
@@ -69,4 +51,5 @@
   python-tests:
     runs-on: ubuntu-latest
+    timeout-minutes: 180
     steps:
       - uses: actions/checkout@v7

Ahorro medido en la PR #1699: 83,55 minutos y dos jobs.

Matiz importante: ambos workflows ejecutan las mismas familias de tests, pero no tienen un comportamiento idéntico. La puerta paraleliza Python y confirma fallos mediante reintentos; tool-tests tiene una ejecución independiente más estricta.

He abierto incluso el job Python fallido de la PR #1699. Su fallo registrado corresponde a test-npm-supply-chain-baseline.py, mientras que la puerta terminó correctamente. No he determinado por qué difieren ambos resultados.

Por eso conservaría el workflow independiente semanal y manual, en lugar de borrarlo definitivamente.

P0 — Cambio 4. Vía rápida para recommendations-browser-qa.yml

Este workflow contiene una batería particularmente costosa de pruebas sobre el catálogo.

El run 46922217772, del 02/12/2026, consumió:

Fase

	

Duración




Preparación y dependencias

	

1 min aprox.




Validación e interacciones del catálogo

	

28 min 4 s




Lighthouse

	

39 s aprox.




Total

	

30 min 45 s

No es un problema de caché. Es un problema de volumen de pruebas.

Mantendría en las PR de datos la búsqueda ISBN, paginación, comercio, valoraciones, paridad de filtros y facetas, próximos lanzamientos y Lighthouse.

Trasladaría las matrices exhaustivas y pruebas de exploración aleatoria a la auditoría completa.

Diff
--- a/.github/workflows/recommendations-browser-qa.yml
+++ b/.github/workflows/recommendations-browser-qa.yml
@@ -37,4 +37,6 @@
       - '.github/workflows/recommendations-browser-qa.yml'
   workflow_dispatch:
+  schedule:
+    - cron: '17 11 * * *'

 permissions:
@@ -60,4 +62,11 @@
             /*
             !/assets/no usadas/
+          fetch-depth: 0
+      - id: lane
+        uses: ./.github/actions/ci-shards
+        with:
+          full-shards: '1'
+          content-shards: '1'
+          head-sha: ${{ github.event.pull_request.head.sha || github.sha }}
       - name: Set up Node
         uses: actions/setup-node@v7
@@ -108,4 +117,5 @@
         env:
           RECOMMENDATIONS_ARTIFACT_DIR: artifacts/recommendations/catalogue
+          LANE: ${{ steps.lane.outputs.lane }}
@@ -127,12 +137,22 @@
           paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-mobile-discovery.mjs'
           paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-pagination-shareable-url.mjs'
-          paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-device-matrix.mjs'
+          if [ "$LANE" != "content" ]; then
+            paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-device-matrix.mjs'
+          fi
           paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-facet-count-parity.mjs'
           paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-facet-count-dependent.mjs'
-          paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-sequence-fuzz.mjs'
-          paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-filter-matrix.mjs'
-          paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-filter-interaction-matrix.mjs'
+          if [ "$LANE" != "content" ]; then
+            paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-sequence-fuzz.mjs'
+          fi
+          if [ "$LANE" != "content" ]; then
+            paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-filter-matrix.mjs'
+          fi
+          if [ "$LANE" != "content" ]; then
+            paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-filter-interaction-matrix.mjs'
+          fi
           paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-filter-parity.mjs'
-          paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-random-walk.mjs'
+          if [ "$LANE" != "content" ]; then
+            paso 'QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogue-random-walk.mjs'
+          fi
           paso 'node qa/reading-upcoming-browser.mjs'
           if ((${#fallos[@]})); then printf 'PASO FALLIDO: %s\n' "${fallos[@]}"; exit 1; fi

Ahorro estimado: 5–15 minutos por PR de datos, pendiente de medir individualmente las cinco pruebas trasladadas.

He elegido una programación fuera de la franja principal de ingesta nocturna para no devolverle la carga eliminada.

P0 — Cambio 5. No repetir toda la ingesta offline en cada lote

Hay una duplicidad menos evidente que no se resuelve simplemente cambiando paths.

En publish-reading-refresh.py:265-269, el publicador solicita expresamente:

Python
Ejecutar
'reading-intake-qa.yml',
'recommendations-browser-qa.yml',
'reading-pinterest-rss-qa.yml'

Por tanto, aunque reading-intake-qa.yml no se dispare automáticamente por las rutas modificadas, el publicador puede lanzarlo igualmente mediante workflow_dispatch.

He comprobado que reparto_tests_intake.py selecciona módulos test_reading*.py, incluidos ya en los contratos universales Python de la puerta obligatoria.

El fichero tiempos-reading-intake-qa.json contiene 102 registros de tiempos, con 2.653 segundos acumulados.

En la ejecución real de la PR #1699, los cinco shards consumieron 74,42 minutos.

Diff
--- a/.github/workflows/reading-intake-qa.yml
+++ b/.github/workflows/reading-intake-qa.yml
@@ -34,4 +34,6 @@
       - 'tests/tiempos-reading-intake-qa.json'
   workflow_dispatch:
+  schedule:
+    - cron: '37 11 * * 1'

 permissions:
@@ -49,10 +51,20 @@
     outputs:
       matriz: ${{ steps.reparto.outputs.matriz }}
+      lane: ${{ steps.lane.outputs.lane }}
     steps:
       - uses: actions/checkout@v7
         with:
+          filter: blob:none
+          fetch-depth: 0
           sparse-checkout: |
             scripts/reparto_tests_intake.py
             tests
+            .github/actions/ci-shards
+      - id: lane
+        uses: ./.github/actions/ci-shards
+        with:
+          full-shards: '1'
+          content-shards: '1'
+          head-sha: ${{ github.event.pull_request.head.sha || github.sha }}
       - id: reparto
@@ -62,4 +74,5 @@
   offline-tests:
     needs: plan
+    if: needs.plan.outputs.lane != 'content'
     runs-on: ubuntu-latest
     strategy:

Así:

Cambio

	

Suite de ingesta




Generadores Python

	

Completa




Tests de ingesta

	

Completa




Configuración de ingesta

	

Completa




Datos generados exclusivamente

	

Contratos universales del gate




Ejecución semanal

	

Completa




Clasificación desconocida

	

Completa

Ahorro potencial sobre la PR #1699: cinco jobs y 74,42 minutos.

La diferencia entre ejecutar módulos individualmente y conjuntamente es relevante: la ejecución conjunta puede detectar interacciones entre tests. Esa comprobación pasa a ser periódica y deja de realizarse en cada lote de contenido.

3. Timeouts, concurrency y triggers redundantes
3.1. Jobs sin timeout-minutes

Fichero:línea de inicio del job

	

Job

	

Timeout propuesto




content-index-check.yml:17

	

content-indexes

	

90 min




editorial-facts-check.yml:60

	

editorial-facts

	

10 min




release-readiness-pre-main.yml:22

	

readiness

	

20 min




tool-tests.yml:42

	

node-tests

	

45 min




tool-tests.yml:69

	

python-tests

	

180 min

No pondría un timeout de 10 o 15 minutos a content-index-check: ya he verificado ejecuciones de 22 y 30 minutos.

3.2. Workflows sin concurrency

Fichero:línea

	

Propuesta de grupo




live-production-pwa-qa.yml:16

	

live-production-pwa




npm-supply-chain-watch.yml:15

	

npm-supply-chain-watch




staging-smoke-test.yml:12

	

staging-smoke-test

Para estos tres monitores de lectura:

YAML
concurrency:
  group: ${{ github.workflow }}
  cancel-in-progress: true

Fuente: Control de concurrencia de GitHub Actions, consultada el 02/12/2026. 
GitHub Docs

3.3. Triggers realmente redundantes

Fichero

	

push

	

pull_request

	

Diagnóstico




cuaderno-browser-qa.yml

	

L4

	

L17

	

Push sin restricción de rama




cuaderno-topics-browser-qa.yml

	

L4

	

L12

	

Push sin restricción de rama




runtime-scoping-qa.yml

	

L45

	

L4

	

Push específico de una rama antigua

En los dos primeros:

Diff
 on:
   push:
+    branches: [main]
     paths:

En el tercero:

Diff
-  push:
-    branches:
-      - pendiente-h-gpt-lineas-1-200
   workflow_dispatch:

No he verificado si la rama pendiente-h-gpt-lineas-1-200 continúa utilizándose. El trigger existe realmente en el YAML.

3.4. Duplicación después de fusionar en main

Estos workflows ejecutan comprobaciones tanto en PR como después de fusionar:

Fichero

	

PR

	

Push




broken-links.yml

	

L4

	

L15




codeql.yml

	

L7

	

L10




editorial-facts-check.yml

	

L4

	

L21




navigation-roundtrip-audit.yml

	

L4

	

L55




public-time-semantics-qa.yml

	

L4

	

L49




reading-failure-resilience.yml

	

L4

	

L13




pro-resources-qa.yml

	

L4

	

L31




postdeploy-deep-audit.yml

	

L4

	

L52




research-editoriales-offline.yml

	

L6

	

L18




sitewide-reflow-qa.yml

	

L4

	

L5




pa11y-baseline.yml

	

L4

	

L5

No eliminaría todos estos push automáticamente. Como tu ruleset no exige actualizar la rama respecto a main, las comprobaciones posteriores a una fusión tienen utilidad para detectar incompatibilidades entre PR aprobadas independientemente.

Priorizaría retirar los push de auditorías consultivas que ya se ejecutan por programación.

3.5. Dependencias needs que faltan

Fichero

	

Job caro

	

Dependencia propuesta




assistant-hardening-qa.yml:74

	

browser-qa

	

contract-and-security




global-discoverability-closure-qa.yml:119

	

browser

	

contracts




ferias-archive-parity-qa.yml:42

	

browser-qa

	

contract




pro-resources-qa.yml:138

	

lighthouse

	

data-and-browser

Ejemplo:

Diff
   browser-qa:
+    needs: contract-and-security
     runs-on: ubuntu-24.04

Esto reduce trabajo desperdiciado cuando falla una comprobación barata. En PR verdes puede aumentar ligeramente el tiempo transcurrido, aunque no los minutos de trabajo necesarios.

4. Otros tres problemas detectados
P0. El nombre lighthouse está duplicado

En lighthouse-ci.yml:51 aparece:

YAML
jobs:
  lighthouse:

Y en pro-resources-qa.yml:138 vuelve a aparecer el mismo identificador sin nombre diferenciador.

Dado que lighthouse es un contexto obligatorio de tu ruleset, cambiaría inmediatamente el nombre visible del segundo:

Diff
   lighthouse:
+    name: lighthouse-pro-resources
     runs-on: ubuntu-24.04

No modificaría el nombre del check obligatorio.

P0. La espera de carga consume runners

En required-merge-gate.yml:23-43:

YAML
espera:
  name: Espera a la carga
  runs-on: ubuntu-latest
  timeout-minutes: 330

Y en congelar_main.py:38-39:

Python
Ejecutar
TOPE_MIN = 300
CADA_S = 120

Esto significa que una PR ajena a la carga puede ocupar un runner durante cinco horas, realizando consultas cada dos minutos.

El comentario del código habla de esperar sin gastar CI, pero sí se ocupa una plaza de ejecución.

Simulación de runners ocupados esperando
PR esperando simultáneamente

10

Minutos de espera por PR

120 min

Runners ocupados: 10/20
Libres: 10
Capacidad bloqueada
50%
Minutos acumulados
1200

El propio congelar_main.py ya implementa un mecanismo de convertir las PR en borradores durante la carga y recuperarlas posteriormente.

Estudiaría sustituir la espera activa por ese mecanismo y una comprobación corta al recuperar la PR. No eliminaría directamente el job actual: primero hay que comprobar las condiciones de carrera con el segador y el auto-merge.

P1. Tres workflows duplican la construcción del artefacto

He localizado ejecución repetida de build-public-dist.py en:

Fichero

	

Líneas




required-merge-gate.yml

	

168–172




public-artifact-contract.yml

	

48–52




content-index-check.yml

	

67–70

Además, los dos primeros comprueban expresamente los límites del artefacto.

No he incluido su fusión entre los cinco cambios inmediatos porque publish-radar-refresh.py:73-86 identifica los workflows obligatorios por fichero y los jobs por nombre.

También existen tests que comprueban literalmente la presencia de esas validaciones dentro del gate.

La solución correcta sería compartir un artefacto entre jobs y actualizar esos contratos en la misma PR, no borrar indiscriminadamente las comprobaciones repetidas.

5. Estimación de jobs y minutos tras los cambios
PR de datos #1699: reducción estimada
Antes, medido
45 jobs

400 min de runner

Tras los cinco cambios
30 jobs

215–235 min estimados

Jobs
Minutos de runner (estimación central)
Reducción de jobs
33%
Reducción estimada de minutos
41–46%

Estimación general, contando una PR documental pura y excluyendo las esperas activas durante la carga:

Tipo de PR

	

Tras los cinco cambios

	

Minutos de runner

	

Objetivo tras consolidar también la tabla del apartado 1




Código

	

30–35 jobs

	

110–260 min

	

22–30 jobs / 100–220 min




Datos

	

24–30 jobs

	

120–235 min

	

19–26 jobs / 100–215 min




Documentación

	

14–16 jobs

	

85–125 min

	

11–12 jobs / 55–85 min

Son estimaciones, no resultados de una ejecución posterior a los cambios. Las PR de código varían considerablemente según las superficies modificadas.

El límite inferior de las PR de datos presupone cargas habituales, mientras que el superior toma como referencia ejecuciones costosas como la #1699.

Simulación de 15 PR abiertas
Impacto sobre la cola de ejecución
PR de código

5

PR de datos

8

PR de documentación

2

Jobs actuales estimados
510
Jobs tras los cambios
390
Jobs evitados
120
Reducción
23.5%
Modelo basado en 34 jobs actuales por PR y valores representativos después de los cinco cambios. No predice el tiempo real de cola.
6. Validación antes de fusionar

El repositorio ya contiene contratos específicos que verifican la integridad de la CI. Los he abierto y comprobado.

Ejecutaría:

Bash
python tests/test-ci-content-lane.py

python tests/test-ci-required-gates-skip.py

python tests/test-required-merge-gate-coverage.py

python -m unittest discover \
  -s tests \
  -p 'test_workflow_base_ref_dispatch.py'

python -m unittest discover \
  -s tests \
  -p 'test_gate_espera.py'

actionlint

Fuentes del repositorio, consultadas el 02/12/2026:

test-ci-content-lane.py · test-ci-required-gates-skip.py · test-required-merge-gate-coverage.py · test_workflow_base_ref_dispatch.py

Para medir cada PR antes y después mediante la API real de GitHub:

Bash
REPO=davidpd89/web-escritor
PR=1699

SHA=$(gh pr view "$PR" \
  --repo "$REPO" \
  --json headRefOid \
  --jq .headRefOid)

gh api --paginate \
  "repos/$REPO/actions/runs?head_sha=$SHA&per_page=100" \
  --jq '.workflow_runs[]
        | select(.event == "pull_request"
              or .event == "workflow_dispatch")
        | .id' |
sort -u |
while read -r RUN; do
  gh api --paginate \
    "repos/$REPO/actions/runs/$RUN/jobs?per_page=100" \
    --jq '.jobs[]
      | select(.conclusion != "skipped"
            and .started_at != null
            and .completed_at != null)
      | {
          name,
          conclusion,
          minutes: (
            ((.completed_at | fromdateiso8601) -
             (.started_at | fromdateiso8601)) / 60
          )
        }'
done |
jq -s '{
  jobs: length,
  minutes: (map(.minutes) | add // 0)
}'
7. Orden de implementación recomendado

Prioridad

	

Actuación

	

Ahorro esperado




P0.1

	

Retirar tool-tests de PR

	

Muy alto




P0.2

	

Reducir reading-intake en cargas generadas

	

Muy alto




P0.3

	

Matriz dinámica de Reflow

	

Alto en concurrencia




P0.4

	

Matriz dinámica de Pa11y

	

Medio en concurrencia




P0.5

	

Vía rápida de recomendaciones

	

Medio en minutos




P0.6

	

Diferenciar lighthouse-pro-resources

	

Corrección funcional




P1.1

	

Eliminar espera activa durante las cargas

	

Potencialmente muy alto




P1.2

	

Restringir filtros demasiado amplios

	

Alto en documentación y datos




P1.3

	

Fusionar QA de identidad, fragmentos y recursos

	

Medio




P1.4

	

Compartir la construcción del artefacto

	

Medio




P2

	

Ajustar timeouts y dependencias

	

Estabilidad

No modificaría todavía el ruleset ni los seis nombres obligatorios.

GitHub distingue entre omitir un workflow entero por rutas —lo que puede dejar un check obligatorio pendiente— y omitir trabajo mediante condiciones dentro de jobs. El repositorio ya incorpora tests para evitar precisamente esa regresión.

Documentación oficial abierta el 02/12/2026: Troubleshooting required status checks y Triggering a workflow. 
GitHub Docs
+1

Estado de verificación: 102 YAML recuperados, scripts auxiliares examinados, ejecuciones reales y tiempos contrastados. Los diffs son propuestas generadas contra los ficheros originales; falta ejecutarlos en una rama de ensayo. No he realizado cambios en GitHub.

La conclusión principal de esta ronda es que no necesitas más runners para empezar a mejorar: en la PR de datos analizada, solo tool-tests y reading-intake-qa consumieron aproximadamente 158 minutos de runner en comprobaciones cuyas familias de tests ya están cubiertas por la puerta obligatoria. Ahí está el mayor ahorro inmediato.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High