# Sonar rojo en #2454 (2026-12-18)
- Causa: único issue pythonsecurity:S8707 (path traversal) en scripts/metricas_pr.py:174, `--salida` abría una ruta libre. Quality gate: new_security_rating 3 (>1). Hotspots: ninguno.
- Cambio: `--salida` se reduce a un nombre de fichero en el directorio actual (os.path.basename). Test nuevo en tests/test_metricas_pr.py.
- Comprobado en local: pytest test_metricas_pr + los 4 de antes de push = 61 passed. puerta_previa.py superó 600 s y se paró: la cubre Actions.
- Pendiente: que Sonar quede en verde con el push (no verificado) y la fusión.
