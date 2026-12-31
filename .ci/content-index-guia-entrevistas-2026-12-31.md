# Check content indexes rojo: guía de entrevistas fuera del registro (31/12/2026)

## Problema
- `content-index-check.yml` en rojo en main desde ad8174f32 (#3574, «Entrevistas: los tres correos, el cuestionario y la guía»).
  Último verde 8885ec39d (run 52981369712); rojos 52982358672 y 52987616331.
- Fallo (`Check canonical navigation coverage`): `sitemap route missing from registry: /recomendaciones/entrevistas/guia/`.
- Misma causa en «Contratos en main» (run 52983578866): 3 casos de `check-navigation-coverage` en los contratos.

## Causa
#3574 añadió la página `render_interview_guide` (pública e indexable, entra en el sitemap) en
`scripts/build-reading-catalogue.py`, pero no su entrada en el registro de contenidos que genera ese mismo builder.

## Arreglo (en origen, sin silenciar el check)
- `scripts/build-reading-catalogue.py`: el registro generado incluye `reading-index-entrevistas-guia`
  (url `entrevista_paginas.GUIA`, título `GUIA_TITULO`, audiencia writer, job publicar-presentar), justo tras los índices
  de autores/editoriales/entrevistas. Prefijo `reading-index-`: lo gestiona `merge_registry` (idempotente).
- `data/content-registry.json`: la misma entrada, en la posición y con el formato que da `registro_contenido.serializar`.

## Verificado (local)
- JSON válido, 88 506 entradas, sin ids duplicados; `ast.parse` del builder correcto.
- `check-navigation-coverage.py` de origin/main en una raíz temporal (sitemap sintético desde el registro): con el
  registro de main sale exactamente el error de CI; con el nuevo, desaparece y no aparece ningún error nuevo
  (aparte del ruido de `sourceFile does not exist` por no haber HTML en la raíz temporal, igual en ambos casos).
- No se ha ejecutado el builder del catálogo entero en local (norma: 1,5 GB, lo cubre Actions).

## Pendiente
- Veredicto del run despachado de content-index-check sobre la rama, y de la PR (lo sigue el jefe).
- Ajeno a esta tarea, también rojo en «Contratos en main» (run 52983578866): `test_re_sub_reemplazo_literal`
  señala `scripts/entrevista_correo.py:63` (reemplazo construido con `rf'...'` en `re.sub`). #3584 (abierta, misma
  área) no toca esa línea. Necesita tarea propia.
- Un worktree a medias `.worktrees/guia-registro` (rama local `fix/registro-guia-entrevistas`, sin commits) quedó
  por un checkout cortado a los 600 s; ver salida final.
