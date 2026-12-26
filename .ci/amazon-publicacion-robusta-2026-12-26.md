# Publicación de Amazon robusta (26/12/2026)

Rama `automation/amazon-publicacion-robusta` (worktree `.worktrees/amazon-publica-robusta`), sobre origin/main `bdfbaa1169e`.
Rebasada sobre main tras #3148/#3155/#3156; pruebas nuevas y de cobertura repetidas (23 en verde).

## Problema
`reading-amazon-audit.py publish` (20-40 min) era hija del lector (`Popen`). `amazon-edge-limpiar.ps1` cierra el lector
anterior con `taskkill /T` y se llevaba la publicación. Además, un dato malo («Autor sin fuentes», PR #3148) tumbaba la
regeneración en Actions y la PR quedaba abierta y sin auto-merge.

## Cambios (scripts/reading-amazon-audit.py)
1. **Aparte del lector**: `start_publish` lanza un intermedio (`python -I -c SOLTAR`) que arranca `publish` con
   `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP` (+ `CREATE_BREAKAWAY_FROM_JOB` si el trabajo lo permite) y sale: la
   publicación ya no cuelga del árbol del lector. El bucle ya no espera la publicación al acabar.
2. **Una sola a la vez**: cerrojo `LOCAL/publish.lock` (`{pid, desde}`) que toma `main()` antes de `estado_local.vigilado`.
   Rancio si el PID murió, si tiene más de 10 h o si el PID es de un proceso nacido después del cerrojo (reutilizado).
   `start_publish` tampoco lanza si hay una viva.
3. **Validación antes de la PR** (`validar_antes_de_pr`): catálogo con `reading_quarantine.isolate` (= `build.validate`,
   el publicado que falla vuelve a su versión de main) y autores con `build.load_author_records` ficha a ficha
   (la nueva sale, la publicada vuelve a main, duplicados fuera). Aviso `::warning::` y lista en el cuerpo de la PR.
4. **PR huérfana**: `retomar_huerfana` busca PR `automation/reading-catalogue-amazon-*` abiertas sin auto-merge;
   regenera (`regenerar_en_actions`) y fusiona (`publisher.run`) en vez de abrir otra. Si falla, la cierra con
   comentario y sale una publicación nueva ya validada.

## Verificaciones (locales)
- `tests/test_amazon_publicacion_robusta.py` (19 casos sintéticos). **Antes del arreglo: 14 fallos + 3 errores**
  (incluido `taskkill /T /F` real del lector falso: «la publicación murió con el lector»). **Después: 19/19.**
- Contratos del lector y rápidos de la norma: 159 passed (fichas_completas, isbn_sueltos, lector_log_heredado,
  reading_amazon_audit, arbol_publicacion, cobertura, reparar_en_origen, gh_listas, git_rutas_nul). `ruff` limpio.
- Medidas reales: lanzar la publicación aparte 0,18 s (padre ≠ lector); autores de main 4.676 fichas en 1,2 s, sin
  avisos; caso #3148 (ficha sin fuentes añadida al fichero real) apartada sola en 2,4 s; catálogo de main 31.240 libros
  validado en 77,8 s, sin avisos.
- `puerta_previa.py` pasó de 10 min (lanzó `materializar_generados --asegurar`): parada y su proceso cerrado por PID.

## Pendiente
- Comprobar en `publish.log` la primera publicación real tras reiniciar el lector con este código.
