## Prompt

Ronda 20: GitHub Actions saturado. Quiero la forma más óptima del mundo de organizar la CI de un repo público con plan gratuito (límite de 20 jobs simultáneos en runners Linux estándar), sin pagar.

Datos reales medidos hoy (02/12/2026):
- Repo público: web estática generada con Python (17.291 fichas de libro, 808 autores, 18.656 URL, ~850 MB de HTML versionado en git, Pagefind). Despliegue a Cloudflare.
- 76 workflows en .github/workflows. Cada push a una PR dispara 34 jobs y gasta entre 147 y 282 minutos de runner (también las PR de datos que abre la carga nocturna automática, que solo tocan data/*.json y HTML generado).
- En 24 h: 1.000+ runs (905 de pull_request), 113 en cola a la vez. Los que más consumen: merge gate propio (45 min máx), reflow sitewide, pa11y baseline, check content indexes, CodeQL, CSP shell, Lighthouse CI, contrato de artefactos públicos, regresión visual, runtime scoping, analytics taxonomy, higiene, cross-engine smoke.
- Todos los workflows de PR ya tienen concurrency con cancel-in-progress.
- Checks obligatorios del ruleset: Required merge gate, public-artifact-contract, reflow-sitewide, pa11y-baseline, lighthouse, Compare against committed baselines. Si un workflow no arranca por filtro de rutas, el check obligatorio queda pendiente para siempre.
- Unas 15 PR abiertas a la vez; cada avance de main obliga a update-branch y repite toda la CI. La carga nocturna tarda ~75 min de CI por vuelta.

Quiero (con fuentes actuales y repos públicos que ya lo hagan):
1. Tres arquitecturas alternativas para que una PR de datos lance 3-5 jobs y una de código solo lo que toca, sin dejar checks obligatorios colgados (por ejemplo, un workflow planificador con dorny/paths-filter o tj-actions/changed-files + un único check obligatorio agregador tipo re-actors/alls-green; workflows reutilizables; merge queue de GitHub; jobs con if en vez de paths). Pros, contras y trampas reales de cada una.
2. Cómo evitar repetir toda la CI por cada avance de main (merge queue gratuita en repos públicos, "require branches up to date" desactivado con validación post-merge, rebase por lotes), y cuál encaja con una carga nocturna que fusiona sola.
3. Qué pasar a programado (semanal/nocturno sobre main) en vez de por PR, y cómo detectar regresiones igualmente (bisección automática).
4. Reutilizar el build entre jobs (artefacto único, caché por hash de entradas) para no reconstruir 17.000 páginas en cada job.
5. Runners gratuitos adicionales si existen (ARM públicos, otros proveedores con plan gratis para open source) y cuántos jobs simultáneos dan.
6. Un plan por fases con el ahorro estimado de cada una y cómo medirlo (minutos de runner por PR, cola media).

## Respuesta de GPT (modo High, búsqueda web)

ChatGPT dijo:
Ronda 20 — Rediseño de GitHub Actions para eliminar la saturación de CI

Auditoría técnica a 2 de diciembre de 2026.

La solución para tu repositorio no consiste en conseguir otros 20 runners. Consiste en dejar de necesitar 34 jobs para incorporar unos cientos de libros a una web cuyo código no ha cambiado.

He encontrado precedentes directamente aplicables en repositorios públicos como FastAPI, pip, Home Assistant y PRQL. Utilizan distintas combinaciones de detección de cambios, ejecución condicional, agregación de resultados y separación de pruebas exhaustivas.

Además, hay un detalle decisivo confirmado en la documentación de GitHub: la merge queue está disponible gratuitamente para repositorios públicos pertenecientes a organizaciones, pero no para repositorios públicos de cuentas personales. Puedes plantearte transferir el repositorio a una organización gratuita para habilitarla. 
GitHub Docs
+1

1. Objetivo de optimización

Partiendo de las mediciones que has facilitado, establecería estos objetivos:

Jobs por PR de datos
3–5
Actualmente: 34

Reducción del 85–91 %

Minutos de runner por PR de datos
8–20
Actualmente: 147–282

Objetivo de reducción: 86–97 %

Tiempo transcurrido de CI de datos
5–12 min
Actualmente: ~75 minutos
Checks obligatorios del ruleset
1
Actualmente: 6

Estas son metas de ingeniería, no resultados medidos todavía en tu repositorio.

Con 15 PR abiertas, una sola ronda completa de validaciones puede generar actualmente 510 jobs. Con cuatro jobs por PR serían únicamente 60.

Minutos acumulados de runner por PR de datos
Escenario central estimado frente a las mediciones actuales

CI actual

214.5 min

CI selectiva

45 min

CI selectiva + build compartido

20 min

CI incremental optimizada

10 min

Los tres escenarios optimizados son proyecciones pendientes de validar.
2. Tres arquitecturas posibles

Arquitectura

	

Jobs por PR de datos

	

Implantación

	

Valoración




A. Planificador central + agregador

	

3–5

	

Media

	

La que implantaría




B. Workflows reutilizables bajo un orquestador

	

3–5

	

Media-alta

	

Mejor mantenimiento a largo plazo




C. Workflows actuales con jobs condicionales

	

3–6 efectivos

	

Baja-media

	

Solución de transición

A. Planificador central y un único check obligatorio

Un workflow analiza los archivos modificados, determina qué pruebas corresponden y ejecuta exclusivamente esas pruebas. Un último job comprueba los resultados.

Arquitectura propuesta para una PR

Repositorios públicos que ya utilizan este patrón:

Repositorio

	

Implementación comprobada




FastAPI — build-docs.yml

	

dorny/paths-filter + re-actors/alls-green




pip — ci.yml

	

Planificador determine-changes




Home Assistant — ci.yaml

	

Selección de integraciones afectadas




PRQL — tests.yaml

	

Pruebas selectivas y ejecución completa nocturna

Código público consultado el 02/12/2026. 
GitHub
+3

FastAPI es especialmente interesante: tiene un job final, docs-all-green, cuya función es precisamente servir de protección de rama.

Implementación adaptada a tu repositorio

Crearía .github/workflows/ci.yml, sin filtros paths en el disparador.

El siguiente esqueleto produce cuatro jobs efectivos para una PR exclusivamente de catálogo y cinco para una PR que requiera también las pruebas de código.

YAML
name: CI

on:
  pull_request:
    branches: [main]
  merge_group:
    types: [checks_requested]
  workflow_dispatch:

permissions:
  contents: read
  pull-requests: read

concurrency:
  group: ci-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true

jobs:
  plan:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    outputs:
      data_only: ${{ steps.plan.outputs.data_only }}

    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 2

      - name: Determine affected checks
        id: plan
        env:
          BASE_SHA: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
        run: python scripts/ci/plan.py

  catalogue:
    needs: plan
    runs-on: ubuntu-latest
    timeout-minutes: 15

    steps:
      - uses: actions/checkout@v7
      - run: bash scripts/ci/catalogue.sh

  public-artifacts:
    needs: plan
    runs-on: ubuntu-latest
    timeout-minutes: 15

    steps:
      - uses: actions/checkout@v7
      - run: bash scripts/ci/public-artifacts.sh

  code:
    needs: plan
    if: needs.plan.outputs.data_only != 'true'
    runs-on: ubuntu-latest
    timeout-minutes: 30

    steps:
      - uses: actions/checkout@v7
      - run: bash scripts/ci/code-tests.sh

  gate:
    name: Required Gate
    if: ${{ always() }}
    needs: [plan, catalogue, public-artifacts, code]
    runs-on: ubuntu-latest
    timeout-minutes: 3

    steps:
      - uses: re-actors/alls-green@v1.3.0
        with:
          jobs: ${{ toJSON(needs) }}
          allowed-skips: ${{ needs.plan.result == 'success' && needs.plan.outputs.data_only == 'true' && 'code' || '' }}

Las rutas de los scripts son propuestas: hay que conectar las comprobaciones que ya tienes, no sustituirlas por scripts vacíos. El YAML sigue los patrones documentados, pero no se ha ejecutado en tu repositorio.

Clasificación de cambios: el punto crítico

Puedes utilizar dorny/paths-filter o tj-actions/changed-files. No obstante, para tu catálogo prefiero un pequeño planificador Python propio, porque permite clasificar conservadoramente los cambios sin depender de una enorme expresión de filtros.

scripts/ci/plan.py:

Python
Ejecutar


import os
import subprocess
from pathlib import PurePosixPath




def git(*args):
    return subprocess.check_output(
        ["git", *args]
    )




def is_generated_data(path):
    p = PurePosixPath(path)


    # Ajustar exclusivamente a las rutas generadas reales.
    if p.parts and p.parts[0] == "data":
        return p.suffix == ".json"


    generated = ("libros/", "autores/", "pagefind/")


    if path.startswith(generated):
        return True


    return path in {"sitemap.xml"}




base = os.environ.get("BASE_SHA", "")
data_only = False


if base:
    subprocess.run(
        ["git", "fetch", "--depth=1", "origin", base],
        check=True,
    )



La lógica debe ser conservadora: cualquier archivo desconocido activa la CI de código. También se incluyen archivos eliminados y los dos extremos de un renombrado.

Antes de adoptarlo, reduciría las rutas permitidas a las carpetas realmente generadas. No daría por hecho que cualquier JSON bajo data/ es inocuo: puede contener configuración que afecte al runtime.

Más adelante, añadiría salidas independientes como python, templates, css, javascript, search, workflow y deploy.

Ventajas: un único punto de entrada, fácil de auditar, sin checks permanentemente pendientes y con una gran reducción de arranques de runners.

Inconveniente: hay que mantener correctamente el mapa de dependencias entre archivos y pruebas.

Fuentes: GitHub: jobs condicionales y alls-green, consultados el 02/12/2026. 
GitHub Docs
+1

B. Orquestador con workflows reutilizables

Es una evolución de la arquitectura anterior que permite conservar la mayor parte del trabajo realizado en tus 76 workflows.

Organización propuesta:

Texto sin formato
.github/
├── workflows/
│   ├── ci.yml
│   ├── reusable-catalogue.yml
│   ├── reusable-build.yml
│   ├── reusable-python.yml
│   ├── reusable-frontend.yml
│   ├── reusable-browser.yml
│   ├── reusable-contracts.yml
│   ├── nightly-audit.yml
│   ├── weekly-audit.yml
│   ├── post-merge.yml
│   └── deploy.yml
└── actions/
    ├── setup-project/
    └── setup-browser/

scripts/ci/
├── plan.py
├── catalogue.sh
├── public-artifacts.sh
└── code-tests.sh

Cada workflow reutilizable se declara así:

YAML
name: Reusable catalogue tests

on:
  workflow_call:

jobs:
  validate:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v7
      - run: bash scripts/ci/catalogue.sh

Y el orquestador lo invoca:

YAML
catalogue:
  needs: plan
  uses: ./.github/workflows/reusable-catalogue.yml

Lo importante es eliminar los disparadores pull_request independientes de los workflows migrados. De lo contrario, tendrías la CI nueva ejecutándose junto a la antigua.

Las acciones compuestas (composite actions) permiten combinar varios pasos dentro del mismo runner. Los workflows reutilizables, por sí solos, no reducen el número de runners si cada uno continúa conteniendo muchos jobs.

Fuente oficial: GitHub — Reusing workflow configurations, consultada el 02/12/2026. 
GitHub Docs
+1

Ventaja: conserva tus herramientas, pruebas y conocimientos acumulados.

Inconveniente: una migración algo más laboriosa y mayor necesidad de controlar dependencias, artefactos y nombres de checks.

Es la arquitectura definitiva que utilizaría.

C. Mantener los workflows actuales con ejecución condicional

Es la alternativa de transición si no quieres reorganizar toda la CI de golpe.

GitHub distingue expresamente estas dos situaciones:

Forma de omitir una prueba

	

Resultado del check




on.pull_request.paths

	

Puede quedar pendiente indefinidamente




jobs.test.if falso

	

Job omitido; no bloquea la fusión




steps.test.if falso

	

Arranca el runner, aunque no haga el test




Agregador sin always()

	

Puede omitirse tras fallar una dependencia




Agregador con always() y resultados evaluados

	

Puede bloquear correctamente la PR

Esto está confirmado en la documentación de resolución de problemas de checks obligatorios de GitHub. 
GitHub Enterprise Cloud Docs
+1

El problema de mantener 34 workflows independientes es que cada uno necesita conocer si los cambios le afectan. Si cada workflow arranca su propio runner para comprobarlo, estarías reproduciendo buena parte del problema.

Por eso usaría esta opción únicamente como transición: agrupar las pruebas en unos pocos workflows, ejecutar un planificador compartido por los jobs de cada grupo y desactivar los restantes progresivamente.

Cómo cambiar el ruleset sin bloquear todas las PR

Introducir el nuevo workflow CI mientras continúan funcionando los anteriores.

Ejecutarlo sobre una PR de datos y otra de código.

Provocar deliberadamente el fallo de una prueba y comprobar que Required Gate falla.

Añadir Required Gate a los checks obligatorios del ruleset.

Retirar los seis checks anteriores de la lista de obligatorios, después de comprobar que su cobertura equivalente está activa.

Retirar los disparadores de PR duplicados.

Así no queda ningún intervalo en el que las fusiones carezcan de validación.

3. Eliminar las repeticiones de CI provocadas por avances de main

Este es probablemente el segundo mayor desperdicio de recursos de tu sistema.

Con 15 PR abiertas, si fusionas una y actualizas las otras 14, después fusionas otra y actualizas las 13 restantes, puedes generar hasta 105 rondas adicionales de CI.

En el peor caso teórico, incluyendo las validaciones iniciales:

120 rondas de CI.

4.080 ejecuciones de jobs.

17.640–33.840 minutos acumulados de runner.

No afirmo que actualmente se alcance ese máximo, pero explica por qué el sistema escala tan mal.

Opción A. Merge queue nativa de GitHub

Es la mejor solución estructural si quieres validar los cambios combinados antes de introducirlos en main.

Funcionamiento de la cola de fusión
Las ramas originales de las PR no necesitan actualizarse continuamente. GitHub valida combinaciones temporales de cambios.

Configuración que utilizaría inicialmente:

Parámetro

	

Valor




Organización

	

GitHub Free




Repositorio

	

Público




Build concurrency

	

2




Minimum PRs to merge

	

1




Maximum PRs to merge

	

5




Status check timeout

	

45 minutos




Only merge non-failing PRs

	

Activado inicialmente




Método de fusión

	

Squash

Pasos:

Crear una organización gratuita en github.com/organizations/plan.

Transferir el repositorio mediante Settings → General → Transfer ownership.

Comprobar las conexiones con Cloudflare, las aplicaciones de GitHub y las automatizaciones que dependan del propietario del repositorio.

Activar Require merge queue en el ruleset de main.

Añadir merge_group al workflow obligatorio, como en el YAML anterior.

Cambiar el proceso de fusión automática para utilizar:

Bash
gh pr merge "$PR_NUMBER" --auto

GitHub CLI admite la incorporación de PR a la cola mediante este comando. 
GitHub Docs
+1

La cola no garantiza que cinco PR equivalgan a una única ejecución de CI: puede generar varias combinaciones especulativas y repetirlas si alguna falla. Su ventaja principal es eliminar la cascada de actualizaciones manuales de ramas.

Documentación:

Managing a merge queue — GitHub, consultada el 02/12/2026. Disponibilidad general anunciada el 12/07/2023. 
GitHub Changelog
+1

Transferring a repository — GitHub, consultada el 02/12/2026. 
GitHub Docs

Si utilizas GitHub Pages para alojar portadas, comprueba especialmente esa integración antes de transferir nada: GitHub no redirige automáticamente las direcciones de Pages asociadas al repositorio transferido.

Opción B. Desactivar la actualización obligatoria de ramas

Es la modificación que probaría primero, porque no requiere trasladar el repositorio.

En:

Texto sin formato
Settings
  → Rules
  → Rulesets
  → main
  → Require status checks to pass
  → Require branches to be up to date before merging

Desactivar únicamente la última opción.

Mantener activado Required Gate y los restantes requisitos necesarios.

Esto permite fusionar una PR correctamente validada aunque main haya avanzado, siempre que sea fusionable y cumpla los demás requisitos. No obliga a repetir la CI solo porque otra PR haya entrado antes.

Compensaría el cambio con:

Validación rápida del nuevo commit de main.

Despliegue condicionado al éxito de esa validación.

Conservación del último despliegue correcto si main falla.

Pausa de las fusiones automáticas de datos mientras main esté en rojo.

Auditoría nocturna exhaustiva.

GitHub denomina a estas dos configuraciones de checks obligatorios strict y loose. La segunda reduce las reconstrucciones, aunque no comprueba por sí sola todas las interacciones con cambios fusionados posteriormente. 
GitHub Docs
+1

Opción C. Mergify o integración por lotes

Mergify dispone de cola de fusión y anuncia un plan gratuito para proyectos de código abierto.

Su tarifa actual, consultada el 02/12/2026, incluye Merge Queue y herramientas de análisis de CI. 
Mergify
+1

Es una alternativa para mantener el repositorio personal. La elegibilidad concreta de tu proyecto y las funciones de agrupación disponibles no las he comprobado con una instalación real.

También puedes evitar incorporar un proveedor adicional implementando una integración por lotes:

Texto sin formato
Recoger cambios de datos pendientes
    ↓
Generar una rama de integración
    ↓
Consolidar el catálogo y sus índices
    ↓
Abrir una única PR de datos
    ↓
Ejecutar cuatro jobs
    ↓
Fusionar
    ↓
Validar main
    ↓
Desplegar

No actualizaría todas las PR abiertas mediante un bot. Actualizaría exclusivamente la rama que esté a punto de fusionarse, si resulta necesario.

¿Cuál elegir para tu carga nocturna?

Opción

	

CI repetida

	

Validación combinada antes de fusionar

	

Cambio de infraestructura




Merge queue nativa

	

Baja

	

Sí

	

Organización gratuita




Ruleset sin actualización obligatoria

	

Muy baja

	

No garantizada

	

Ninguno




Mergify

	

Baja

	

Sí, según configuración

	

Aplicación externa




PR única de datos por lote

	

Muy baja

	

Sí, dentro del lote

	

Cambiar generador nocturno

Mi orden sería:

Primero: CI selectiva + actualización de ramas no obligatoria + PR de datos consolidada.

Después: merge queue nativa si necesitas garantías de integración antes de cada fusión.

No trasladaría el repositorio únicamente para resolver un problema que probablemente desaparecerá en gran medida al reducir la CI a cuatro jobs.

4. Qué pruebas conservar por PR y cuáles trasladar a programado

No eliminaría herramientas. Cambiaría su frecuencia y alcance.

Comprobación actual

	

PR datos

	

PR código relacionado

	

Programado




Required merge gate

	

Versión ligera

	

Sí

	

—




Public artifact contract

	

Incremental

	

Completo según cambios

	

Completo nocturno




Check content indexes

	

Sí

	

Si afecta al catálogo

	

Completo nocturno




Reflow sitewide

	

Muestra de páginas

	

CSS y plantillas

	

Nocturno completo




pa11y baseline

	

Páginas afectadas

	

Frontend y plantillas

	

Nocturno completo




Lighthouse CI

	

No, salvo cambios relevantes

	

CSS, JS y plantillas

	

Nocturno




CodeQL

	

No

	

Código analizable

	

Semanal




CSP shell

	

Contrato ligero

	

Cambios de CSP, HTML o JS

	

Nocturno




Regresión visual

	

No, salvo cambios sensibles

	

Diseño y plantillas

	

Semanal




Runtime scoping

	

No

	

JavaScript y runtime

	

Semanal




Analytics taxonomy

	

Datos relacionados

	

Código de analítica

	

Semanal




Higiene

	

Archivos modificados

	

Archivos modificados

	

Semanal completo




Cross-engine smoke

	

No

	

Frontend relevante

	

Nocturno




Enlaces externos

	

No

	

Según cambios

	

Semanal




Pagefind

	

Integridad y búsquedas de muestra

	

Motor de búsqueda

	

Nocturno completo

La regla es sencilla: validación incremental inmediata y validación exhaustiva periódica.

PRQL ya utiliza esta estrategia, con selección de componentes afectados y ejecución nocturna completa. Puedes consultar su workflow real de pruebas. 
GitHub

Pruebas que nunca quitaría de una PR de catálogo

Aunque solo incorpores libros, los nuevos datos pueden romper el HTML, los índices o el proceso de generación.

Agruparía las pruebas imprescindibles en dos runners:

Runner 1: datos

	

Runner 2: publicación




JSON válido

	

HTML modificado




Esquema de libros y autores

	

URL canónicas




ISBN duplicados

	

Sitemap




Campos obligatorios

	

Enlaces internos




Referencias libro-autor

	

Integridad de Pagefind




Coherencia de categorías

	

Muestra de páginas en navegador




Eliminaciones inesperadas

	

Accesibilidad de páginas nuevas

Junto con el planificador y el agregador, son cuatro jobs.

Para las pruebas visuales, elegiría muestras deterministas y casos extremos: títulos muy largos, caracteres especiales, libros sin portada, autores con muchas publicaciones y páginas cuyo contenido haya aumentado considerablemente.

Calendario de ejecución propuesto

Auditorías y carga de catálogo

Horario local de invierno

00:17

Carga nocturna

Recogida y generación de datos

02:17

Ventana de integración

PR consolidada, CI y fusión

05:43

Auditoría nocturna

Sobre main después de la carga

Dom. 08:23

Auditoría semanal

CodeQL, visuales, higiene y pruebas completas

Son horas propuestas, no tus horarios actuales. La auditoría nocturna debería comprobar que la carga ha finalizado; no depender únicamente de que normalmente termine antes de las 05:43.

En UTC, para el horario de invierno:

YAML
on:
  schedule:
    - cron: '43 4 * * *'
  workflow_dispatch:

Y la semanal:

YAML
on:
  schedule:
    - cron: '23 7 * * 0'
  workflow_dispatch:
Detectar regresiones automáticamente mediante bisección

Si la auditoría completa detecta una regresión, no hace falta volver a validar manualmente todas las PR.

Implementaría git bisect run, conservando un registro del último commit que superó cada tipo de auditoría.

Bash
#!/usr/bin/env bash
set -euo pipefail

GOOD_SHA="$1"
BAD_SHA="$2"

git merge-base --is-ancestor "$GOOD_SHA" "$BAD_SHA"

HARNESS="$(mktemp)"

cp scripts/ci/regression-probe.sh "$HARNESS"
chmod +x "$HARNESS"

trap 'git bisect reset; rm -f "$HARNESS"' EXIT

git bisect start "$BAD_SHA" "$GOOD_SHA"
git bisect run bash "$HARNESS"

git bisect log > /tmp/bisect-result.txt

El script regression-probe.sh debe devolver:

Código de salida

	

Interpretación




0

	

Commit correcto




1

	

Regresión reproducida




125

	

No se puede evaluar ese commit

El procedimiento debe comprobar que el commit bueno realmente pasa la prueba y que el malo reproduce el fallo antes de empezar. También conviene utilizar una prueba reducida que reproduzca la regresión, no lanzar los 34 jobs en cada iteración.

Con 64 commits candidatos y una regresión determinista, normalmente bastarían unas seis pruebas de bisección, sin contar la comprobación inicial de extremos.

La incidencia automática debería incluir el commit sospechoso, las pruebas fallidas, el último commit correcto y los logs.

Fuente oficial: Git — git bisect, consultada el 02/12/2026. 
git-bisect Documentation

5. Reutilizar el build: generar la web una sola vez

Con 850 MB de HTML ya versionado en Git, distinguiría dos tipos de ejecución.

PR de datos: validar el HTML generado que ya contiene el commit. No reconstruirlo independientemente en cada job.

PR de código: generar la web una sola vez y compartir el resultado con todas las pruebas dependientes.

Modelo ineficiente

Cuatro reconstrucciones

Modelo optimizado

Una reconstrucción
5.1. Artefacto compartido
YAML
jobs:
  build:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v7

      - uses: actions/setup-python@v6
        with:
          python-version: '3.12'

      - run: bash scripts/ci/build.sh

      - name: Package website
        run: tar -I 'zstd -3 -T0' -cf site.tar.zst dist/

      - uses: actions/upload-artifact@v7
        with:
          name: website
          path: site.tar.zst
          compression-level: 0
          retention-days: 1

  browser-tests:
    needs: build
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v7

      - uses: actions/download-artifact@v4
        with:
          name: website

      - run: tar --zstd -xf site.tar.zst

      - run: bash scripts/ci/browser-tests.sh

Las rutas dist/ y los scripts son orientativos.

Comprimiría la web en un único archivo tar.zst, en lugar de subir y descargar individualmente miles de HTML. Mediría el tamaño resultante antes de utilizarlo sistemáticamente, así como el consumo de almacenamiento de Actions.

Desde el 26/02/2026, GitHub admite también artefactos sin la capa adicional de ZIP mediante upload-artifact@v7 y archive: false.

Fuentes:

GitHub Actions — Workflow artifacts. 
GitHub Docs

GitHub — Upload Artifact. 
actions/upload-artifact · GitHub

Changelog — Non-zipped artifacts, 26/02/2026. 
GitHub Changelog

5.2. Caché por hash de entradas

Una caché completa no debe depender únicamente del SHA del commit. Un cambio en el README no debería invalidar la web generada.

La clave debe incluir todas las entradas reales del generador:

YAML
- name: Restore build
  id: build-cache
  uses: actions/cache@v4
  with:
    path: dist/
    key: site-v3-${{ runner.os }}-${{ runner.arch }}-${{ hashFiles('data/**/*.json', 'templates/**', 'scripts/**/*.py', 'assets/**', 'requirements*.txt', 'pyproject.toml', 'package-lock.json') }}

- name: Build website
  if: steps.build-cache.outputs.cache-hit != 'true'
  run: bash scripts/ci/build.sh

Hay que completar el listado con las configuraciones, dependencias y demás archivos que realmente condicionen la salida.

El problema es que, en tu caso, incorporar libros cambia los JSON todas las noches. Por tanto, la caché del build completo tendrá poca reutilización entre cargas distintas.

La optimización verdaderamente importante es la siguiente.

5.3. Generador incremental por huella de cada página

Asignaría un hash a las entradas de cada página individual.

Python
Ejecutar
import hashlib
import json




def page_fingerprint(book, dependencies):
    payload = {
        "book": book,
        "dependencies": dependencies,
    }


    encoded = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")


    return hashlib.sha256(encoded).hexdigest()

El manifiesto del generador podría tener esta estructura:

JSON
{
  "schema_version": 1,
  "pages": {
    "/libros/isbn-9780000000000/": {
      "input_hash": "...",
      "output_hash": "..."
    },
    "/autores/autor-ejemplo/": {
      "input_hash": "...",
      "output_hash": "..."
    }
  }
}

Cada ejecución compara las huellas anteriores y regenera únicamente:

Libros nuevos, modificados o eliminados.

Autores cuyo catálogo o información cambie.

Categorías e índices afectados.

Páginas con recomendaciones relacionadas modificadas.

Sitemap, navegación y otros índices globales necesarios.

Pagefind requeriría su propio tratamiento; no asumiría que su índice admite actualizaciones parciales sin verificarlo.

La auditoría nocturna reconstruiría la web completa y compararía sus resultados normalizados con los del generador incremental.

Con 200 libros nuevos sobre 17.291 existentes, solo estarías añadiendo un 1,16 % al catálogo de libros. No tiene sentido regenerar automáticamente el otro 98,84 % si sus dependencias no han cambiado.

La documentación de actions/cache y la referencia de caché de GitHub confirman también una particularidad importante: una caché creada en una PR no se comparte automáticamente con todas las demás PR ni con main. Mantendría las cachés reutilizables principales desde main. 
GitHub
+1

6. Runners adicionales gratuitos: opciones reales en diciembre de 2026

Proveedor

	

Jobs simultáneos

	

Capacidad gratuita

	

Recomendación




GitHub Actions x64

	

20

	

Ejecución estándar en repos públicos

	

Principal




GitHub Actions ARM64

	

Compartidos con los 20

	

Ejecución estándar en repos públicos

	

Pruebas ARM




CircleCI Free

	

30

	

Hasta 400.000 créditos/mes para OSS

	

Mejor complemento




GitLab for Open Source

	

Sin cifra verificada

	

50.000 minutos/mes

	

Alternativa




Azure Pipelines

	

1 en plan privado gratuito

	

1.800 minutos/mes

	

Descartaría




Self-hosted propio

	

Según hardware

	

Sin coste de runner de GitHub

	

Complementario

GitHub ARM64: no añade otros 20 runners

GitHub ofrece actualmente runners ARM64 públicos con 4 CPU y 16 GB de RAM.

YAML
runs-on: ubuntu-24.04-arm

También aparecen documentados ubuntu-22.04-arm y ubuntu-26.04-arm.

Sin embargo, la documentación establece un límite total de 20 jobs simultáneos para los runners estándar del plan Free. No identifica una bolsa adicional independiente de 20 runners ARM.

Mover los tests de Python a ARM no duplica automáticamente tu capacidad.

Fuentes, consultadas el 02/12/2026:

GitHub — Actions limits. 
GitHub Docs

GitHub — Hosted runners. 
GitHub Docs

Hay además una posibilidad interesante: GitHub indica expresamente que su equipo de soporte puede aumentar los límites de concurrencia.

Puedes solicitarlo desde support.github.com, aportando las mediciones de saturación de tu repositorio público. No he verificado que concedan ampliaciones a tu caso particular ni que la aprobación sea automática.

CircleCI: el proveedor externo que probaría

CircleCI anuncia actualmente:

Concurrencia Free
30 jobs
Créditos open source
400.000
Al mes
Equivalencia Docker Small
80.000 min
Al mes, hasta
Precio
0 €

Fuentes oficiales: CircleCI Pricing y CircleCI Open Source, consultadas el 02/12/2026. 
CircleCI
+2

La elegibilidad de tu web para la asignación especial de créditos open source está pendiente de comprobar.

Pasos de integración:

Acceder a app.circleci.com.

Conectar GitHub.

Seleccionar el repositorio.

Crear .circleci/config.yml.

Trasladar inicialmente pruebas programadas que no bloqueen las PR.

Comprobar el consumo y la concurrencia real desde el panel.

Ejemplo de configuración inicial:

YAML
version: 2.1

jobs:
  full-audit:
    docker:
      - image: cimg/python:3.12

    resource_class: medium

    steps:
      - checkout

      - run:
          name: Install dependencies
          command: pip install -r requirements.txt

      - run:
          name: Full catalogue audit
          command: bash scripts/ci/full-audit.sh

workflows:
  main-audit:
    jobs:
      - full-audit:
          filters:
            branches:
              only: main

Este ejemplo ejecuta la auditoría con los cambios de main. Para hacerla exclusivamente nocturna, configuraría un disparador programado desde CircleCI y adaptaría el workflow a ese tipo de pipeline.

CircleCI también publica estados en GitHub. 
CircleCI Docs
+1

Podrías disponer teóricamente de 20 jobs en GitHub y otros 30 en CircleCI. Son sistemas separados, no una ampliación directa de los runners de GitHub Actions.

GitLab for Open Source

El programa oficial ofrece 50.000 minutos mensuales de cómputo a proyectos que cumplan sus criterios de admisión.

GitLab Community Programs

GitLab Hosted Linux Runners

Documentación consultada el 02/12/2026. 
GitLab Docs
+1

No he encontrado una cifra oficial suficientemente clara que garantice una concurrencia concreta de runners alojados para ese programa. No lo utilizaría como primera opción sin medirla.

Azure Pipelines: información anterior que ha quedado obsoleta

Muchas comparativas siguen recomendando Azure DevOps por sus antiguos diez jobs gratuitos para proyectos públicos.

Microsoft anunció el 30 de abril de 2026 la retirada de los proyectos públicos. Ya no permite crear nuevos proyectos de ese tipo y en 2027 los existentes pasarán a privados.

Por tanto, no es una buena solución nueva para tu catálogo.

Fuente: Microsoft — Public projects retirement in Azure DevOps. 
Microsoft Learn
+1

7. Plan de implantación por fases

Prioridad

	

Fase

	

Resultado esperado




P0

	

Registrar consumo actual

	

Línea base fiable




P0

	

Planificador + check agregador

	

34 → 4–5 jobs de datos




P0

	

Retirar actualización obligatoria

	

Eliminar cascadas de CI




P0

	

Consolidar PR nocturnas

	

Menos fusiones y despliegues




P1

	

Trasladar auditorías completas a programado

	

Menor saturación diurna




P1

	

Build compartido

	

Eliminar reconstrucciones duplicadas




P1

	

Generación incremental

	

Regenerar solo páginas afectadas




P2

	

Merge queue

	

Integración combinada antes de fusionar




P2

	

CircleCI

	

Capacidad independiente




P2

	

Bisección automática

	

Localizar regresiones

Ahorro estimado por fase

Los siguientes son escenarios acumulados. No deben sumarse sus porcentajes entre sí.

Estado

	

Minutos de runner por PR de datos

	

Ahorro sobre escenario central actual




Actual

	

214,5

	

—




CI selectiva

	

35–60

	

72–84 %




Auditorías programadas

	

20–35

	

84–91 %




Build compartido

	

12–25

	

88–94 %




Generación incremental

	

8–20

	

91–96 %

La reducción de actualizaciones de ramas proporciona un ahorro adicional en el número de veces que se ejecuta la CI, no necesariamente en la duración de cada ejecución.

Simulador de capacidad
PR de datos al día

15

Ejecuciones actuales por PR

3

Minutos actuales por ejecución

215

Minutos optimizados por ejecución

15

Consumo actual diario
9675 min
Consumo optimizado diario
225 min
Ahorro estimado
97.7 %
Capacidad diaria de 20 runners liberada
32.8 %
Actual
Optimizado
Simulación de PR de datos con una sola ejecución optimizada por PR. No incluye auditorías programadas, despliegues ni otros workflows.
8. Cómo medir si realmente está funcionando

Crearía un informe diario de rendimiento de CI, ejecutado localmente o desde un único workflow pequeño.

Métricas imprescindibles

Métrica

	

Actual

	

Objetivo




Jobs efectivos por PR de datos

	

34

	

3–5




Minutos de runner por PR de datos

	

147–282

	

8–20




Duración de CI nocturna

	

~75 min

	

5–12 min




Pico de cola observado

	

113

	

Menos de 20




Espera mediana de job

	

Por medir

	

Menos de 30 s




Espera p95

	

Por medir

	

Menos de 2 min




Builds completos por validación

	

Por medir

	

Máximo 1




Checks obligatorios

	

6

	

1




Ejecuciones canceladas

	

Por medir

	

Tendencia descendente




Regresiones escapadas a main

	

Por medir

	

0 críticas

Extraer los datos reales con GitHub CLI

Desde el directorio del repositorio:

Bash
gh api --paginate \
  "repos/{owner}/{repo}/actions/runs?event=pull_request&per_page=100" \
  --jq '.workflow_runs[] | {
    id,
    name,
    head_sha,
    created_at,
    run_started_at,
    run_attempt,
    conclusion
  }' > ci-runs.jsonl

Para obtener los jobs de una ejecución concreta:

Bash
RUN_ID=123456789

gh api --paginate \
  "repos/{owner}/{repo}/actions/runs/$RUN_ID/jobs?filter=all&per_page=100" \
  --jq '.jobs[] | {
    id,
    name,
    conclusion,
    started_at,
    completed_at
  }'

Cálculo de minutos acumulados:

Python
Ejecutar
from datetime import datetime




def parse_date(value):
    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )




def runner_minutes(jobs):
    return sum(
        (
            parse_date(job["completed_at"])
            - parse_date(job["started_at"])
        ).total_seconds() / 60
        for job in jobs
        if job.get("started_at")
        and job.get("completed_at")
        and job.get("conclusion") != "skipped"
    )

Agruparía las ejecuciones por PR y commit, incluyendo los intentos cancelados que ya consumieron tiempo de runner.

Con más de 1.000 runs diarios, conviene consultar la API por ventanas temporales pequeñas y deduplicar por identificador. No descargaría todo el historial cada noche.

Para medir con precisión la cola de cada job, utilizaría los eventos webhook workflow_job con sus estados queued, in_progress y completed. Con ellos puedes reconstruir tanto el número de jobs pendientes en cada momento como la espera individual, sin confundir el tiempo de dependencia entre jobs con la espera de un runner.

Fuentes oficiales, consultadas el 02/12/2026:

GitHub REST API — Workflow runs. 
GitHub Docs
+1

GitHub REST API — Workflow jobs. 
GitHub Docs

GitHub — Webhook events. 
GitHub Docs

9. Herramientas y repositorios que incorporaría

Herramienta

	

Función

	

Repositorio




paths-filter

	

Detección de cambios

	

GitHub




alls-green

	

Agregador obligatorio

	

GitHub




actionlint

	

Validación de workflows

	

GitHub




changed-files

	

Detección alternativa

	

GitHub




actions/cache

	

Caché de dependencias y builds

	

GitHub




upload-artifact

	

Distribución del build

	

GitHub




download-artifact

	

Recuperación del build

	

GitHub




Git bisect

	

Localización de regresiones

	

Documentación




Mergify

	

Cola de fusión alternativa

	

Web




CircleCI

	

Capacidad de CI independiente

	

Web

Las herramientas principales se han contrastado con sus repositorios o documentación pública. No he realizado una prueba independiente de todas sus versiones ni de su integración con tu proyecto.

10. Arquitectura definitiva que montaría

Mi decisión sería mantener GitHub Actions como infraestructura principal, convertir los workflows independientes en módulos reutilizables y separar completamente la validación del catálogo de la validación del software.

No empezaría instalando más herramientas ni contratando infraestructura.

Los tres cambios de mayor impacto son:

Un único check obligatorio con un planificador central.

Dejar de actualizar automáticamente todas las ramas cuando avanza main.

Una única PR consolidada de datos por ciclo de carga.

Después optimizaría el generador incremental y compartiría el build.

Veredicto

Tu problema no es que GitHub Actions tenga solamente 20 runners. Es que estás tratando cada actualización del catálogo como si fuera una modificación integral del software que lo genera.

Con la arquitectura adecuada, una web de 17.000 libros puede continuar creciendo hasta 50.000 o 100.000 sin que el número de jobs por actualización tenga que aumentar proporcionalmente.

El objetivo razonable es reducir el consumo de CI de datos entre un 90 y un 96 %, además de eliminar buena parte de las ejecuciones repetidas.

Queda pendiente la comprobación específica de tus 76 workflows, el grafo real de dependencias del generador y los tiempos individuales de cada prueba. No he inspeccionado ni modificado tu repositorio en esta ronda. Los ejemplos de código son propuestas de implantación basadas en documentación y patrones públicos verificados; los ahorros son estimaciones que deben contrastarse con las métricas indicadas.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High
