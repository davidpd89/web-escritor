# postdeploy-deep-audit: espera de /_release/<sha>.json con plazo (16/12/2026, noche)

Tarea del jefe sobre PENDIENTES («postdeploy-deep-audit espere a /_release/<sha>.json 200»). Sigue al informe `postdeploy-espera-marcador-2026-12-16.md` (que solo añadió el aviso de «intento N»).

## 1. Medición (gh run list/view, workflow_run de postdeploy-deep-audit)
- Se pidieron 60 runs y quedaron 23 acabados en success/failure (el resto skipped/cancelled), de 15/12 12:46 a 16/12 22:30. Script de medida temporal (no se versiona): jobs/pasos por `gh api` + `gh run view --log-failed`.
- **Fallos por 404 del marcador: 2 de 23** (runs 49543316482 y 49626985343, ambos del 15/12). Los dos acabaron con `release marker HTTP 404 (attempt 8/8)` en el paso 4 («Audit live internal URLs referenced by JSON-LD»), con los pasos 1-3 del mismo SHA en verde: el marcador **desapareció a mitad del job** (otro deploy lo sustituyó), no fue propagación lenta. Hoy lo cubre SUPERSEDED (ADR 0004) si el tip ya está live.
- **0 de los últimos 13 runs** fallan por el marcador: los 13 fallan en el paso 1 en 1-3 s por contenido caducado («ilustre-fregona-zahara-2026: expired 2026-12-15»), asunto aparte.
- Los 9 runs que pasan el paso 1 (auditoría que espera con 8 intentos × 3 s·n = hasta 84 s) en 18-36 s en total: ninguno se acercó al tope.
- **No medible: cuánto tarda un 404 en pasar a 200.** El log no guarda los reintentos que acaban en 200. Con este cambio el aviso ya sale con intento y ms (`disponible en el intento N tras X ms`); revisar tras ~2 semanas y ajustar el plazo con datos.
- Conclusión honesta: la cifra no demuestra que el plazo de 5 min haga falta (0 propagaciones lentas probadas); se aplica porque lo pide el jefe, es barato (solo corre si el marcador no está) y deja medición.

## 2. Cambio (solo script, sin workflow)
`qa/production-release-marker.mjs` (+ `qa/lib/release-superseded-state.mjs`, `qa/production-professional-resources-audit.mjs`). El workflow no se toca (el trabajo está en el script que llama): sin ADR nuevo.
- Sondeo con backoff 1,5 · 3 · 6 · 12 · 20 s (tope 20 s) hasta un **plazo de 5 min** (`RELEASE_MARKER_DEADLINE_MS`, opción `deadlineMs`); el último sleep se recorta para intentar justo en el plazo. Ya no hay 8 reintentos fijos (la auditoría de recursos profesionales usaba 8 × 3 s·n, ahora usa el valor común).
- Pasado el plazo: (1) otro SHA live → SUPERSEDED como antes; (2) si no → **NO VERIFICADO**: `::warning title=RELEASE-MARKER-NO-PROPAGADO::`, línea en el resumen del job, la auditoría termina con 0 y **no cuenta como PASS**. Se recuerda en `RUNNER_TEMP` para que los pasos siguientes del job no repitan 5 min de espera (si no, 12 pasos × 5 min agotarían el job de 20 min).
- Sigue en rojo (error `release marker unavailable ...`) cuando `RELEASE_MARKER_STRICT=1` o `GITHUB_EVENT_NAME=schedule`: en la ejecución nocturna el deploy acabó hace horas y un marcador ausente es real; así un marcador roto de verdad no queda en verde para siempre sin tocar el workflow.
- Inyección de `fetchFn`, `sleepFn`, `nowFn` para probar sin red ni tiempo real.

## 3. Verificaciones (todas en local)
- `node tests/test-production-release-marker.mjs`: PASS. Casos nuevos con reloj falso (sin red): 404,404,200 → sleeps [1500, 3000] y aviso «intento 3 tras 4500 ms»; llega a los 4 min → 200; nunca llega → espera exactamente 300000 ms, aviso, `unavailable`, y el paso siguiente no pide nada; estricto → error tras 300000 ms; plazo configurable; plazo agotado con otro SHA live → superseded. Subproceso real: exit 0 + `::warning` + resumen + segundo paso «ya detectado»; con `schedule` falla.
- `node tests/test-production-fetch.mjs`: PASS. `node --check` de los tres .mjs tocados: ok.
- Puerta previa al push: `pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py` → 41 passed.

## Pendiente
- Medir tras ~2 semanas con los avisos «disponible en el intento N» y «NO VERIFICADO» (grep en logs de production-parity) y ajustar el plazo.
- Ninguna ejecución real de Actions con el cambio todavía: el workflow solo lo ejercita tras un deploy (PR solo cubre el test local). Lo anterior es prueba local, no confirmación en producción.
- Los 13 rojos recientes por «expired 2026-12-15» (contenido) no son de esta tarea.
- No se tocó Cloudflare ni el workflow.
