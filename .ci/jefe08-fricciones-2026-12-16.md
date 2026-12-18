# jefe08: fricciones repetidas de los trabajadores, arregladas en origen (16/12/2026)

Rama `jefe08/fricciones-trabajadores`. Método: `.claude/skills/causa-raiz/SKILL.md` (causa, clase, test por clase, lección).

## Cómo se contó
Script propio sobre los 127 documentos de 15-16/12: logs de `C:\Users\pblac\ia\logs` (UTF-16) y `.ci/*-2026-12-1[56].md`.
«Veces» = documentos distintos que mencionan el tropiezo (suelo, no techo: los logs `-p` solo guardan el resumen final).
El coste es estimación mía (una vuelta de CI ≈ 30 min; lo demás, tiempo del trabajador).

## Tabla

| Tropiezo | Veces | Coste estimado | Arreglo estructural | Comprobado |
|---|---|---|---|---|
| `scripts/worktrees.py` del main local desfasado (597 commits atrás, el fichero ni existe) y copiado a mano | 8 (+ lo viví yo al empezar) | 5-10 min por tarea | `worktrees.py` se relanza solo con la copia de `origin/main` (`autoactualizar`, con anti-bucle `WT_AUTOACTUALIZADO`); `C:\Users\pblac\ia\wt.py` hace lo mismo sin depender del main local (arranque) | tests de `autoactualizar` (anti-bucle, sin origin, mismo texto); `python wt.py --help` arranca el `worktrees.py` de origin/main desde cualquier carpeta (el mismo mecanismo con el que creé este worktree a mano) |
| Worktree ligero sin `recomendaciones/` (y sin `assets/reading-covers/`): `check-asset-versions.py`, tests de sitemaps y `build-*.py` fallan o se saltan | 18 | 10-20 min por tarea + PR con rojos «de entorno» | Causa: el checkout parcial excluía directorios que ya tienen ficheros versionados (3 páginas a mano en `recomendaciones/`, 2.752 portadas). `EXCLUIR` solo deja lo que no está en git (`pagefind/`). Misma causa que #2314 (`bump-asset-version` borró 3 páginas) | `tests/test_worktrees_ligero.py::test_ninguna_exclusion_tapa_una_fuente_versionada` (falla si una exclusión cubre un fichero de `git ls-files`); en este worktree `huella()` ya no da `FileNotFoundError` y `build-reading-catalogue.py` pasa de «portada local inexistente» a construir |
| Servidor 4173 sin saber si quedó parado (no hay `pgrep` en Windows) | 6 | 5 min + QA que mide el servidor de otro worktree | `qa/servidor_local.py`: contexto `servidor_local()`, orden `correr -- <cmd>` (exporta `QA_ORIGIN`, mata el árbol siempre), `estado` y `parar`; falla si el puerto está ocupado; prohíbe 9224/9240/9261/9263/9265; sin rutas por CLI | `tests/test_qa_servidor_local.py` (6): sirve y deja el puerto libre, excepción dentro, puerto ajeno intacto, puertos prohibidos, `correr` con código de salida |
| Tests no repetidos tras un rebase | 7 | 1 vuelta de CI (~30 min) | `scripts/antes_de_push.py` anota (HEAD, origin/main) tras pasar; el gancho pre-push lo repite si cambia cualquiera de los dos (rebase) y no si no | `tests/test_antes_de_push.py::Marca` (rebase invalida, árbol sucio no cuenta) |
| PR que caen en content-indexes por no regenerar la salida de `build-*.py` | 8 | 1 vuelta de CI + regenerar | `antes_de_push.py` corre `--check` de los builders de salida versionada (feed, calendarios, article-tools, editorial-facts) si el diff toca HTML/data/builders; `--completo` añade la cadena de generados (`materializar_generados --asegurar`, page-order, site-shell, sitemap, asset-versions) | `tests/test_antes_de_push.py::Principal` (elige builders según el diff, fallo → exit 1 sin marca). La cadena `--completo` no la he podido cerrar de principio a fin (ver pendientes) |
| Sonar: scripts de `qa/`/`scripts/` con rutas libres por CLI (S8707) | 9 | 1 vuelta de CI por PR (6 PR rotas la noche del 15/12) | `rutas_libres_por_cli` en `antes_de_push.py` (opciones `--out/--json/--dir…` sin `basename`/`realpath`/`relative_to`, y `process.argv` + escritura en `.mjs`); marca `sonar-ok: motivo` para casos razonados | `tests/test_antes_de_push.py::RutasLibres` (5). Es heurística: avisa de la clase, no sustituye a Sonar |
| `-p` que termina esperando a un «monitor» que nunca avisa | 22 (menciones de monitor/vigilante/segundo plano; ~5 acabaron en «sigue pendiente») | turnos enteros sin veredicto | No cabe en código del repo (es del modo de lanzado): regla en `C:\Users\pblac\ia\cola\PLANTILLA-ronda.txt`: nada de Monitor/background, esperar en primer plano con `esperar_requeridos.py <PR> --plazo 9` y repetir con código 2 | Solo la plantilla (sin comprobar en una ronda real) |
| Choques de `?v=` | 47 menciones (casi todas bump normal) | — | Lo lleva jefe02: no duplicado. La plantilla solo remite a `bump-asset-version.py` | n/a |

Lección registrada en `config/lecciones.json` (3 entradas con control; valida `tests/test_lecciones.py`).
El gancho (`puerta_previa.GANCHO`) pasa a ser el que ya estaba instalado a mano (marcadores de conflicto de #2314) más la llamada a `antes_de_push.py`;
`--instalar` ya reconoce y reemplaza el gancho manual anterior.

## Comprobado
- `pytest tests/test_worktrees_ligero.py tests/test_qa_servidor_local.py tests/test_antes_de_push.py tests/test_puerta_previa.py tests/test_limpieza_disco.py tests/test_bump_asset_version_ligero.py`: en verde en local (con `--basetemp` propio: en esta máquina el temporal por defecto de pytest da `PermissionError`, ajeno al cambio).
- `python tests/test_lecciones.py`: ok (69 lecciones).
- Test de limpieza ajustado: usaba `recomendaciones/` como ejemplo de directorio excluido; ahora `pagefind/`.

## Pendiente / no comprobado
- `antes_de_push.py --completo` de principio a fin y `check-asset-versions.py` en un worktree ligero: la materialización de lo generado tarda muchos minutos; lo comprueba la CI de esta PR (no he esperado su final en local).
- Un worktree ligero ya existente se arregla con `python C:\Users\pblac\ia\wt.py ligero <nombre>` (reaplica el checkout parcial y trae lo que faltaba); los nuevos ya salen bien.
- Instalar el gancho en el clon (`python scripts/puerta_previa.py --instalar`) tras fusionar: el gancho en `.git/hooks` es del clon y no va en la PR.
- `PLANTILLA-ronda.txt` y `wt.py` viven fuera del repo (`C:\Users\pblac\ia`); las plantillas `tarea-*.txt` ya en cola no se han tocado.
- El `--plazo 9` de la plantilla supone que la herramienta de shell del trabajador corta a 10 min; no medido.

## Continuar (chat nuevo)
«En C:\GIT\web-escritor mira la PR de `jefe08/fricciones-trabajadores`: espera con `python scripts/esperar_requeridos.py <PR> --plazo 9`; si falla, lee solo el log del fallo. Si se fusiona, ejecuta `python scripts/puerta_previa.py --instalar` y `python C:\Users\pblac\ia\wt.py limpiar`, y borra `.worktrees/jefe08`.»
