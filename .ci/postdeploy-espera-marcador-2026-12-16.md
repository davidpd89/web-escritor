# postdeploy-deep-audit: espera de /_release/<sha>.json (16/12/2026)

Tarea: PENDIENTES línea 108. Decidir si la espera de 8 reintentos pasa a sondeo con tope.

## Medición (gh run view --log, 16 últimos runs no cancelados/omitidos, 16/12)
- La espera vive en `qa/production-release-marker.mjs` (`assertProductionRelease`, attempts=8, retardo 1,5 s × intento → 42 s en total). No está en el YAML.
- Mensajes `release marker HTTP 404`, `release marker unavailable` o `superseded`: **0 de 16 runs**.
- Fallos de production-parity de esos runs: caducidad de contenido ("expired 2026-12-15") y comprobación del día de `version.json`. Ninguno se debe al marcador.
- El log **no registra** los reintentos que acaban en 200, así que "cuántos 404 pasan a 200 y en cuánto tiempo" **no se puede medir** con los logs actuales.

## Decisión
- Cifra previa: 0 fallos atribuibles a la espera de 42 s en 16 runs. No hay evidencia que justifique cambiar a un sondeo de 5 min.
- No se toca código ni workflow. Un tope de 5 min alargaría los fallos reales hasta 5 min sin beneficio demostrado.
- Cifra esperada tras el cambio: no aplica (sin cambio).

## Pendiente (opcional, si el jefe quiere datos)
- Añadir un `console.warn` cuando el marcador llegue con intento > 1 (intento y ms), en `qa/production-release-marker.mjs`, y revisar tras ~2 semanas. Si hay recuperaciones tardías (>42 s), pasar a sondeo 15 s con tope 5 min, con test sin red (404→200 y tope agotado) en `tests/test-production-release-marker.mjs`.

## Verificaciones
- Solo lectura de logs. No se ejecutaron tests (no hay código nuevo). Sin PR, sin push.

## Seguimiento (16/12, PR marker-intento-warn)
- Hecho el pendiente opcional: `assertProductionRelease` emite `console.warn` con intento y ms cuando el marcador llega con intento > 1.
- Test sin red en `tests/test-production-release-marker.mjs` (404,404,200 → un aviso "intento 3/5"; primer intento → sin aviso).
- Pendiente: revisar los avisos tras ~2 semanas; si hay recuperaciones >42 s, valorar sondeo 15 s con tope 5 min.
