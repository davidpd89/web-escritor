# Refresco social: sin reconstruir el catálogo en cada pasada (16/12/2026)

Encargo del jefe (16/12): `gpt_social_refresh.py --publish` lanzaba la cadena entera de generados (3,2 GB, ~20 min) en cada refresco.

## Diagnóstico
- **El commit social no necesita generados.** `gpt_social_publish.py` hace commit en un clon aparte (`publish-clone`, rama `social-estado`). Solo toca `redes-sociales/social-metrics.json`, comprueba que el diff sea exactamente ese fichero y no instala hooks ni pasa por ninguna puerta. Ese fichero no está ni en `FUENTES` ni en `GENERADOS` (lo comprueba un test).
- **Quién lo pedía:** `materializar_fichas()` llama a `materializar_generados.py --asegurar` para que RRSS (`RRSS_DavidPorto/tools/pinterest_landing.py`, `book_page`) encuentre `recomendaciones/libros/*/index.html` en `C:\GIT\web-escritor-social-runner`. A RRSS solo le importa que la ficha exista.
- **Por qué reconstruía siempre:** la tarea programada corre cada 6 h y hace `reset --hard origin/main` antes de cada pasada. La huella de `--asegurar` incluye `data/**` y el día de Madrid, y main cambia `data/**` varias veces al día, así que la huella nunca coincidía.
- **Agravante (refresh.log del runner):** la cadena **falla siempre** (rc=1): 15/12 22:14→22:30, 16/12 04:15→04:33, 10:15→10:37 y 16:15→16:38. Como falla, la marca de huella nunca se actualiza. Las fichas sí quedan en disco (25 127 en el runner, con el testigo presente), así que el fallo está en un builder posterior.

## Cambio (PR en este informe)
- `materializar_generados.py --asegurar-dia` (`asegurar_del_dia`): construye como mucho una vez por día de Madrid (marca `.local/materializado.dia`). Delega en `asegurar()`, así que si la huella completa coincide tampoco construye. La marca se escribe **también si falla**: falla una vez al día, no cuatro, y el error sigue saliendo con rc≠0.
- `gpt_social_refresh.py` usa `--asegurar-dia`. Si falla, el log nombra el último builder lanzado (sale de stdout).
- Tests: `tests/test_materializar_del_dia.py` (nuevo: criterio por día, fallo, falta de testigo, antes del corte, CLI, guarda de que el refresco no vuelve a `--asegurar` y de que el publicador solo toca el JSON social) y el ajuste en `tests/test_gpt_social_refresh.py`.

## Antes / después (estimado)
| | Antes | Después |
|---|---|---|
| Pasadas con cadena completa al día | 4 (cada 6 h) | ≤1 (0 si la huella coincide) |
| Minutos de materializar al día | ~80 (16–24 min × 4) | ~20 (1 pasada); las otras 3, ~0 s (lee la marca) |
| Pico de RAM | 3,2 GB cuatro veces al día | 3,2 GB como mucho una vez al día; 0 MB extra en el resto |

## Verificado
- Puerta local: `tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py` + `test_materializar_del_dia.py`, `test_gpt_social_refresh.py` y `test_materializar_generados.py` → 87 passed.
- `--versionado` en origin/main → false (tras el corte, así que el cambio aplica). `huella()` cuesta ~4,5 s; la vía rápida del día ni la calcula.
- No he tocado el runner ni su proceso. Tomará el cambio solo en su próximo `reset --hard` después de fusionar.

## Pendiente
- Encontrar el builder que falla en el runner: tras fusionar, el siguiente `refresh.log` lo nombrará («materializar falló rc=1 en build-….py»). Va en otra tarea.
- No se ha medido en real el ahorro de la próxima pasada; los números son estimaciones a partir del log.
