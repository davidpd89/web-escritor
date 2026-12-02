ChatGPT dijo:
Ronda 3 — Reducir la CI de 60–75 minutos a menos de 15 minutos

Investigación: 2 de diciembre de 2026. Basada en documentación oficial, repositorios públicos y publicaciones técnicas de 2025–2026. Todas las propuestas parten de un presupuesto de 0 € en servicios y de mantener GitHub Actions como infraestructura principal, salvo que exista una alternativa claramente superior.

1. Diagnóstico general

Tu problema no es tener 2.100 tests Python, 18.000 páginas HTML o 40 comprobaciones. Es ejecutar demasiadas comprobaciones independientes del cambio realizado, repetir resultados que siguen siendo válidos y utilizar una cola de ejecución compartida sin distinguir prioridades.

Añadir 900 libros a un catálogo no debería tener el mismo coste de validación que modificar el generador HTML, las plantillas, el CSS global o el buscador.

Separaría el problema en seis bloques:

P0. Repetición de CI cuando avanza main.

P0. Ejecución indiscriminada de comprobaciones de datos y código.

P0. Playwright, accesibilidad y reflow sobre páginas no afectadas.

P1. Ejecución innecesaria de tests Python.

P1. Regeneración, instalación y transferencia repetida de archivos.

P1. Saturación de runners y exceso de jobs simultáneos.

La distinción fundamental es entre reducir la cobertura y evitar repetir una comprobación cuyo resultado sigue siendo válido. Lo segundo es el objetivo. El muestreo, por sí solo, no garantiza conservar la cobertura completa antes de una fusión.

2. Límites actuales de GitHub Actions gratuito

Estos son los límites relevantes confirmados en la documentación vigente.

Recurso

	

GitHub Free




Minutos en repositorios públicos con runners estándar

	

Gratuitos




Jobs simultáneos

	

20




Jobs simultáneos macOS

	

5, incluidos en el total




Duración máxima de un job alojado

	

6 horas




Duración máxima de un job self-hosted

	

5 días




Duración máxima de un workflow

	

35 días




Jobs generados por una matriz

	

256




Reejecuciones por workflow

	

50




Caché incluida por repositorio

	

10 GB




Retención predeterminada de caché

	

7 días




Almacenamiento incluido de artefactos en el plan

	

500 MB




Cola de un job self-hosted

	

24 horas




Nueva cola por grupo de concurrencia

	

Hasta 100




Subidas de caché por minuto

	

200




Descargas de caché por minuto

	

1.500

Fuentes oficiales, consultadas el 02/12/2026:

GitHub Actions — Limits.

GitHub Actions — Billing and usage.

Ampliación de las colas de concurrencia — 07/05/2026.

Ampliación del almacenamiento de caché — 20/11/2025.

GitHub Docs
+3

Hay una novedad especialmente útil de 2026: GitHub permite encolar hasta 100 ejecuciones dentro de un grupo de concurrencia mediante queue: max, en vez de conservar únicamente una ejecución pendiente.

YAML
concurrency:
  group: catalogue-import
  cancel-in-progress: false
  queue: max

Esto es adecuado para tu carga nocturna, aunque no sustituye a una cola de fusiones ni aumenta los 20 runners disponibles.

3. Objetivo de rendimiento

Estos serían mis objetivos iniciales de ingeniería para tu arquitectura. Son estimaciones, no mediciones realizadas sobre el repositorio.

Duración actual frente a objetivos propuestos

CI actual

60 min

Revalidación actual

75 min

PR exclusivamente de datos

5–7 min

PR de código localizado

8–12 min

Validación de fusión

10–15 min

La auditoría completa se mantiene como proceso independiente. Los cambios globales pueden necesitar superar los 15 minutos.

Pasar de 75 a 10 minutos supone reducir un 86,7 % el tiempo de validación. Para conseguirlo de manera sostenible, atacaría primero el trabajo redundante y después la potencia de ejecución.

4. P0 — Evitar repetir la CI cada vez que avanza main
Solución 4.1. GitHub Merge Queue nativa
Preferida si aceptas trasladar el repositorio a una organización

Confirmado: GitHub Merge Queue está disponible gratuitamente para repositorios públicos pertenecientes a organizaciones. No es necesario contratar GitHub Enterprise para este supuesto. Los repositorios públicos de cuentas personales no disponen de la misma funcionalidad. 
GitHub Docs
+1

La cola prepara commits temporales que incluyen la versión más reciente de main y los cambios de las PR anteriores. De esta forma, no necesitas actualizar individualmente todas las ramas cuando se fusiona una PR.

Funcionamiento simplificado de Merge Queue

Implementación:

Crear una organización gratuita en github.com/organizations/plan.

Transferir el repositorio público.

Activar Settings → Branches → Require merge queue.

Añadir el evento merge_group a todos los workflows obligatorios que deban validar fusiones.

Configurar inicialmente una concurrencia de construcción de 1 o 2 grupos.

YAML
name: CI Gate

on:
  pull_request:
    branches: [main]
  merge_group:
    types: [checks_requested]

concurrency:
  group: ci-${{ github.event_name }}-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

Configuración inicial propuesta:

Parámetro

	

Valor




Build concurrency

	

1–2




Status check timeout

	

30 min




Only merge non-failing PRs

	

Sí




Método de fusión

	

Squash




Máximo de PR por fusión

	

3

