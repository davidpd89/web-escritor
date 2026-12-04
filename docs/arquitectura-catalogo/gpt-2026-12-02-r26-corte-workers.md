ChatGPT dijo:
Ronda 26 — Migración a Cloudflare Workers Static Assets
1. Límites reales del plan gratuito

Documentación oficial consultada el 02/12/2026. Proyección basada en 40.200 ficheros, 924 MB y un crecimiento de 1.500 ficheros semanales.

Recurso

	

Límite gratuito

	

Cuándo se alcanza

	

Fuente oficial y actualización




Ficheros por versión de Worker

	

20.000

	

Ya superado sin reparto

	

Limits, 25/11/2026




Tamaño individual de asset

	

25 MiB

	

Depende del fichero, no del crecimiento acumulado

	

Static Assets, 25/11/2026




Workers por cuenta

	

100

	

Mínimo teórico de 3 actualmente. Capacidad agregada máxima teórica: 2 millones de ficheros

	

Limits, 25/11/2026




Rutas por zona

	

1.000

	

Depende de la granularidad del reparto

	

Routes and domains, 25/11/2026




Dominios personalizados por zona

	

100

	

No afecta al diseño actual

	

Routes and domains, 25/11/2026




Peticiones a assets estáticos

	

Ilimitadas

	

No se alcanza

	

Billing and Limitations, 12/11/2026




Invocaciones de código Worker

	

100.000/día

	

Depende del tráfico dinámico

	

Limits, 25/11/2026




Subidas diarias

	

No consta un cupo diario específico de Static Assets en la tabla oficial

	

Sin verificar un eventual límite operativo adicional

	

Limits, 25/11/2026




Tamaño acumulado de assets

	

Sin máximo agregado publicado

	

No hay un umbral documentado de 1 GB equivalente al de GitHub Pages

	

Billing and Limitations, 12/11/2026




Reglas _headers

	

100 por Worker

	

Depende del fichero generado

	

Limits, 25/11/2026




Reglas _redirects

	

2.000 estáticas + 100 dinámicas

	

Depende de las redirecciones generadas

	

Limits, 25/11/2026

Proyección de crecimiento:

Ficheros totales previstos manteniendo el ritmo actual
30.000
45.000
60.000
75.000
90.000
02 dic. 26
27 ene. 27
21 abr. 27
16 jun. 27
02 dic. 26: Ficheros 40.200
30 dic. 26: Ficheros 46.200
27 ene. 27: Ficheros 52.200
24 feb. 27: Ficheros 58.200
24 mar. 27: Ficheros 64.200
21 abr. 27: Ficheros 70.200
19 may. 27: Ficheros 76.200
16 jun. 27: Ficheros 82.200

Ficheros totales

	

Fecha aproximada

	

Workers mínimos teóricos




60.000

	

5 marzo 2027

	

3




80.000

	

6 junio 2027

	

4




100.000

	

7 septiembre 2027

	

5




200.000

	

17 diciembre 2028

	

10




1.000.000

	

Marzo 2039

	

50

El número efectivo de Workers será mayor por los márgenes de reparto, los ficheros duplicados y la distribución desigual de las rutas. El límite que más interesa vigilar es el de 1.000 rutas de zona, porque no equivale a 1.000 Workers ni crece necesariamente en proporción al número de ficheros.

2. Auditoría del código real

He leído mediante GitHub las tres ramas y localizado las dos PR relevantes, abiertas a fecha de revisión.

Código revisado

	

Estado




main — reparto_workers.py

	

Plan estático. Sincronización de rutas posterior a la subida del núcleo.




PR #1729 — fix/workers-replan-auto

	

Replanificación automática y corrección del orden de despliegue.




PR #1709 — feat/workers-primario

	

Corte del apex, restauración DNS y Workers como alojamiento principal.




Configuración actual del piloto

	

4 Workers, 51 rutas, objetivo de 10.000 ficheros, aviso a 15.000 y máximo interno de 19.500.




Tests del reparto

	

Leídos, no ejecutados.




Documentación interna del corte

	

Leída. Contiene un procedimiento de recuperación incompleto.

Hay un detalle importante: #1709 también introduce su propia replanificación y su propia sincronización por fases. No deben fusionarse ambas PR sin reconciliar las dos implementaciones.

