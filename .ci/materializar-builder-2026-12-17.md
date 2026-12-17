# Fallo de materializar en el runner social: el error del builder no llegaba al log (2026-12-17)

- Tarea: leer los «materializar falló ... en build-....py» del 17/12 y arreglar ese builder en origen.
- refresh.log (17/12): una línea, 04:32Z, `materializar falló rc=1 en build-reading-catalogue.py` (también 22:35Z del 16/12, ya con el formato de #2389). Antes, el mismo fallo cada ~6 h desde el 15/12. El runner apunta `.local/materializado.dia` aunque falle, así que reintenta una vez por día.
- Reproducción: `python scripts/build-reading-catalogue.py` en un worktree limpio desde origin/main (4a6910320af) **termina bien** (rc=0, «Catálogo OK: 26125 libros publicados; 31382 archivos actualizados», >10 min). El fallo NO se reproduce con el código de main: depende del runner (checkout/entorno/disco: C: al 98 %, 14 GB libres) y su causa sigue desconocida.
- Causa de que no se vea (reproducida con test): `materializar_generados._py` lanzaba el builder con `subprocess.run(...)` heredando stderr; en Windows, si quien nos lanza captura stderr (el refresco social lo hace), el stderr del builder se pierde. Además el final de stderr era el traceback de `check=True`, y refresh.log solo guardaba 400 caracteres.
- Cambios:
  - `scripts/materializar_generados.py`: `_py` pasa stderr explícito (`_stderr_propio`); nueva `cli()` que convierte `CalledProcessError` en una línea `FALLO build-x.py rc=N` (sin traceback) y devuelve el código; `__main__` usa `cli`.
  - `scripts/research/gpt_social_refresh.py`: refresh.log guarda 1200 caracteres de stderr, no 400.
  - `tests/test_materializar_generados.py::FalloDeUnBuilder`: el error del builder aparece en stderr capturado y la última línea es `FALLO build-x.py rc=3` (fallaba antes del arreglo).
- Verificado: `pytest tests/test_materializar_generados.py tests/test_materializar_del_dia.py tests/test_gpt_social_refresh.py` (48 ok); `tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py` (45 ok).
- NO verificado / pendiente: la causa real del rc=1 del runner. Tras fusionar y el siguiente refresco con `--asegurar-dia` (día nuevo de Madrid) la línea de refresh.log traerá el error del builder; arreglarlo entonces. No se ha tocado el checkout del runner (`C:\GIT\web-escritor-social-runner`).
- `.ci/PENDIENTES.md` no tiene la sección «ACTIONS: registro problema → solución permanente» en main: sin fila añadida.
- Incluye también `.ci/materializar-fallo-builder-2026-12-16.md` (informe previo, sin commit).
