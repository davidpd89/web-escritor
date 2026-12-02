ChatGPT dijo:

#

	

Fichero:línea (main)

	

Qué falla y cuándo

	

Prueba concreta que lo demuestra

	

Arreglo mínimo que cubre la clase de fallo




1 · P0

	

refresh-reading-catalogue.py:680-711

	

El JSON del catálogo supera el límite individual de GitHub. La protección de 90 MiB solo detiene las sinopsis, no las altas. Es independiente del espacio de Pages.

	

El fichero ocupa actualmente 48.634.927 bytes, comprobado mediante la API de GitHub. Cuando alcance 99 MiB, añadir 2 MiB de libros impedirá subir incluso el checkpoint. GitHub rechaza ficheros superiores a 100 MiB. 
GitHub Docs

	

Dividir el catálogo fuente en fragmentos deterministas por prefijo ISBN. Adaptar el lector común y establecer un contrato de máximo 80 MiB para cualquier fichero versionado.




2 · P0

	

refresh-reading-catalogue.py:89-103, 222-224, catalogo_estado.py:31-52

	

Los reintentos de Git no protegen contra conexiones bloqueadas. Existe timeout para el push principal, pero no para todas las demás operaciones remotas.

	

Simular un git fetch que mantiene abierta la conexión durante cuatro horas sin devolver código de salida. Nunca entra en el manejador CalledProcessError.

	

Centralizar todas las operaciones Git remotas en un ejecutor con timeout, terminación del grupo de procesos, reintentos y presupuesto temporal compartido.




3 · P0

	

refresh-reading-catalogue.py:536-567

	

El checkpoint llega demasiado tarde. Las altas siguen desprotegidas durante las fases de mercado, portadas y sinopsis.

	

Aceptar 300 libros. Bloquear después el proveedor de portadas hasta agotar el job. Los 300 libros todavía no tienen checkpoint remoto.

	

Guardar un checkpoint inmediatamente después de las altas y actualizarlo tras cada fase completada.




4 · P0

	

deploy-pages.yml:53-71, 211-224

	

Producción puede retroceder a un commit antiguo. Los grupos de concurrencia de construcción y despliegue no garantizan orden cronológico por commit.

	

A publica el SHA antiguo. B publica uno posterior. Se relanza después el job deploy de A, que conserva su SHA original. GitHub permite estos reintentos y no garantiza el orden de ejecución por fecha de lanzamiento. 
GitHub Docs
+1

	

Antes de deploy-pages, comprobar que el SHA candidato no es antecesor de la versión publicada y que corresponde al main autorizado. Descartar despliegues obsoletos.




5 · P0

	

refresh-reading-catalogue.py:1019-1037

	

Una PR trasladada puede quedar huérfana. Se cierra la anterior antes de confirmar la creación de su sustituta.

	

El push de B funciona, se cierra la PR A y GitHub devuelve 503 en gh pr create. Si no existe checkpoint independiente, ambas ramas quedan fuera del mecanismo normal de recuperación de PR abiertas.

	

Crear un checkpoint del traslado antes de cerrar A. Confirmar que B tiene una PR abierta antes de eliminar el checkpoint.




6 · P0

	

refresh-reading-catalogue.py:54-82

	

Los reintentos del push pueden consumir el tiempo reservado para terminar el job.

	

Quedan 12 minutos de ejecución. El primer push puede esperar 15 minutos; los tres intentos permiten superar los 45 minutos acumulados.

	

Calcular timeout = min(PUSH_TIMEOUT, tiempo_restante - reserva) antes de cada intento. No iniciar otro cuando no quede margen.




7 · P1

	

presupuesto_sitio.py:107-129, refresh-reading-catalogue.py:652-661

	

Cinco despliegues sin medición paralizan las altas aunque sobre espacio.

	

Cinco ejecuciones terminadas por cancelación o error anterior a la medición. La sexta contiene una medición válida de 700 MiB, pero nunca se consulta. Resultado: cero altas.

	

Persistir la última medición válida fuera de los artefactos, con SHA y fecha. Si falta o está demasiado desactualizada, ejecutar una medición nueva.




8 · P1

	

materializar_generados.py:59-66, reading_quarantine.py:494-500

	

Reaparece el límite de longitud de argumentos. Estos dos puntos pasan todas las rutas directamente a Git, pese a que git_estado.py ya resuelve esta clase de fallo.

	

Materialización limpia de 30.000 páginas con rutas medias de 120 bytes: 3,6 MB de argumentos. Puede producir E2BIG en Linux; en Windows el fallo llega mucho antes.

	

Utilizar --pathspec-from-file=- --pathspec-file-nul con entrada binaria y rutas literales, igual que git_estado.py:48-50.




9 · P1

	

catalogo_amazon.py:1371-1385

	

Un JSONL truncado dentro de un carácter Unicode tumba toda la transformación. Se controla el JSON incompleto, pero no la decodificación previa del fichero.

	

