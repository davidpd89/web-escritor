# Encargo encadenado samuel19 (13/12/2026)

## Hecho
- **#2217 (KU)**: rebase sobre main; conflicto en `config/lecciones.json` (dos lecciones nuevas: se conservan ambas). 13 tests de lo tocado en verde. Auto-merge activo, CI en curso al cerrar.
- **#2174 (orientación propia)**: rebase con `-X theirs` en los 22 JSON de `data/reading-texts` (la PR ya retiraba el módulo con marcas `entity` que main limpió en #2216); `neil-wilson.json` queda borrado como en main. Tests de textos en verde. Auto-merge activo; CI en curso.
- **#2222**: el rojo era el doble de test sin `limpiar_arbol` (#2221 ya en main); el rebase lo resuelve. 10/10 obligatorios en verde, **fusionada**.
- **#2225**: rojo real = `radar-convocatorias.js?v=10` en el builder pero `TRACKED_ASSETS` en 9 y sin hash. Declarada la 10 y hash registrado; **fusionada**. Verificado sin materializar: 0 referencias desfasadas, 0 errores de hash.
- **#2197**: (a) el doble `Page` de `test_gemini_web_429.py` no tenía `set_default_timeout`; (b) Sonar S8705 (inyección de argumentos) en `textos_web_bucle.orden`: `--parte` validada K/N con enteros y todos los valores pegados a su opción (`--opcion=valor`). **#2200** lleva los mismos commits. **Sigue en rojo solo por Sonar S8705** (ver Pendiente).
- **Tarea 4**: `check-asset-versions.py` tardaba porque `arbol_publicado.listar` materializa ~6800 páginas generadas en un worktree nuevo (~2 min, más de 10 con pytest) y luego recorre 29688 páginas (55 s). Nuevo `--solo-versionado` (0,5 s) para la puerta local; la CI no cambia. PR **#2228** con test, **fusionada**.

## No hecho / causa
- **#2215 (datos, r2)**: no se resuelve a mano. 507 ficheros, 59 conflictos en `data/reading-catalogue/libros/*.json`, 994 altas ya trasladadas una vez por el bot. AGENTS.md: una PR de datos en conflicto no se parchea, se relanza la carga. Sin tocar workflows no hay otra vía. Queda abierta; la sustituirá la próxima carga.
- **Carga manual (punto 3)**: NO lanzada. `reading-catalogue-sync.yml` solo admite `dry_run` y `live_provider_pilot` (no hay cupo mínimo) y hay dos PR de datos abiertas (#2174 en CI, #2215 atascada): sería una cadena aplazada. El artefacto `reading-intake-review` del 13/12 (run 49084220846) es anterior a #2222: no trae `nodos_sin_mapear` ni orden. Mapeo de materias sin mapear: pendiente de la próxima carga.

## Pendiente
- **#2197 y #2200 bloqueadas por Sonar `pythonsecurity:S8705`** (taint: `parse_args` -> `Popen(orden(args))` en `scripts/textos_web_bucle.py`). Validar `--parte` y pegar valores a su opción no lo limpia (Sonar no reconoce el saneamiento). Opciones: marcarlo falso positivo en SonarCloud (el hijo es un script propio, valores no externos) o dejar de pasar rutas por argv. Tests locales en verde; el rojo es solo ese gate.
- CI de #2174 y #2217 (auto-merge activo).
- Tras fusionar #2174: lanzar la carga normal y revisar el artefacto (orden novedades → autores de novedades → autores con ficha → nuevos; materias sin mapear con tests).
- Aviso: `.worktrees/s19-*` existen (2200, 2174, 2215, ramas, 2217); borrar al terminar.
