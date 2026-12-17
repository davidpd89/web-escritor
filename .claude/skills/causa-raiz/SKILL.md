---
name: causa-raiz
description: "Usar ante cualquier fallo (CI roja, carga caída, test que falla, error en producción, PR que no se fusiona) antes de tocar código. Investigar, reproducir, cubrir la clase de fallo y dejar la lección con su control en config/lecciones.json."
---

# Arreglar un fallo por su causa, no por su síntoma

ADR: `docs/decisiones/0001-metodo-de-trabajo.md`. Ningún arreglo se da por terminado sin los cinco pasos.

1. **Investigar antes de cambiar nada.** Leer el log entero del paso que falla (`gh run view <id> --log-failed`),
   el diff que lo introdujo (`git log -S`, `git blame`) y si ya pasó antes: `config/lecciones.json`,
   `.ci/pendientes/` (ficheros; el índice `.ci/PENDIENTES.md` se genera con `python scripts/pendientes_indice.py`) y los informes de `.ci/`. Si la lección ya existe con control, el fallo es que el control
   no lo vio: se arregla el control.
2. **Reproducir en local** con la entrada mínima: un test que falle hoy por la misma causa. Sin reproducción no
   hay causa, hay hipótesis; si no se puede reproducir, decirlo y no darlo por arreglado.
3. **Nombrar la clase de fallo**, no el caso: «un libro con ISBN repetido» → «cualquier clave repetida en la
   entrada»; «el test X tarda» → «tests que crecen con el catálogo». Buscar el resto de sitios con la misma forma
   (`grep`) y cubrirlos todos en la misma PR.
4. **Arreglo con test por clase.** El test de la clase entra en la PR y corre en CI. Antes de programar algo
   nuevo, buscar si ya existe en el repo o en un proyecto público (adoptar antes que desarrollar).
5. **Registrar la lección.** Entrada en `config/lecciones.json` con `invariante` y `control` (el test, hook o
   check que impide repetirlo). Si no hay forma razonable de automatizarlo: `revision-manual` con `nota` de qué
   falta; saldrá en el arranque de cada sesión hasta que tenga control. Si el fallo vino de una orden del agente
   (fusionar, lanzar un workflow, crear una PR), el control va en `scripts/agente/guarda.py` con su caso en
   `tests/test_agente_guarda.py`.

En la PR (plantilla `.github/pull_request_template.md`): causa, clase, test y lección.

No vale: reintentar hasta que pase, subir un timeout sin saber por qué tarda, desactivar el check, parchear el
dato de esta noche, o anotar la lección solo en memoria o en `.ci/pendientes/`.