Importante: Merge Queue no elimina por sí sola la CI de cada PR y sus parámetros de agrupación no garantizan una única ejecución de CI para varias PR. Hay que combinarla con validación incremental.

Adaptación: 3–6 horas, más comprobación de Pages, dominios y despliegues tras la transferencia.

Riesgo: medio por el cambio de propietario; bajo en la lógica de fusión.

Fuentes: documentación oficial, implementación de GitHub CLI, consultadas el 02/12/2026.

Solución 4.2. Mergify

Alternativa para conservar el repositorio bajo la cuenta personal, sin desarrollar tu propia cola.

Mergify documenta una modalidad gratuita para proyectos de código abierto y ofrece agrupación de PR, validaciones de fusiones y automatización. La elegibilidad concreta de tu catálogo debe comprobarse antes de adoptarlo.

Implementación: instalar su GitHub App, configurar una cola para main, establecer CI Gate como comprobación obligatoria y comenzar con una sola ejecución simultánea. Su fichero de configuración es .mergify.yml.

Adaptación: 2–5 horas.

Riesgo: medio. Dependencia de un servicio externo y de la elegibilidad de su modalidad gratuita.

Fuentes: Mergify Marketplace, configuración de Merge Queue, esquema de configuración, consultadas el 02/12/2026. 
GitHub
+2

Solución 4.3. Cola propia en Python + GitHub CLI

Dado que eres el responsable de las PR de código y de datos, no necesitas necesariamente una solución empresarial. Puedes serializar todas las fusiones mediante un único workflow.

YAML
concurrency:
  group: main-merge-controller
  cancel-in-progress: false
  queue: max

El controlador debe seguir este algoritmo:

Texto sin formato
1. Obtener la siguiente PR pendiente.
2. Actualizarla contra main si está desactualizada.
3. Esperar su CI incremental.
4. Comprobar el SHA validado.
5. Fusionarla.
6. Pasar a la siguiente PR.

Comandos de consulta y fusión que utilizaría el controlador:

Bash
gh pr list --state open --base main --json number,labels,headRefOid

gh pr checks "$PR_NUMBER" --required --watch

gh pr merge "$PR_NUMBER" \
  --squash \
  --match-head-commit "$VALIDATED_SHA"

Todas las fusiones automáticas deben pasar por ese controlador. Mantendría la exigencia de rama actualizada y una gestión explícita de conflictos. El workflow necesitaría también gestionar las credenciales de automatización que permitan desencadenar las correspondientes ejecuciones de CI.

Adaptación: 5–9 horas.

Riesgo: medio-alto. Debes gestionar condiciones de carrera, timeouts, cancelaciones y conflictos.

Fuentes: repositorio GitHub CLI, manual de gh pr merge, nueva cola de concurrencia de GitHub, 07/05/2026.

Elección: 4.1 si puedes transferir el repositorio; 4.3 si quieres mantener su ubicación y controlar toda la infraestructura.

5. P0 — Separar las comprobaciones de datos de las de código

Este es probablemente el cambio con mayor rentabilidad de toda la ronda.

Solución 5.1. dorny/paths-filter + un único check obligatorio

Sentry utiliza este sistema en producción. Su repositorio contiene tanto la clasificación de archivos modificados como la selección de los tests que se deben ejecutar.

Fuentes verificadas el 02/12/2026:

dorny/paths-filter v4.

Sentry: configuración real de filtros.

Sentry: workflow de backend.

GitHub
+2

Crearía una matriz de ejecución equivalente a esta:

Comprobación

	

Datos

	

Python

	

CSS/HTML global




Contratos de datos

	

Sí

	

Según cambio

	

—




Esquema JSON

	

Sí

	

Sí

	

—




ISBN y duplicados globales

	

Sí

	

Según cambio

	

—




Tests Python afectados

	

Sí

	

Sí

	

—




Suite Python completa

	

—

	

Según cambio

	

—




HTML modificado

	

Sí

	

Sí

	

Sí




Playwright representativo

	

Sí

	

Sí

	

Sí




Reflow completo representativo

	

—

	

Según cambio

	

Sí




Accesibilidad de fichas modificadas

	

Sí

	

Según cambio

	

Sí




Búsqueda Pagefind

	

Sí

	

Según cambio

	

Según cambio




Auditoría profunda

	

Nocturna

	

Nocturna

	

Según impacto

El workflow obligatorio debe arrancar siempre. La selección se realiza dentro de él, no excluyendo el workflow entero con on.paths.

GitHub documenta que saltarse un workflow obligatorio mediante filtros de rutas puede dejar pendiente su comprobación. 
GitHub Docs
+1

Ejemplo de implementación:

YAML
name: Selective CI

on:
  pull_request:
    branches: [main]
  merge_group:
    types: [checks_requested]