La rama del corte tiene cinco Workers configurados y 52 rutas, frente a los cuatro Workers y 51 rutas de main. No es la misma fotografía del reparto.

P0 — Bloqueantes antes del corte

En las tablas, rw representa el módulo reparto_workers y BASE la configuración de prueba que ya existe en tests/test_reparto_workers.py.

Fichero y línea

	

Escenario

	

Efecto

	

Test unittest mínimo

	

Arreglo




main:303-315

	

El núcleo pierde ficheros antes de activar las rutas nuevas

	

404 durante el reparto

	

test_rutas_nuevas_antes_del_nucleo_y_borrados_despues

	

Resuelto en #1729 y #1709.




#1709:331-336

	

La API elimina un registro DNS y el proceso muere antes de marcarlo como borrado

	

Registro perdido; la recuperación no lo repone

	

T01

	

Restaurar reconciliando DNS real, no mediante el indicador borrado.




#1709:425-430

	

Se elimina el registro de recuperación antes de verificar producción

	

Un fallo posterior deja el rollback incompleto

	

T02

	

Conservar estado anterior hasta superar el smoke test.




#1709:378-389

	

Se borran Workers huérfanos inmediatamente

	

Se destruyen posibles destinos del rollback

	

T03

	

Aplazar limpieza al menos hasta el siguiente despliegue correcto; preferiblemente 24 h.




#1709:279-296

	

Existe otra ruta legítima del apex que no pertenece al reparto

	

Se borra al no figurar en deseadas

	

T04

	

Gestionar exclusivamente rutas pertenecientes al reparto.




#1709 workflow:185-189 y 259-264

	

Falla la subida del artefacto de Pages y se tolera el error

	

Workers intenta descargar ese mismo artefacto inexistente. No despliega

	

T05

	

Artefacto independiente para Workers, obligatorio.




#1709 workflow:286-321

	

Workers despliega, pero falla el smoke test posterior

	

CI roja, sin restauración automática

	

T06

	

Ejecutar rollback después del último smoke test fallido.




#1709 workflow:235-278

	

El paso de Workers consume sus 20 minutos

	

El job también tiene 20 minutos; puede morir antes de restaurar o verificar

	

T07

	

Job de 60 minutos y paso Workers de 30.

P1 — Fallos de enrutamiento y escalabilidad

Fichero y línea

	

Escenario

	

Efecto

	

Test mínimo

	

Arreglo




#1729:50-60

	

Cloudflare reconoce alias HTML que urls_de() no contempla

	

404 en alias que caen en otro Worker

	

T08

	

Ampliar el cálculo de alias.




#1729:83-86, 235-242

	

Se genera un _redirects

	

Se excluye del reparto y nunca se copia

	

T09

	

Copiarlo a cada fragmento y al núcleo.




build-public-dist.py:77-104

	

Se añade _headers o _redirects a la raíz del repo

	

No están en la lista de ficheros públicos admitidos

	

T10

	

Incorporarlos explícitamente al proceso de construcción para Workers.




#1729:95-112

	

Una ruta contiene acentos

	

La validación rechaza todo el reparto si cae en un fragmento

	

T11

	

Mantener slugs ASCII o implementar y probar codificación de URL.




#1729:69-73

	

Se modifica una URL cambiando sus mayúsculas

	

Puede terminar en un Worker diferente

	

T12

	

Validar enlaces con coincidencia exacta y añadir redirecciones explícitas para variantes históricas.




#1729:244-249

	

Crecen los prefijos hasta superar las 1.000 rutas de zona

	

La API rechaza parte del despliegue

	

T13

	

Comprobar capacidad antes de subir el primer Worker.




#1729:347-361

	

Un Worker sirve correctamente su única muestra, pero falla otro prefijo

	

El smoke test pasa pese a existir 404

	

T14

	

Una muestra por prefijo y comprobación de contenido.




#1709:407-430

	

Una página antigua solicita fragmentos Pagefind eliminados en la nueva versión

	

Búsqueda rota o assets con 404 durante una transición

	

T15

	

Conservar temporalmente los assets versionados anteriores.

La documentación actual confirma que el enrutamiento distingue mayúsculas y minúsculas, que las versiones pueden coexistir temporalmente durante la propagación y que Cloudflare reconoce más alias HTML de los que modela el script.

