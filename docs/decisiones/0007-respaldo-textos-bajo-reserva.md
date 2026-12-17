# 0007 — Respaldo API bajo las reservas del bucle de textos

Estado: Aceptada
Fecha: 2026-12-12

## Contexto

#2155 aporta transportes y una cola SQLite, pero selecciona antes de reclamar y no conoce las reservas de Meta. La medición previa de Meta conjunto dio 45,27 lotes/h; no debe alterarse su servicio para probar el respaldo.

## Alternativas

- No conectar el prototipo: coste cero, mantiene Meta pero no ofrece respaldo.
- Ejecutar su cola independiente: reutiliza el prototipo, pero podría consultar libros ya reservados por Meta.
- Adaptar el transporte al contrato `send` existente: reutiliza selección, validación y guardado, con reclamación SQLite antes de red. Es la opción elegida.

## Decisión

Incorporar el adaptador como `--proveedor enrutador` o `--respaldo-proveedores`. Ambos son optativos; el segundo se ejecuta únicamente tras una excepción del proveedor principal. Ningún rechazo del validador dispara el respaldo.

## Motivo

El bucle mantiene las reservas durante toda la consulta y el guardado. Relee solo los candidatos bajo reserva para detectar guardados posteriores a la selección inicial. Un hilo renueva sus marcas mientras estén activos y termina antes de liberarlas.

## Consecuencias

La cola está en `<out>/.proveedores/cola.sqlite3`: cada conversación tiene ids propios y procesa únicamente sus turnos. `BEGIN IMMEDIATE` reclama antes de llamar al proveedor. No se recuperan automáticamente trabajos `en_curso` tras una caída: su resultado remoto es desconocido. Hace falta revisarlos sin repetir envíos a ciegas.

Un 429 conserva la pausa máxima ya observada. Solo acepta `Retry-After` o `google.rpc.RetryInfo`; si faltan, se usa una espera explícita de 60 segundos y se vuelve a evaluar el servicio. Nunca se interpreta prosa de errores. Si no queda proveedor disponible, el adaptador pasa directamente de `en_curso` a `cancelado` antes de devolver `SinCupo` y liberar los libros. Los turnos nacen `privado`: ningún consumidor genérico puede reclamarlos, ni antes del primer envío. No se guardan claves ni cuerpos de errores HTTP. Prompts y respuestas quedan locales, como en el prototipo.

`hecho` significa respuesta de transporte; únicamente el validador existente decide qué se guarda. La procedencia del respaldo se registra como `enrutador-api`. No se sustituyen los servicios activos, ni se cambian workflows. La activación productiva y las mediciones reales quedan para la siguiente sesión.

## Control automático

`tests/test_texto_proveedores_integracion.py` prueba dos conexiones concurrentes, reinicio, exclusión de turnos ajenos, cancelación por 429, reservas durante consulta/guardado, renovación y finalización del hilo, selección desfasada y activación optativa. `tests/test_reading_texts.py` prueba transporte, conversación, validador y guardado con un payload real.

## Fuentes

- [Prototipo #2155](https://github.com/davidpd89/web-escritor/pull/2155), commit `96faecc3e604a19a15157763793a85878e378b04`.
- Informe local previo: `.worktrees/meta-integracion-1212/.ci/meta-integracion-2026-12-12.md`.
- Contratos existentes: `scripts/reading-texts.py`, `scripts/meta_control.py`, `scripts/llm_api.py`.
- No se consultó ChatGPT ni se investigó en internet por prohibición expresa de esta tarea.