jobs:
  changes:
    runs-on: ubuntu-latest

    outputs:
      data: ${{ steps.filter.outputs.data }}
      code: ${{ steps.filter.outputs.code }}
      ui: ${{ steps.filter.outputs.ui }}

    steps:
      - uses: actions/checkout@v6
        with:
          fetch-depth: 0

      - uses: dorny/paths-filter@v4
        id: filter
        with:
          filters: |
            data:
              - 'catalogue/**'
              - 'recomendaciones/**'
              - 'pagefind/**'
            code:
              - 'scripts/**'
              - 'tests/**'
              - '**/*.py'
              - 'requirements*.txt'
              - '.github/**'
            ui:
              - 'templates/**'
              - '**/*.css'
              - '**/*.js'
              - 'package*.json'

  data:
    needs: changes
    if: needs.changes.outputs.data == 'true'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - run: bash ci/test-data.sh

  code:
    needs: changes
    if: needs.changes.outputs.code == 'true'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - run: bash ci/test-code.sh

  ui:
    needs: changes
    if: needs.changes.outputs.ui == 'true'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - run: bash ci/test-ui.sh

  gate:
    name: CI Gate
    needs: [changes, data, code, ui]
    if: always()
    runs-on: ubuntu-latest

    steps:
      - env:
          RESULTS: ${{ toJSON(needs) }}
        run: |
          echo "$RESULTS" | jq -e '
            .changes.result == "success"
            and
            ([.data.result,
              .code.result,
              .ui.result]
             | all(. == "success" or . == "skipped"))
          '

Es un esqueleto de integración. Las rutas y los tres scripts son propuestos, no archivos cuya existencia haya verificado. Antes de utilizarlo como puerta real hay que añadir las comprobaciones compartidas obligatorias, contemplar las páginas fuera de /recomendaciones/ y asegurar que una ruta desconocida activa la suite completa.

También utilizaría un diff local para clasificar PR masivas: GitHub tiene límites en la enumeración de archivos modificados mediante sus interfaces, algo relevante cuando una importación altera miles de fragmentos Pagefind.

Adaptación: 4–8 horas.

Riesgo: bajo-medio, siempre que los cambios no clasificados activen todas las comprobaciones.

Solución 5.2. Nx Affected o Turborepo

Ambos utilizan grafos de dependencias para seleccionar tareas afectadas, en lugar de limitarse a comprobar extensiones o carpetas.

Herramienta

	

Encaje en tu proyecto

	

Adaptación




Nx Affected

	

Bueno si divides el proyecto en módulos explícitos

	

10–18 h




Turborepo

	

Mejor para proyectos JavaScript organizados en paquetes

	

12–20 h

Ejemplos:

Bash
npx nx affected -t lint,test,build \
  --base=origin/main --head=HEAD
Bash
npx turbo run lint test build --affected

Podrías organizar el proyecto en módulos lógicos: catálogo, importador, generador HTML, buscador, frontend y contratos. Nx permite representar tareas que ejecuten tus scripts Python.

Riesgo: medio. Las dependencias entre JSON, plantillas y páginas generadas deben declararse correctamente; no se deducen todas por arte de magia.

Fuentes: Nx: integración actual con GitHub Actions, publicada en noviembre de 2026; Turborepo: implementación de filtros, consultada el 02/12/2026. 
Nx
+1

Solución 5.3. Grafo de dependencias propio en Python

Copiaría el enfoque de CPython, que utiliza un script específico para determinar qué partes de su CI necesitan ejecutarse.

El objetivo sería desarrollar ci/affected.py, con dependencias explícitas como estas:

YAML
catalogue:
  affects:
    - data-contracts
    - html-render
    - pagefind
    - internal-links

templates:
  affects:
    - html-render
    - accessibility
    - playwright
    - reflow

styles:
  affects:
    - accessibility
    - playwright
    - reflow

generator:
  affects:
    - data-contracts
    - python-tests
    - html-render
    - pagefind
    - internal-links

El script calcularía el cierre transitivo de las dependencias y generaría un plan JSON de comprobaciones.

Para las PR normales utilizaría el diff desde su ancestro común con main. Para una entrada de Merge Queue, compararía el SHA base y el SHA combinado proporcionados por el evento.

Adaptación: 6–12 horas.

Riesgo: bajo-medio. Más responsabilidad de mantenimiento, pero ninguna dependencia de un framework de monorepos.

Fuentes: CPython: compute-changes.py, workflow real de CPython, consultadas el 02/12/2026. 
GitHub
+1

Elección: 5.3 a largo plazo. Para tu catálogo Python, un grafo propio resulta más natural que convertir artificialmente 18.000 páginas en proyectos Nx.

6. P0 — Playwright, pa11y, reflow y comprobación de páginas
Solución 6.1. Validar todas las páginas realmente afectadas

No seleccionaría páginas únicamente a partir de los archivos HTML presentes en el diff. Generaría un manifiesto de impacto semántico:

JSON
{
  "added_books": [],
  "modified_books": [],
  "deleted_books": [],
  "affected_urls": [],
  "affected_categories": [],
  "affected_indexes": [],
  "global_layout_changed": false,
  "search_index_changed": true
}

Al incorporar un libro se deben considerar también sus páginas de género, autor, agrupaciones, paginación, recomendaciones relacionadas y búsqueda, según las dependencias reales del sitio.

Después, Playwright leería ese manifiesto:

TypeScript
import { test, expect } from '@playwright/test';
import fs from 'node:fs';

const impact = JSON.parse(
  fs.readFileSync('ci-impact.json', 'utf8')
);

for (const url of impact.affected_urls) {
  test(`Página afectada: ${url}`, async ({ page }) => {
    const response = await page.goto(url);

    expect(response?.ok()).toBeTruthy();
    await expect(page.locator('h1')).toBeVisible();

    expect(await page.evaluate(() =>
      document.documentElement.scrollWidth <=
      window.innerWidth
    )).toBeTruthy();
  });
}