Fuente oficial abierta

	

Actualización




HTML handling

	

30/11/2026




Routes

	

18/10/2026




Static Assets y versiones

	

30/11/2026




_headers

	

12/11/2026




_redirects

	

25/08/2026




SSG y 404 personalizados

	

25/08/2026

2.1. Tests de regresión listos para incorporar

Añadir a tests/test_reparto_workers.py. Los siguientes tests comprueban defectos concretos o formalizan el contrato que debe cumplir el arreglo. No los he ejecutado contra el repositorio.

T01, T04, T08, T09, T11 y T12 — Python

Python
Ejecutar


class RegresionR26(unittest.TestCase):


    def test_dns_eliminado_antes_de_actualizar_registro(self):
        with tempfile.TemporaryDirectory() as d:
            registro = Path(d) / 'dns.json'
            original = {
                'type': 'A', 'name': BASE['host'],
                'content': '185.199.108.153',
                'proxied': True, 'ttl': 1
            }
            registro.write_text(json.dumps([{
                'id': '1', 'borrado': False,
                'registro': original
            }]))
            llamadas = []


            def api(m, ruta, token, cuerpo=None):
                llamadas.append((m, ruta, cuerpo))
                if '/zones?' in ruta:
                    return [{'id': 'Z'}]
                return []


            rw.reponer_host(BASE, 't', registro, api=api)
            self.assertTrue(any(
                m == 'POST' and c == original
                for m, _, c in llamadas
            ))


    def test_no_borrar_rutas_ajenas(self):
        llamadas = []


        def api(m, ruta, token, cuerpo=None):
            llamadas.append((m, ruta))
            if '/zones?' in ruta:
                return [{'id': 'Z'}]

T02, T03, T05, T06, T07, T10, T13, T14 y T15 — contratos pendientes

Estos tests están planteados para la arquitectura corregida. Los nombres nuevos deberán incorporarse con sus respectivas implementaciones.

Test

	

Aserción que debe cumplir




T02

	

self.assertTrue(registro.exists()) después de desplegar y antes de verificar producción.




T03

	

borrar_huerfanos.assert_not_called() si falla el smoke test.




T05

	

self.assertNotEqual(artifact_workers, artifact_pages)




T06

	

rollback.assert_called_once() tras simular un smoke fallido.




T07

	

self.assertGreater(timeout_job, timeout_workers + 10)




T10

	

self.assertTrue(builder.is_publishable('_redirects')), si se incorpora al artefacto común.




T13

	

self.assertLessEqual(len(rutas_existentes \| rutas_nuevas), 1000)




T14

	

self.assertEqual(set(muestras_por_ruta), set(resumen['rutas']))




T15

	

self.assertTrue(assets_version_anterior <= assets_transicion) para assets versionados que deban conservarse.

2.2. Diffs prioritarios
P0

Desacoplar Workers del artefacto de GitHub Pages

.github/workflows/deploy-pages.yml — rama feat/workers-primario

Diff
+      - name: Package Workers artifact
+        if: steps.plan.outputs.primario == 'true'
+        run: |
+          tar -cf "$RUNNER_TEMP/workers.tar" -C .preview-dist .
+
+      - name: Upload Workers artifact
+        if: steps.plan.outputs.primario == 'true'
+        uses: actions/upload-artifact@v7
+        with:
+          name: workers-dist
+          path: ${{ runner.temp }}/workers.tar
+          if-no-files-found: error
+          retention-days: 7

   deploy:
-    timeout-minutes: 20
+    timeout-minutes: 60

       - name: Download built artifact for Workers
         uses: actions/download-artifact@v8
         with:
-          name: github-pages
+          name: workers-dist
           path: ${{ runner.temp }}/pages-artifact

-          tar -xf "$RUNNER_TEMP/pages-artifact/artifact.tar" -C "$RUNNER_TEMP/dist"
+          tar -xf "$RUNNER_TEMP/pages-artifact/workers.tar" -C "$RUNNER_TEMP/dist"
P0

No destruir el rollback durante el despliegue

scripts/reparto_workers.py — rama feat/workers-primario

Diff
-    if registro.exists():
-        registro.unlink()
     for linea in sincronizar_rutas(
         resumen, token, api=api, fase='borrar'
     ):
         print(linea)
