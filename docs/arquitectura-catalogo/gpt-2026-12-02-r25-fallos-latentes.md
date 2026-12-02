ChatGPT dijo:
1. Diez fallos latentes de la carga nocturna

Snapshot auditado: main — commit 8226539352, del 2 de diciembre de 2026, a las 17:53 (Madrid).

He leído los scripts principales, los tres workflows indicados, el publicador compartido del radar y los archivos de pruebas más directamente relacionados. Excluyo los cinco problemas que ya has corregido.

Las probabilidades son estimaciones técnicas para los próximos 30 días, no frecuencias calculadas a partir de un histórico de incidencias. Las pruebas propuestas no se han ejecutado.

Prioridad

	

Fichero y línea

	

Condición que lo dispara

	

Efecto

	

Prob. 30 días




P0 · 01

	

publish-radar-refresh.py:328–338

	

Deploy cancelado seguido de un cron verde que omitió el despliegue

	

Falso positivo de publicación

	

20–40 %




P0 · 02

	

refresh-reading-catalogue.py:1019–1034

	

Falla pr create después de cerrar la PR anterior

	

Rama con datos sin PR que la recupere

	

10–25 %




P0 · 03

	

refresh-reading-catalogue.py:564–566

	

Falla definitivamente follow_main() tras consultar las fuentes

	

Se pierde el trabajo de ingesta no guardado

	

10–25 %




P1 · 04

	

publish-radar-refresh.py:289–325

	

gh api no termina por un problema de conexión

	

El sondeo ignora su propio plazo

	

10–25 %




P1 · 05

	

publish-reading-refresh.py:261–269

	

update-branch devuelve 202 antes de actualizar la cabeza

	

CI iniciada sobre SHA obsoleto

	

10–20 %




P1 · 06

	

refresh-reading-catalogue.py:376–391

	

PR pendiente por timeout, sin checkpoints adicionales

	

La cadena nocturna se detiene

	

10–20 %




P1 · 07

	

git_estado.py:64–88

	

Una fase prepara un archivo nuevo en el índice y después falla

	

Rollback incompleto del índice Git

	

5–15 %




P1 · 08

	

refresh-reading-catalogue.py:185–190

	

Se elimina por completo un fichero fuente versionado

	

El checkpoint conserva la versión eliminada

	

5–15 %




P2 · 09

	

materializar_generados.py:78–103

	

git ls-files falla y devuelve stdout vacío

	

Huella incorrecta y posible reutilización de generados obsoletos

	

5–10 %




P2 · 10

	

publish-reading-refresh.py:170–175

	

Una rama con nombre de carga contiene trabajo humano y no está atrasada

	

Se omite la comprobación de autoría automática

	

1–5 %

Los diez son candidatos sustentados por el código leído. No he encontrado pruebas específicas equivalentes entre los archivos de test examinados, aunque el repositorio contiene 839 entradas en tests/ y no puedo certificar la ausencia absoluta de cobertura indirecta.

Tests de regresión

Guardar como tests/test_carga_nocturna_r25.py. Utilizo el repositorio Git temporal que ya tienes en test_reading_branch_retry.py, sin añadir dependencias.

Las pruebas 02 y 03 comprueban el orden de las operaciones; las demás comprueban comportamiento.

Python
Ejecutar


import inspect
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch


from test_reading_branch_retry import Repo, refresh


import git_estado
import materializar_generados as mat


pub = refresh.publisher
rad = pub.publication


BRANCH = "automation/reading-catalogue-2026-12-02-1"