El ejemplo comprueba disponibilidad, encabezado y desbordamiento horizontal. No sustituye tus comprobaciones existentes: estas deben aplicarse al conjunto de URLs correspondiente.

Para pa11y, generaría un fichero de configuración con las URLs afectadas y lo ejecutaría con:

Bash
npx pa11y-ci --config .pa11y-affected.json

Playwright dispone también de --only-changed, pero analiza dependencias de los archivos de tests. No detecta automáticamente qué registros del catálogo han modificado una ficha HTML.

Adaptación: 6–12 horas.

Riesgo: medio. La fiabilidad depende de calcular correctamente todas las páginas afectadas.

Fuentes consultadas el 02/12/2026: Playwright CI, repositorio pa11y-ci, Playwright sharding. 
Playwright
+2

Solución 6.2. Contratos exhaustivos + muestreo estadístico del navegador

El navegador es caro. Un parser HTML es mucho más barato. Reservaría Playwright para aquello que realmente requiere ejecutar un navegador.

Comprobaciones estáticas sobre el 100 % de las páginas afectadas:

HTML parseable, enlaces internos, identificadores y recursos.

Campos obligatorios, metadatos SEO y canonical.

Datos estructurados, correspondencia entre JSON y HTML.

Presencia de componentes, atributos de accesibilidad y estructura.

Para comprobar el comportamiento visual, utilizaría una muestra estratificada: libros con títulos largos, sin portada, con múltiples formatos, infantiles, sagas, páginas con recomendaciones extensas y distintos diseños.

La siguiente calculadora muestra cuántas páginas necesitarías para obtener determinada probabilidad de detectar al menos un fallo, suponiendo un muestreo aleatorio independiente.

Calculadora de muestreo para CI
Páginas candidatas
Porcentaje de páginas con el fallo
0,1 %
0,5 %
1 %
5 %
Probabilidad objetivo de detección
90 %
95 %
99 %
Páginas a comprobar
299
Catálogo analizado
1,62%
Modelo binomial aproximado y conservador para muestreo sin reemplazo. No garantiza detectar defectos aislados.

Con una confianza del 95 %:

Frecuencia del fallo

	

Muestra aproximada




5 %

	

59 páginas




1 %

	

299 páginas




0,5 %

	

598 páginas




0,1 %

	

2.995 páginas

En una carga de 900 libros, revisaría los 900 mediante contratos estáticos y seleccionaría para el navegador una muestra de las nuevas fichas, además de todas las variantes excepcionales. El muestreo de páginas antiguas podría rotar diariamente.

Adaptación: 5–10 horas.

Riesgo: medio-alto si se usa como sustitución de cobertura exhaustiva. Bajo-medio si se combina con contratos deterministas y auditoría profunda posterior.

Fuentes: Playwright: distribución de tests y pa11y-ci: ejecución sobre URLs y sitemaps, consultadas el 02/12/2026. El modelo estadístico y su adaptación son cálculos propios.

Solución 6.3. Conservar los resultados por huella de contenido y dependencias

Esta es la alternativa que permite aproximarse mejor a mantener la cobertura antes de fusionar.

Cada página obtiene una huella calculada a partir de:

Texto sin formato
SHA256(
    HTML de la página
    + CSS aplicable
    + JavaScript aplicable
    + configuración de Playwright
    + versión del navegador
    + versión del test
    + dependencias relevantes
)

Si la huella coincide con una validación correcta anterior, no repites esa comprobación.

JSON
{
  "url": "/recomendaciones/libro-ejemplo/",
  "fingerprint": "sha256:...",
  "checks": {
    "accessibility": "passed",
    "reflow": "passed",
    "playwright": "passed"
  }
}

Una modificación de un CSS global debe invalidar todas las huellas dependientes de ese CSS. Una modificación de un libro no debería invalidar fichas completamente independientes.

Aplicaría además un sistema de dependencias inversas para detectar enlaces rotos cuando se elimina o cambia una URL. Comprobar solo el HTML modificado no detectaría páginas antiguas que siguen enlazando a ella.

El patrón de caché por entradas y dependencias se utiliza en herramientas como Bazel, Pants y Pelican.

Adaptación: 10–18 horas.

Riesgo: medio. Una huella incompleta puede reutilizar resultados que ya no son válidos.

Fuentes: Pelican: caché de contenido y escritura selectiva, Bazel Target Determinator, consultadas el 02/12/2026. 
GitHub
+1

Elección: combinar 6.1 y 6.3. Utilizar 6.2 para complementar la cobertura de navegador, no como única protección.

7. P1 — Reducir el tiempo de los 2.100 tests Python
Solución 7.1. pytest-testmon: análisis de impacto de tests

pytest-testmon utiliza Coverage.py para relacionar tests con el código que ejecutan. Después selecciona aquellos afectados por las modificaciones.

Bash
pip install pytest-testmon

Primera ejecución para construir la base de dependencias:

Bash
pytest --testmon

Ejecuciones posteriores:

Bash
pytest --testmon

Auditoría completa, sin descartar ningún test:

Bash
pytest --testmon --testmon-noselect

Persistencia de la base entre ejecuciones de GitHub Actions:

YAML
- uses: actions/cache/restore@v6
  with:
    path: .testmondata
    key: testmon-${{ runner.os }}-${{ github.sha }}
    restore-keys: |
      testmon-${{ runner.os }}-