-    for nombre in borrar_huerfanos(
-        resumen, token, os.environ['CLOUDFLARE_ACCOUNT_ID'], api=api
-    ):
-        print(f'borrar Worker huérfano {nombre}')
     return resumen

Este cambio debe acompañarse de una fase explícita de confirmación, persistencia del plan anterior y limpieza diferida. Eliminar únicamente esas líneas no completa el sistema de rollback.

P1 — Completar los alias HTML

Diff
     if rel.endswith('/index.html'):
         d = rel[:-len('index.html')]
-        urls += [d, d[:-1]]
+        urls += [
+            d, d[:-1],
+            d[:-1] + '.html',
+            d + 'index'
+        ]
     elif rel.endswith('.html'):
-        urls.append(rel[:-len('.html')])
+        base = rel[:-len('.html')]
+        urls += [
+            base, base + '/',
+            base + '/index',
+            base + '/index.html'
+        ]

P1 — Preservar redirecciones personalizadas

Diff
     destino.mkdir(parents=True, exist_ok=True)
+    if (dist / '_redirects').exists():
+        shutil.copyfile(
+            dist / '_redirects',
+            destino / '_redirects'
+        )

P1 — Replanificación: unificar #1709 y #1729

Diff
-    if _excede(plan, asignacion):
+    if _pasa_umbral(plan, asignacion):

Mantener la recuperación DNS y las fases de sincronización de #1709, junto con la replanificación anticipada y escritura de plan.json de #1729. No limitarse a resolver mecánicamente el conflicto de Git.

3. Corte del apex con rollback rápido

Hay dos alternativas. La segunda es la que aplicaría inicialmente.

Arquitectura

	

Corte

	

Rollback




A. Custom Domain, como plantea #1709

	

Elimina registros DNS existentes y registra el dominio personalizado

	

Recuperar DNS, rutas y dominio anterior. Más piezas susceptibles de fallar.




B. Workers Routes conservando DNS de Pages

	