class CargaNocturnaR25(unittest.TestCase):


    def test_01_deploy_verde_pero_omitido(self):
        runs = [{
            "databaseId": 20,
            "headSha": "abc",
            "status": "completed",
            "conclusion": "success",
        }]
        jobs = {"jobs": [
            {"name": "deploy", "conclusion": "skipped"}
        ]}
        with patch.object(rad.gh_listas, "ultimas",
                          return_value=runs), \
             patch.object(rad, "gh",
                          return_value=json.dumps(jobs)):
            self.assertIsNone(

Ejecutar:

Bash
python -m unittest discover -s tests \
  -p "test_carga_nocturna_r25.py" -v

Corrección del test 09: para que detecte específicamente la falta de check=True del código actual, sustituir su mock por este:

Python
Ejecutar
def fake_run(*args, **kwargs):
    if kwargs.get("check"):
        raise subprocess.CalledProcessError(128, "git")
    return subprocess.CompletedProcess(args, 128, stdout="")


with patch.object(mat.subprocess, "run", side_effect=fake_run):
    with self.assertRaises(subprocess.CalledProcessError):
        mat.huella(mat.ROOT)
Diffs propuestos

Son cambios localizados sobre el snapshot leído, pendientes de aplicar y ejecutar. Los números corresponden a la tabla.

01 — No confundir un workflow verde con un despliegue realizado

scripts/publish-radar-refresh.py
Diff
 if item['status'] == 'completed' and item['conclusion'] == 'cancelled':
     continue
+if item['conclusion'] == 'success':
+    jobs = json.loads(gh('api',
+        f'repos/{repo}/actions/runs/{item["databaseId"]}/jobs'))['jobs']
+    if not any(j['name'] == 'deploy' and
+               j['conclusion'] == 'success' for j in jobs):
+        continue
 return item

Ya tienes esta comprobación en reconcile_deploy(), pero no en superseding_pages().

02 — No cerrar la única PR recuperable antes de crear su sustituta

scripts/refresh-reading-catalogue.py
Diff
 push('HEAD:refs/heads/' + branch)
-if replaced:
-    publisher.close_proposal(replaced, ...)
 # Construcción del cuerpo de la PR
 publisher.publication.gh('pr', 'create', ...)
+if replaced:
+    publisher.close_proposal(replaced, ...)
 publisher.run(branch)

Mover el bloque completo existente. reconcile_pending() ya sabe resolver dos PR abiertas; en cambio, una rama sin PR ni checkpoint no entra en esa recuperación.

03 — Guardar los datos antes de depender nuevamente de GitHub

scripts/refresh-reading-catalogue.py
Diff
-follow_main()
 day = datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
 saved = save_checkpoint(day)
+follow_main()
 health_report(config)

El checkpoint conserva la base original y carry() puede trasladar sus datos posteriormente.

04 — Acotar la consulta HTTP del publicador

scripts/publish-radar-refresh.py
Diff
-salida = subprocess.run(['gh', 'api', '-i', ...],
-                        capture_output=True, ...).stdout
+try:
+    salida = subprocess.run(
+        ['gh', 'api', '-i',
+         f'repos/{repo}/actions/runs/{int(run_id)}'],
+        capture_output=True, text=True,
+        encoding='utf-8', errors='replace',
+        timeout=30
+    ).stdout
+except subprocess.TimeoutExpired:
+    return 0, None

Aprovecha el tratamiento de errores transitorios que ya existe en ejecucion().

05 — Esperar a que GitHub actualice realmente la PR

scripts/publish-reading-refresh.py, después de update-branch
Diff
+    for _ in range(20):
+        nueva = json.loads(publication.gh(
+            'pr', 'view', branch,
+            '--json', 'headRefOid'))['headRefOid']
+        if nueva != pr['headRefOid']:
+            break
+        time.sleep(15)
+    else:
+        raise publication.PrAbierta(
+            'update-branch pendiente')
+
+    if publication.main_cambio_entradas(
+            repo, pr['headRefOid'], nueva):
+        raise publication.StaleMerge(
+            'La actualización trajo nuevas entradas')

El publicador compartido ya implementa un mecanismo equivalente en las líneas 719–731. Falta incorporarlo en esta otra ruta.

06 — Continuar la noche cuando queda una PR por fusionar

scripts/refresh-reading-catalogue.py
Diff
 pending = int(bool(extra.get('recuperado_de')
               or extra.get('trasladada_de')
               or extra.get('reanudada')
+              or extra.get('pr_abierta')
               or extra.get('traslado_aplazado')))

Conviene posteriormente separar pr_pendiente de consulta_pendiente, pero este cambio mínimo aprovecha el mecanismo existente.

07 — Deshacer también las altas del índice Git

scripts/git_estado.py
Diff
-for path in (p for p in volver if p not in en_head):
+nuevos = [p for p in volver if p not in en_head]
+quitar_del_indice(cwd, nuevos)
+for path in nuevos:
     (Path(cwd) / path).unlink(missing_ok=True)

Reutiliza tu función de preparación masiva de rutas; no introduce otro mecanismo.

08 — Incluir las eliminaciones en los checkpoints

scripts/refresh-reading-catalogue.py
Diff
-paths = [p for p in SOURCE_PATHS if (root / p).exists()]
+paths = list(SOURCE_PATHS)

git_estado.preparar() ya distingue entre rutas inexistentes y eliminaciones versionadas.

09 — No aceptar una huella calculada tras un error Git

scripts/materializar_generados.py
Diff
 return subprocess.run(['git', *args], cwd=root,
-    capture_output=True, text=True,
+    capture_output=True, text=True, check=True,
     encoding='utf-8').stdout

10 — Comprobar la autoría también al reanudar una PR vigente

scripts/publish-reading-refresh.py
Diff
 failed = failed_checks(repo, pr['headRefOid'])
+if not generated_by_bot(repo, pr['number']):
+    raise ValueError('Not authored by the catalogue bot')
 if not comparison['behind_by'] and not failed:
     run(branch)
     return 'resumed'
-if not generated_by_bot(repo, pr['number']):
-    raise ValueError(...)

Habrá que actualizar los mocks de los tests existentes de reanudación que presuponen que no se consulta la autoría.

2. Límites que crecen con el catálogo

El cuello de botella más próximo es el reparto de Cloudflare Workers, incluso aunque hayas solucionado el límite por tamaño de los JSON.

Datos comprobados en el repositorio:

Libros según el último commit
17.291
JSON principal
46,38 MiB
Estado de ingesta
7,38 MiB
Registro de portadas
4,23 MiB

Fuente: directorio data del snapshot y configuración de ingesta.

Proyección con 1.000 altas netas por noche. Es un escenario de crecimiento, no una garantía de que se alcance ese ritmo.

Capacidad del catálogo principal

JSON principal · GitHub

46 %

46,38 / 100 MiB

Fragmento de fichas · Workers (estimado)

89 %

17.291 / 19.500 ficheros

Límite operativo del publicador

96 %

230 / 240 min
El tercer indicador representa el plazo configurado, no el consumo real del job.

Recurso

	

Actual

	

Techo

	

Cruce estimado




Worker de fichas de libros

	

~17.291 archivos

	

19.500 internos

	

5 dic.




Worker de fichas de libros

	

~17.291 archivos

	

20.000 reales

	

5 dic.




JSON del catálogo

	

46,38 MiB

	

80 MiB preventivos

	

15 dic.




JSON del catálogo

	

46,38 MiB

	

90 MiB, fase sinopsis

	

19 dic.




JSON del catálogo

	

46,38 MiB

	

100 MiB, GitHub

	

22–23 dic.




Estado de ingesta

	

7,38 MiB

	

100 MiB

	

Sin tendencia medida




GitHub Pages

	

Sin medición

	

850 MB, freno interno

	

Pendiente




GitHub Pages

	

Sin medición

	

900 MB, bloqueo interno

	

Pendiente




GitHub Pages

	

Sin medición

	

1 GB

	

Pendiente




Intake

	

240 min configurados

	

360 min plataforma

	

Riesgo actual




Build despliegue

	

45 min configurados

	

45 min del job

	

Sin tendencia medida




RAM runner

	

Pico desconocido

	

16 GB

	

Sin verificar




Disco runner

	

Uso desconocido

	

14 GB SSD nominales

	

Sin verificar




GitHub API

	

Consumo desconocido

	

1.000 peticiones/h/repositorio con GITHUB_TOKEN

	

Posible actualmente




Amazon Creators

	

600 peticiones configuradas para altas por lote, más precios y portadas

	

Cuota variable

	

Posible actualmente




Cloudflare API

	

Consumo desconocido

	

1.200 peticiones/5 min

	

Sin verificar

Documentación oficial abierta el 02/12/2026: Workers, actualizada el 25/11, Cloudflare Pages, 28/11, GitHub: archivos grandes, GitHub Pages, Actions, runners, GitHub REST API, Amazon Creators API y Cloudflare API, 25/08.

P0 — Reparticionar Cloudflare esta semana

He comprobado config/workers-reparto.json.

Actualmente tienes cuatro Workers previstos:

Worker

	

Contenido




dp-nucleo

	

Núcleo




dp-frag-eb7c9ce3

	

Pagefind, prefijos 0–e




dp-frag-52cbafb9

	

Pagefind, prefijo f




dp-frag-2c30376f

	

Fichas de libros, prácticamente todos los prefijos

El problema es que el reparto está versionado y no se recalcula automáticamente durante el despliegue.

Simulación de saturación del fragmento de libros

Altas netas por noche

1000
100
1.000
2.000
Noches hasta superar 19.500
3
Fecha aproximada
5 dic
Supone que los 17.291 libros corresponden a archivos asignados a ese fragmento. El recuento exacto requiere construir el artefacto.

Ya existe la herramienta para corregirlo:

Bash
python scripts/reparto_workers.py planificar \
  --dist .preview-dist --escribir

git diff -- config/workers-reparto.json

Después:

Bash
python scripts/reparto_workers.py repartir \
  --dist .preview-dist \
  --out /tmp/workers

No hace falta desarrollar otro sistema de particionado. Ya lo tienes.

Obtener las cifras que faltan

El conector de GitHub rechazó la consulta al listado de ejecuciones utilizado para localizar los últimos artefactos. Por tanto, no he podido comprobar el peso real del último despliegue ni sus tiempos efectivos.

Desde tu checkout, puedes obtenerlos así:

Bash
RUN=$(gh run list -w deploy-pages.yml \
  --status completed --limit 10 \
  --json databaseId \
  --jq '.[0].databaseId')

gh run download "$RUN" \
  -n presupuesto-sitio -D .local/presupuesto

cat .local/presupuesto/presupuesto-sitio.json

Para tiempos de las últimas cargas:

Bash
gh run list -w reading-catalogue-sync.yml \
  --limit 20 \
  --json databaseId,startedAt,updatedAt,conclusion

Para consumo de recursos, incorporar al paso principal de carga:

Bash
/usr/bin/time -v \
  python scripts/refresh-reading-catalogue.py --publish

Y añadir antes y después del publicador:

Bash
df -h .
free -m
gh api rate_limit --jq '.resources'
Otro crecimiento silencioso: las peticiones del publicador

En publish-radar-refresh.py:681–774, el publicador consulta cada workflow pendiente cada 30 segundos.

Con 11 workflows pendientes:

Hasta 1.320 consultas de listado por hora, antes de contabilizar paginación, estados y otras llamadas.

GITHUB_TOKEN: 1.000 peticiones por hora y repositorio.

Token de instalación de la App: normalmente parte de 5.000 peticiones por hora. 
GitHub Docs

La cifra de 1.320 es el máximo teórico de consultas del bucle con todos pendientes, no consumo medido.

Cambio mínimo:

Diff
 if pending:
-    time.sleep(30)
+    time.sleep(60 if len(pending) >= 5 else 30)

Mejor solución: consultar conjuntamente las ejecuciones del SHA una vez por vuelta y distribuir los resultados según el ID fijado para cada workflow.

3. Carreras entre workflows

Prioridad

	

Carrera

	

Resultado posible

	

Solución




P0

	

Publicador → cancelación de Pages → cron que no despliega

	

Carga declarada publicada sin verificar producción

	

Diff 01




P0

	

PR antigua → push de rama nueva → cierre → error creando PR

	

Datos que quedan sin propuesta recuperable

	

Diff 02




P0

	

Comprobación de main → merge de otra PR → merge del catálogo

	

Artefactos derivados desactualizados

	

Serializar fusiones o exigir base actualizada




P1

	

Carga comienza mientras el segador reactiva auto-merge

	

Una PR verde se fusiona antes de volver a borrador

	

Coordinar operaciones de congelación y descongelación




P1

	

Dos ejecuciones del segador descongelan simultáneamente

	

Etiquetas y estados de borrador inconsistentes

	

Grupo de concurrencia propio para descongelar




P1

	

Build antiguo esperando deploy → build nuevo completado

	

Riesgo de desplegar versiones fuera de orden

	

Comprobar vigencia del SHA antes del deploy




P1

	

Cancelación durante el despliegue de varios Workers

	

Espejo con fragmentos de distintas versiones

	

Separar publicación Cloudflare del build cancelable

Carrera especialmente peligrosa: comprobación de main y merge

En publish-radar-refresh.py:776–786:

Python
Ejecutar
movidas = main_cambio_entradas(repo, sha)
# Entre ambas operaciones puede avanzar main.
gh('pr', 'merge', ..., '--match-head-commit', sha)

--match-head-commit protege la cabeza de la PR, pero no fija el SHA de la rama base.

Si sigue desactivada la exigencia de actualizar la rama antes de fusionar, queda una ventana en la que dos PR individualmente verdes pueden producir un resultado combinado no validado.

La congelación reduce esa ventana, pero no la elimina: excluye ramas automation/ y funciona en modo abierto ante errores.

Serializar el segador

En reading-catalogue-reaper.yml:61:

Diff
 descongelar:
+  concurrency:
+    group: reading-catalogue-unfreeze
+    cancel-in-progress: false
   runs-on: ubuntu-latest

Esto evita ejecuciones simultáneas del propio descongelador. No resuelve por sí solo la carrera con una nueva carga.

No bloquear GitHub Pages por el crecimiento del espejo

En deploy-pages.yml:183–193, Cloudflare comparte el job build de 45 minutos con GitHub Pages.

Aunque el paso Cloudflare tenga continue-on-error, si agota el tiempo total del job, Pages tampoco continúa.

La solución es sacar Cloudflare a un job independiente que consuma el artefacto construido y tenga su propio plazo y grupo de concurrencia.

4. Orden de ejecución recomendado
Plan de corrección R25
0/10
P0 — Reparticionar el Worker de fichas
P0 — Corregir los falsos positivos de despliegue
P0 — Crear la PR sustituta antes de cerrar la anterior
P0 — Guardar el checkpoint antes de follow_main
P1 — Separar Cloudflare del build de Pages
P1 — Reducir el sondeo de GitHub API
P1 — Corregir la continuación con PR pendiente
P1 — Añadir timeout a consultar_ejecucion
P1 — Serializar el descongelador
P2 — Completar las restantes regresiones

Conclusión: priorizaría el reparto de Workers y la recuperación de PR. Son dos puntos en los que el crecimiento del catálogo puede convertir un incidente puntual en varias noches sin publicar.

Alcance pendiente de verificar: no he ejecutado los tests, no he leído las 839 entradas de pruebas individualmente ni todos los workflows auxiliares, no he comprobado el ruleset vigente y no dispongo de los artefactos de rendimiento del último despliegue. Los diffs son propuestas de corrección, no modificaciones realizadas en el repositorio.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High