- run: pytest --testmon

- uses: actions/cache/save@v6
  if: github.ref == 'refs/heads/main'
  with:
    path: .testmondata
    key: testmon-${{ runner.os }}-${{ github.sha }}

En producción añadiría al identificador de caché las versiones de Python, pytest, testmon y dependencias.

Hay una particularidad importante para tu web: modificar el JSON del catálogo puede alterar el comportamiento de un test sin modificar ninguna función Python. Por tanto, todos los contratos de datos afectados deben ejecutarse independientemente de lo que seleccione testmon.

Sentry emplea un enfoque similar mediante su propia base de cobertura y scripts de selección.

Adaptación: 3–6 horas.

Riesgo: medio por las dependencias externas al código Python.

Fuentes consultadas el 02/12/2026:

Repositorio pytest-testmon.

Documentación Testmon.

Sentry: selección de tests mediante cobertura.

Testmon
+1
Solución 7.2. pytest-xdist + clasificación por marcadores

Permite acelerar los tests sin eliminar ninguno mediante ejecución paralela.

Bash
pip install pytest-xdist

Primero identificaría los más lentos:

Bash
pytest --durations=50

Después probaría:

Bash
pytest -n 4 --dist=loadscope --durations=20

Los runners Linux estándar para repositorios públicos tienen actualmente 4 vCPU, 16 GB de RAM y 14 GB de almacenamiento SSD. 
GitHub Docs

Clasificaría los tests mediante marcadores:

INI
[pytest]
markers =
    data: contratos del catálogo
    generator: generación de páginas
    search: búsqueda Pagefind
    integration: integración
    slow: auditoría profunda

Ejemplo:

Bash
pytest -n 4 -m data

Tipo de test

	

Ejecución




Contratos de datos

	

Cada cambio del catálogo




Generador

	

Cambios del generador o sus entradas




Integración

	

Según dependencias




Suite completa

	

Auditoría programada y cambios globales

Antes de activar xdist, comprobaría si los tests escriben archivos compartidos o modifican el catálogo temporal. Esos casos necesitan directorios independientes por worker.

Adaptación: 2–5 horas.

Riesgo: bajo-medio.

Fuentes: pytest-xdist, releases, distribución de tests, consultadas el 02/12/2026. 
GitHub
+2

Solución 7.3. Pants o Bazel para dependencias transitivas

Son sistemas de construcción y validación que identifican los objetivos afectados y reutilizan resultados anteriores.

Pants:

Bash
pants --changed-since=origin/main \
  --changed-dependents=transitive test

Bazel, mediante Target Determinator, puede identificar objetivos afectados entre dos commits y limitar las tareas posteriores a esos objetivos.

Herramienta

	

Adaptación

	

Riesgo




Pants

	

12–25 h

	

Medio




Bazel

	

25–50 h

	

Alto

Pants encaja mejor con tu base de código Python. No obstante, ambos necesitan representar las dependencias entre scripts, datos, plantillas y archivos generados.

Fuentes: Pants: selección avanzada de objetivos, Bazel Target Determinator, consultadas el 02/12/2026. Existe además una incidencia de Pants sobre archivos eliminados, del 09/04/2026, que conviene reproducir con tu configuración antes de depender de su selector. 
Pantsbuild
+2

Elección: 7.2 primero; 7.1 después de disponer de una referencia fiable. No migraría a Bazel.

8. P1 — Evitar regeneraciones, instalaciones y transferencias redundantes
Solución 8.1. Caché de dependencias y reutilización del HTML versionado

Tu repositorio tiene una ventaja considerable: el HTML generado ya está versionado en Git.

Si varios jobs necesitan las páginas, no deberían reconstruir el catálogo completo de forma independiente. Pueden obtener el mismo árbol de archivos mediante checkout.

Tampoco utilizaría el SHA completo del commit como identificador de todas las cachés. Cada nueva carga nocturna invalidaría innecesariamente resultados reutilizables.

YAML
- uses: actions/setup-python@v7
  with:
    python-version: '3.12'
    cache: pip
    cache-dependency-path: requirements.txt

- uses: actions/setup-node@v7
  with:
    node-version: '24'
    cache: npm

- run: pip install -r requirements.txt

- run: npm ci

Separaría las cachés por función:

Caché

	

Invalidación




Dependencias Python

	

Requirements o lockfile




Dependencias npm

	

package-lock.json




Dependencias de navegador, si compensa

	

Versión de Playwright




Contratos

	

Entradas y versión del contrato




Resultados por página

	

Huella de contenido y dependencias




Datos testmon

	

Entorno y referencia de código




Enlaces externos

	

URL y caducidad

GitHub restringe la visibilidad de las cachés creadas desde PR a sus correspondientes referencias. Por ello, generaría las cachés compartidas desde main y dejaría que las PR reutilizasen esas bases. 
GitHub Docs

Adaptación: 2–5 horas.

Riesgo: bajo.

Fuentes: actions/cache, setup-python, setup-node, consultadas el 02/12/2026.

Solución 8.2. Generación incremental por libro y dependencias

Pelican, un generador estático escrito en Python, implementa caché de contenido y escritura selectiva de resultados.

Adoptaría ese patrón sin cambiar tu generador.

Generación incremental propuesta

Tu fragmentación en 64 archivos permite identificar las entradas modificadas, pero hay que comparar los libros individualmente. Una carga de 900 libros distribuidos por hash probablemente modifica prácticamente los 64 fragmentos.