Activar rutas de fragmentos y una ruta general davidportodiaz.com/* para el núcleo

	

Eliminar las rutas gestionadas por el reparto. Pages vuelve a recibir tráfico sin cambiar DNS.

La alternativa B mantiene GitHub Pages como origen temporal y utiliza Workers delante de él. Está respaldada por la documentación de Workers Routes del 18/10/2026. Falta ensayarla específicamente con vuestro Worker núcleo antes del corte real.

Checklist interactivo
0/18
Comprobaciones completadas
Preparación
Reconciliar #1709 y #1729.
Corregir los ocho P0.
Guardar DNS, rutas, versiones de Workers y último SHA sano.
Verificar certificado y proxy activo del apex.
Comprobar capacidad de Workers y rutas incluyendo los nuevos y antiguos.
Desplegar Workers de producción con nombres distintos de los del piloto y sin noindex.
Comparar el artefacto completo contra el piloto.
Corte
Mantener DNS y dominio personalizado de GitHub Pages si se utiliza la alternativa B.
Subir todos los Workers nuevos antes de modificar rutas.
Activar las rutas específicas de fragmentos.
Activar davidportodiaz.com/* para el núcleo.
Ejecutar comprobaciones de release, prefijos, redirecciones y caché.
Confirmación
Confirmar 200 y SHA correcto en todos los fragmentos.
Confirmar 404 reales y ausencia de noindex en producción.
Confirmar funcionamiento de Pagefind y service worker.
Confirmar redirección www → apex con ruta y query.
Mantener Pages y los Workers anteriores disponibles para rollback.
Limpiar huérfanos después del periodo de observación.
Comandos de comprobación
Bash
# DNS
dig +short NS davidportodiaz.com
dig +short A davidportodiaz.com
dig +short AAAA davidportodiaz.com

# HTTPS y certificado
curl -fsSI https://davidportodiaz.com/
curl -fsSI https://piloto.davidportodiaz.com/

# Redirección www: debe conservar ruta y parámetros
curl -sSI \
  'https://www.davidportodiaz.com/recomendaciones/?qa=26'

# Identidad publicada
curl -fsS https://davidportodiaz.com/version.json | jq .

# Smoke test existente
SITE_BASE_URL=https://davidportodiaz.com \
CANONICAL_ORIGIN=https://davidportodiaz.com \
EXPECTED_RELEASE_SHA="$(git rev-parse HEAD)" \
node tests/test-staging-smoke.mjs

# URL inexistente: debe devolver 404
curl -s -o /dev/null -w '%{http_code}\n' \
  https://davidportodiaz.com/__qa_r26_inexistente__/
Rollback: objetivo inferior a cinco minutos

Con la alternativa B, guardar previamente todas las rutas existentes:

Bash
API=https://api.cloudflare.com/client/v4

curl -fsS \
  -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" \
  "$API/zones/$ZONE_ID/workers/routes" \
  > rutas-antes.json

Si el corte falla, detener los despliegues nuevos y eliminar exclusivamente las rutas introducidas durante el corte. Si se modificó alguna ruta preexistente, restaurar también su asignación anterior. No es necesario reconstruir el sitio ni esperar un nuevo GitHub Actions.

Conservar igualmente las versiones de Workers anteriores permite recuperar un despliegue posterior sin subir de nuevo los assets.

Documentación abierta

	

Actualización




Custom Domains

	

12/11/2026




DNS Proxy Status

	

21/04/2026




Workers Rollbacks

	

19/11/2026




API Rate Limits

	

25/08/2026

El límite general de la API es de 1.200 llamadas cada cinco minutos por usuario o token de cuenta. Las aproximadamente 52 rutas actuales permiten plantear un rollback rápido, pero el plazo inferior a cinco minutos todavía no está verificado mediante un ensayo cronometrado.

Qué automatizar después de cada despliegue

Comprobación

	

Frecuencia

	

Criterio




SHA de release

	

Cada despliegue

	

Exacto




Una URL por prefijo

	

Cada despliegue

	

100 % correctas




URLs nuevas y modificadas

	

Cada despliegue

	

100 % correctas




Alias .html, /index.html, con y sin barra

	

Cada despliegue

	

Redirección o respuesta según contrato




Ficheros Pagefind referenciados

	

Cada despliegue

	

Ningún 404




Sitemap y robots.txt

	

Cada despliegue

	

Correctos




X-Robots-Tag

	

Cada despliegue

	

Sin noindex en producción




404 por núcleo y fragmento

	

Cada despliegue

	

HTTP 404 real




Inventario de Workers y rutas

	

Antes de desplegar

	

Dentro de capacidad




Comparación de hashes de assets

	

Cada despliegue, por muestreo

	

Coincidencia exacta




Auditoría de todas las URLs publicadas

	

Nocturna

	

Ningún 404 inesperado ni 5xx

4. Herramientas externas que mejoren el reparto

Herramienta

	

Resultado de la investigación




Repositorios públicos de GitHub con reparto automático de Static Assets

	

No he encontrado una implementación completa, equivalente y comprobada que sustituya a vuestro script.




Wrangler

	

Mantenerlo como herramienta de subida.




Cloudflare Direct Upload API — 12/11/2026

	

Permite implementar subidas propias, pero no aporta automáticamente reparto, sincronización de rutas ni rollback coordinado.

Intenté también consultar el fichero assets.ts de Wrangler en cloudflare/workers-sdk, pero no obtuve su contenido. No lo considero una referencia de código verificada.

5. Veredicto R26

Componente

	

Dictamen




Arquitectura de reparto estático gratuito

	

Válida




Capacidad de crecimiento

	

Suficiente a medio plazo




Replanificación automática

	

Correctamente encaminada




Orden de despliegue

	

Corregido en las PR abiertas




Independencia respecto de GitHub Pages

	

Incompleta




Recuperación DNS

	

Incompleta




Rollback integral

	

Insuficiente




Corte del dominio hoy

	

NO-GO

No sustituiría la arquitectura ni añadiría un Worker en JavaScript que intercepte todas las peticiones: perderíais la ventaja de servir directamente assets estáticos sin consumir la cuota diaria de invocaciones.

Priorizaría reconciliar las dos PR, desacoplar los artefactos, conservar los destinos de rollback y ensayar el corte mediante rutas sin modificar DNS.

Alcance de la verificación: código real leído de las tres ramas y documentación oficial abierta el 02/12/2026. No se han ejecutado los tests, modificado el repositorio ni comprobado el estado privado de la cuenta de Cloudflare. Los diffs son propuestas revisadas estáticamente, pendientes de ejecución en CI.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High