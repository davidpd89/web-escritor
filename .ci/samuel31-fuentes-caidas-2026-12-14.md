# samuel31 — fuente caída: copia caducada (14/12/2026)

## Hecho
`CachedHTTP.get` (scripts/reading_editorial_sources.py): si la fuente cae (5xx, 429, red, timeout, corte a mitad) y hay una
copia conocida de menos de 30 días, se sirve esa copia caducada (`http.stale` la cuenta) en vez de perder el libro esa
noche. Sin petición extra (el diseño «un intento y reintento en la carga siguiente» no cambia: respeta 429/Retry-After
al no insistir). No se tapan: 4xx, robots, host no permitido, tamaño, presupuesto ni copias con metadatos rotos.

## Comprobado
`tests/test_fuente_caida_copia_caducada.py` (6 casos), `test_cache_editorial_danada`, `test_gpt_editoriales_contact_evidence`,
`test_reading_intake_pipeline`, `test_reading_free_prices`, `test_reading_telegram_worker`: verdes en local.

## Pendiente
CI/fusión de la PR. Mostrar `stale` en el informe de la carga (no hecho: ningún informe lee aún el contador).