Ejemplo de función que detecta cambios reales:

Python
Ejecutar
import hashlib
import json




def fingerprint(book):
    content = json.dumps(
        book,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()




def catalogue_diff(old, new):
    old_hashes = {
        book["id"]: fingerprint(book)
        for book in old
    }


    new_hashes = {
        book["id"]: fingerprint(book)
        for book in new
    }


    added = new_hashes.keys() - old_hashes.keys()
    deleted = old_hashes.keys() - new_hashes.keys()


    modified = {
        book_id
        for book_id in old_hashes.keys()
        & new_hashes.keys()
        if old_hashes[book_id] != new_hashes[book_id]
    }

La huella debe incluir finalmente las dependencias de renderizado, no solo el registro JSON.

Respecto a Pagefind, no daría por hecho que modificar 900 páginas permita actualizar directamente el índice monolítico existente. La documentación sí permite combinar varios índices independientes desde el navegador:

JavaScript
await pagefind.mergeIndex("/search/catalogue-b/");

Eso abriría la posibilidad de reconstruir exclusivamente los índices afectados si divides el catálogo en conjuntos independientes. No es lo mismo que repartir los fragmentos de un único índice entre Workers.

Adaptación: 8–16 horas para HTML; 10–20 horas adicionales si rediseñas los índices Pagefind.

Riesgo: medio para HTML y medio-alto para Pagefind. Hay que comprobar las facetas, el orden de los resultados y la ausencia de duplicados.

Fuentes: Pelican, implementación de su caché, Pagefind: combinación de índices, consultadas el 02/12/2026. 
GitHub
+2

Solución 8.3. Comprobación asíncrona de enlaces mediante Lychee

Si varios miles de fichas contienen las mismas URLs de recursos, editoriales o servicios externos, no necesitas consultar cada URL repetidamente.

Lychee es un comprobador de enlaces asíncrono escrito en Rust que permite conservar resultados en caché.

YAML
- uses: actions/cache@v6
  with:
    path: .lycheecache
    key: lychee-${{ github.sha }}
    restore-keys: lychee-

- uses: lycheeverse/lychee-action@v2
  with:
    args: >-
      --cache
      --max-cache-age 1d
      --no-progress
      './recomendaciones/**/*.html'

Separaría dos comprobaciones:

Enlaces

	

Método




Internos

	

Grafo local, existencia de archivos y anclas




Externos

	

Peticiones asíncronas con caché temporal

Los enlaces internos deben invalidarse inmediatamente si cambia su destino. Los externos pueden reutilizar comprobaciones dentro de un periodo definido, porque su estado puede cambiar independientemente de tus commits.

Adaptación: 2–5 horas.

Riesgo: bajo-medio.

Fuentes: Lychee, Lychee Action, releases actuales, workflow real del proyecto, consultadas el 02/12/2026. 
GitHub
+2

Elección: aplicar 8.1 y 8.3 inmediatamente. Incorporar 8.2 si las mediciones confirman que el generador y Pagefind están en la ruta crítica.

9. P1 — Saturación de los 20 runners gratuitos
Solución 9.1. Consolidar jobs y utilizar concurrencia inteligente

Cuarenta comprobaciones no necesitan cuarenta máquinas virtuales.

Si cada PR genera 20 jobs, cinco PR pueden solicitar 100 runners en conjunto, sin contar la importación nocturna.

Reorganizaría los checks de esta manera:

Comprobaciones actuales
~40
Por PR
Jobs simultáneos objetivo
4–6
Por PR

Un job puede ejecutar varios checks y conservar sus informes individuales. Así reduces el número de entornos que deben arrancar, instalar dependencias y obtener el repositorio.

Para las PR de código:

YAML
concurrency:
  group: pr-${{ github.event.pull_request.number }}
  cancel-in-progress: true

Para las matrices de navegador:

YAML
strategy:
  fail-fast: false
  max-parallel: 2

  matrix:
    shard: [1, 2, 3, 4]
Bash
npx playwright test --shard=1/4

El número del shard se sustituiría por el valor de la matriz.

Para la auditoría profunda:

YAML
concurrency:
  group: deep-audit
  cancel-in-progress: false
  queue: max

Mantendría la concurrencia de la auditoría profunda en uno o dos jobs durante las horas de desarrollo. GitHub Actions no ofrece mediante estas opciones una reserva estricta de runners para determinados workflows; se trata de reducir la presión de la cola.

Adaptación: 3–6 horas.

Riesgo: bajo. Una consolidación excesiva podría aumentar la ruta crítica, por lo que hay que medir el equilibrio.

Fuentes: Playwright sharding, sintaxis de workflows, nueva concurrencia de GitHub, 07/05/2026.

Solución 9.2. Runner self-hosted en tu propio PC

Esta alternativa permite trasladar parte de la carga a tu hardware sin contratar runners adicionales.

Repositorio oficial: github.com/actions/runner.

Instalación:

Abrir Settings → Actions → Runners → New self-hosted runner.

Seleccionar Linux o Windows, según el entorno.

Ejecutar los comandos de instalación que proporciona GitHub.

Asignar una etiqueta como catalogue-local.

Seleccionar esa etiqueta desde el workflow de auditoría.

YAML
jobs:
  deep-audit:
    runs-on: [self-hosted, catalogue-local]

    steps:
      - uses: actions/checkout@v6

      - run: python -m pytest -n auto

      - run: npx playwright test

Preferiría un entorno Linux aislado para evitar diferencias con los runners habituales y limitaría este runner a auditorías de main y ejecuciones propias.

Distribución propuesta:

Trabajo

	

Infraestructura




PR rápidas

	

GitHub Actions




Merge Queue

	

GitHub Actions




Importación nocturna

	

GitHub Actions




Auditoría profunda

	

PC




Navegadores adicionales

	

PC

Adaptación: 2–5 horas.

Riesgo: medio. Depende de la disponibilidad y potencia del ordenador. El servicio es gratuito, pero el consumo eléctrico no es necesariamente cero.

Fuentes: GitHub: runners propios, instalación, releases del runner, consultadas el 02/12/2026. 
GitHub Docs
+1

Solución 9.3. CircleCI como infraestructura complementaria gratuita

CircleCI anuncia actualmente hasta 400.000 créditos mensuales para proyectos de código abierto en Linux, Arm y Docker.

No trasladaría toda la CI. Únicamente las auditorías que más recursos consumen.

Ejemplo de .circleci/config.yml:

YAML
version: 2.1

jobs:
  deep-audit:
    docker:
      - image: cimg/python:3.12-node

    steps:
      - checkout

      - run:
          name: Install dependencies
          command: |
            pip install -r requirements.txt
            npm ci

      - run:
          name: Full Python audit
          command: pytest

workflows:
  audits:
    jobs:
      - deep-audit:
          filters:
            branches:
              only: main

La etiqueta concreta de la imagen debe comprobarse antes de incorporarla. El ejemplo de configuración no se ha ejecutado.

Adaptación: 4–8 horas.

Riesgo: medio. Nueva plataforma, configuración adicional y elegibilidad pendiente de confirmar.

Fuentes: CircleCI Open Source, documentación de créditos, precios actuales, consultadas el 02/12/2026. 
CircleCI Docs
+2

Estado real de los runners alternativos en diciembre de 2026

Dos de las alternativas que propones ya no son viables.

Plataforma

	

Situación verificada

	

Valoración




GitHub Actions

	

20 jobs estándar simultáneos

	

Mantener




GitHub Actions ARM

	

4 vCPU, 16 GB RAM

	

Probar rendimiento




GitHub ubuntu-slim

	

1 vCPU, 5 GB RAM, 15 min por job

	

Tareas ligeras




Self-hosted

	

Gratuito como servicio

	

Recomendable




CircleCI

	

Créditos gratuitos OSS

	

Candidato




GitLab CI

	

400 minutos gratuitos ordinarios; 50.000 para OSS elegible

	

Secundario




Azure Pipelines

	

Cambios en la modalidad pública durante 2026

	

No priorizar




BuildJet

	

Servicio cerrado el 31/03/2026

	

Descartado




Cirrus CI

	

Servicio cerrado el 01/06/2026

	

Descartado

Fuentes adicionales:

BuildJet: anuncio de cierre, 06/02/2026.

Cirrus Labs: anuncio de cierre, abril de 2026.

GitLab: minutos de cómputo.

Azure Pipelines: documentación actual de paralelismo.

GitHub: especificaciones de runners.

BuildJet for GitHub Actions
+4

Elección: 9.1 + 9.2. No contrataría ni migraría todavía a otro proveedor de CI.

10. Comparativa de las 18 soluciones
Impacto/esfuerzo
Impacto
Esfuerzo
Solución
	
Horas
	
Impacto
	
Riesgo



Mergify

4.2
	

3,5

	
	

Medio




pytest-xdist

7.2
	

3,5

	
	

Bajo-medio




Cachés de dependencias

8.1
	

3,5

	
	

Bajo




Lychee con caché

8.3
	

3,5

	
	

Bajo-medio




Runner propio

9.2
	

3,5

	
	

Medio




GitHub Merge Queue

4.1
	

4,5

	
	

Medio




Consolidación de jobs

9.1
	

4,5

	
	

Bajo




pytest-testmon

7.1
	

4,5

	
	

Medio




Paths-filter

5.1
	

6

	
	

Bajo-medio




Cola propia Python

4.3
	

7

	
	

Medio-alto




Grafo propio Python

5.3
	

9

	
	

Bajo-medio




URLs afectadas

6.1
	

9

	
	

Medio




Muestreo estratificado

6.2
	

7,5

	
	

Medio-alto




CircleCI

9.3
	

6

	
	

Medio




Huella por página

6.3
	

14

	
	

Medio




Generación incremental

8.2
	

12

	
	

Medio




Nx / Turborepo

5.2
	

15

	
	

Medio




Pants / Bazel

7.3
	

25

	
	

Medio-alto

Estimaciones propias. Impacto relativo de 1 a 5. Las alternativas incompatibles no deben sumarse como si fueran mejoras independientes.
11. Arquitectura final que implantaría

Mantendría tus 40 comprobaciones, pero dejaría de tratarlas como 40 requisitos independientes que se deben repetir incondicionalmente.

Workflows propuestos

Workflow

	

Frecuencia

	

Objetivo




ci-gate.yml

	

Cada PR y merge group

	

5–15 min




catalogue-contracts.yml

	

Reutilizable desde CI

	

2–5 min




python-tests.yml

	

Reutilizable desde CI

	

2–5 min




affected-pages.yml

	

Reutilizable desde CI

	

3–8 min




search-validation.yml

	

Cambios de búsqueda

	

2–5 min




deep-audit.yml

	

Nocturno o manual

	

30–60 min




reading-catalogue-sync.yml

	

Nocturno

	

Según APIs




deploy.yml

	

Tras fusión validada

	

Según hosting

Los workflows reutilizables forman parte de la ruta crítica de ci-gate.yml; sus tiempos no se deben sumar directamente si se ejecutan en paralelo.

Presupuesto temporal de una PR de datos
10 min
Objetivo de ejecución con runners disponibles y caché caliente
Planificación hipotética del tiempo, no resultado de un benchmark. No incluye espera por runners ni descarga extraordinaria de dependencias.
12. Cómo verificar que realmente conservas la cobertura

No activaría inmediatamente la CI selectiva como única comprobación obligatoria.

Durante 7–14 días ejecutaría la nueva CI en paralelo con la antigua, registrando ambos resultados para el mismo candidato de fusión.

El criterio decisivo es el número de falsos verdes: ejecuciones en las que la CI rápida aprueba y la completa detecta un fallo que debería haber impedido la fusión.

Checklist de aceptación
0/8
P95 de PR ordinarias inferior a 15 minutos
Cero falsos verdes observados en el periodo de prueba
100 % de registros afectados pasan sus contratos
Cambios globales invalidan todos los resultados dependientes
Las eliminaciones de URLs activan comprobación de enlaces inversos
Un error o ruta desconocida activa la suite completa
Merge Queue valida el candidato real de fusión
La auditoría completa sigue ejecutándose y registra incidencias

Puedes extraer los tiempos reales de los últimos workflows con GitHub CLI. Estos comandos solo consultan información:

Bash
gh run list \
  --limit 100 \
  --json databaseId,name,status,conclusion,createdAt,startedAt,updatedAt \
  > ci-runs.json

Para inspeccionar los jobs de una ejecución concreta:

Bash
gh run view RUN_ID --json jobs > ci-jobs.json

Los indicadores que mediría son:

Indicador

	

Objetivo inicial




P50 de CI ordinaria

	

Menos de 10 min




P95 de CI ordinaria

	

Menos de 15 min




Espera P95 de runners

	

Menos de 3 min




Jobs por PR de datos

	

4–6




Falsos verdes observados

	

0




Contratos de datos afectados

	

100 %




Importaciones perdidas por concurrencia

	

0

Documentación: gh run list y gh run view, consultadas el 02/12/2026.

13. Recomendación final ordenada por impacto y esfuerzo

No implantaría las 18 soluciones. Muchas son alternativas entre sí.

Este sería mi orden de trabajo:

Orden

	

Actuación

	

Horas

	

Prioridad




1

	

Medir los jobs y detectar la ruta crítica

	

1–2

	

P0




2

	

Consolidar checks en menos jobs

	

3–6

	

P0




3

	

Clasificación por cambios y puerta única

	

4–8

	

P0




4

	

Caché de dependencias

	

2–5

	

P0




5

	

Activar pytest-xdist

	

2–5

	

P1




6

	

GitHub Merge Queue

	

3–6

	

P0




7

	

Manifiesto de páginas afectadas

	

6–12

	

P0




8

	

Lychee y caché de enlaces externos

	

2–5

	

P1




9

	

Runner propio para auditoría profunda

	

2–5

	

P1




10

	

pytest-testmon

	

3–6

	

P1




11

	

Resultados de páginas por huella

	

10–18

	

P1




12

	

Generación incremental completa

	

8–16

	

P2

Calculadora de ahorro diario de CI
PR diarias

6

Revalidaciones adicionales diarias

3

CI actual por ejecución

75 min

Nueva CI por ejecución

10 min

Tiempo acumulado actual
11.3 h/día
Tiempo acumulado propuesto
1.5 h/día
Ahorro acumulado por día
9.8 horas
No equivale directamente a tiempo de espera del usuario ni a minutos de cómputo facturados; las ejecuciones pueden solaparse.
Conclusión

Para tu arquitectura, descartaría una migración general a Nx, Turborepo, Pants o Bazel en esta fase. Añadirías complejidad antes de resolver el principal problema.

La combinación que considero más adecuada es:

GitHub Merge Queue + selector de impacto en Python + pytest-xdist + validación de páginas afectadas + caché por huella + auditoría nocturna en runner propio.

El principio debe ser que el coste de la CI crezca con la magnitud del cambio, no con el tamaño total del catálogo.

Si mañana tienes 100.000 libros, incorporar 900 debería seguir costando aproximadamente lo mismo, salvo las operaciones realmente globales del índice, las agrupaciones y los contratos.

Estado de verificación: he contrastado la documentación, las herramientas, su disponibilidad actual y varios repositorios que implementan estas técnicas. No he ejecutado los ejemplos sobre tu repositorio ni medido sus workflows reales. Las rutas propuestas, las horas de adaptación y los objetivos de rendimiento son estimaciones. Tampoco he encontrado un benchmark público idéntico a tu arquitectura que demuestre una reducción garantizada de 75 a 10 minutos sin pérdida de cobertura. Ese resultado debe acreditarse mediante la ejecución paralela descrita.

No he publicado ni modificado nada en GitHub ni en ningún otro servicio.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High