Terminar el proceso mientras escribe ñ (C3 B1), dejando únicamente el byte C3. read_text(encoding='utf-8') lanza UnicodeDecodeError antes de entrar en el try por línea.

	

Leer el fichero en binario, línea a línea. Decodificar y analizar cada registro dentro del mismo try. Aislar únicamente la línea dañada.




10 · P1

	

refresh-reading-catalogue.py:938-943

	

Se pueden descartar cambios válidos de estado sin publicar. La decisión de continuar depende de indicadores parciales, no de todos los datos modificados.

	

Una carga sin altas modifica únicamente reading-intake-state.json o los intentos de reading-quarantine.json, sin cambiar HTML, precios ni otros indicadores. Se elimina el checkpoint y termina sin PR.

	

Sustituir la decisión por una comprobación efectiva de diferencias en SOURCE_PATHS y los artefactos autorizados.




11 · P1

	

reading-catalogue-sync.yml:319-326

	

Pérdida del informe de diagnóstico. El informe se encuentra dentro de .ci, pero upload-artifact@v7 excluye por defecto archivos de directorios ocultos.

	

Crear .ci/reading-intake/publisher-report.json y ejecutar el paso actual. La exclusión de directorios ocultos está documentada en la acción oficial. 
actions/upload-artifact · GitHub

	

Añadir include-hidden-files: true y if-no-files-found: error. Copiar previamente los informes a un directorio dedicado del runner también resolvería el problema.




12 · P1

	

publish-reading-refresh.py:235-244

	

Un check propio fallido queda oculto por otros estados del commit. La consulta no pagina los resultados.

	

Introducir 35 contextos de estado, situando reading-catalogue-publication fallido en la segunda página. La API devuelve 30 resultados por defecto. 
Documentación de GitHub

	

Consultar con per_page=100, paginar completamente y conservar exclusivamente el estado más reciente de cada contexto propio.




13 · P1

	

reading-catalogue-sync.yml:95-109

	

Un ensayo puede expulsar de la cola una carga real. Ambos comparten grupo de concurrencia, aunque el ensayo no publique.

	

A está ejecutándose, B es una carga encadenada pendiente y C es un dry_run manual. C sustituye a B aunque cancel-in-progress sea false. 
GitHub Docs

	

Usar grupos independientes para ensayo y producción. Para las cargas reales, utilizar queue: max si está disponible en el repositorio.




14 · P2

	

deploy-pages.yml:44-49

	

El cambio de hora invalida un cron correcto que llega retrasado. Se calcula el horario vigente al ejecutarse, no al producirse el disparo.

	

El cron del 27 de marzo de 2027 a las 23:05 UTC llega después de las 01:00 UTC del día 28. Madrid ya está en horario de verano y el disparo válido se descarta.

	

Utilizar un cron con zona horaria Europe/Madrid, o determinar si el día local ya tiene un despliegue válido, independientemente del cron que despertó el job.




15 · P2

	

materializar_generados.py:82-107

	

Tras dejar de versionar el HTML, una materialización incompleta puede considerarse válida. Solo se comprueba un fichero testigo y la huella de las fuentes.

	

Materializar correctamente, borrar 500 fichas generadas sin eliminar el testigo ni modificar las fuentes y ejecutar asegurar(). Devuelve False sin reconstruirlas.

	

Guardar un manifiesto de rutas esperadas y verificar su existencia antes de aceptar la materialización. Incluir fecha efectiva y versión del generador en la huella.

Verificación — 02/12/2026

Commit de main consultado: 8226539352f59f05a3e580924bdeb89ba66f1833, del 2 de diciembre de 2026 a las 16:53 UTC.

Tamaño real de los ficheros del catálogo mediante la API.

Documentación oficial contrastada el 02/12/2026: concurrencia, reintentos, tamaños de archivos, artefactos y estados de commits.

Se han abierto los ficheros solicitados y los diez workflows reading-*.yml. No he ejecutado la suite ni las inyecciones sobre el repositorio: los hallazgos proceden de análisis estático del código real. Su reproducción dinámica y la ausencia absoluta de incidentes históricos equivalentes quedan sin verificar.

Tres tests de inyección de fallos que añadiría

Test

	

Qué simula y qué debe garantizar




test_intake_survives_kill_at_every_phase

	

Interrupción forzada después de cada fase: altas, precios, portadas, checkpoint, push, cierre de PR y creación de sustituta. Tras reiniciar, ningún libro aceptado desaparece ni se duplica.




test_publication_never_rolls_back_under_concurrency

	

Tres SHA consecutivos, despliegues desordenados, reintentos antiguos, respuestas 429/503 y conexiones bloqueadas. Producción nunca retrocede y ningún proceso excede su presupuesto temporal.




test_catalogue_growth_and_corrupted_input_boundaries

	

Catálogo de 50.000 libros, JSON próximo a 100 MiB, 30.000 rutas, JSONL con UTF-8 truncado y 35 contextos de CI. Debe conservar los registros válidos, aislar los defectuosos y detectar los límites antes del push.

ChatGPT puede cometer errores. Comprueba la información importante.
Última respuesta




High