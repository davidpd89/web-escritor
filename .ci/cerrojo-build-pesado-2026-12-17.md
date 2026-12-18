# Cerrojo de builds pesados + tope del gancho pre-push (17/12/2026)

Cambios
- `scripts/cerrojo_build_pesado.py`: lock en `%LOCALAPPDATA%\web-escritor\build-pesado.lock` (pid, worktree, hora; rancio si el pid no vive o >3 h). Espera con aviso cada 30 s «ESPERANDO BUILD PESADO DE <pid>/<worktree>»; tope = 2 x duración del build anterior (`duraciones.json`, sin historial 2 x 600 s). Pasado el tope: llamante puerta (`WEB_ESCRITOR_LLAMANTE` = puerta_previa/antes_de_push) -> «BUILD DELEGADO A ACTIONS: usa regenerar-pr» y exit 0; otro -> exit 75. Sin cerrojo en CI (GITHUB_ACTIONS). Los hijos del dueño pasan (materializar -> build-*).
- Enganchado en `materializar_generados.py` (todo salvo --versionado/--huella), `build-reading-catalogue.py` y `build-pagefind-index.py` (solo build, no --check).
- Gancho pre-push (`antes_de_push.py`): tope de toda la puerta = 2 x la anterior (mín. 120 s, defecto 300 s); mata el árbol de procesos (taskkill /T) y, desde el gancho, no bloquea el push («DELEGADA A ACTIONS»).
- Causa real de los >20 min medidos: `tests/test_git_rutas_nul.py::TrinqueteTest` usaba `arbol_publicado.listar`, que ejecuta `materializar_generados.py --asegurar` (build completo) solo para listar scripts/*.py. Ahora usa `versionados` (solo git ls-files). Los otros 3 tests base no regeneran: con la máquina cargada 83 s (gh_listas), 63 s (cobertura), 28 s (reparar) por escanear el repo.

Comprobado: tests/test_cerrojo_build_pesado.py (13: dos procesos, pid muerto, CI, hijo, tope, delegación), test_antes_de_push.py, test_puerta_previa.py (con TEMP propio: pytest-of-DP da acceso denegado en este PC), los 4 tests del gancho (test_git_rutas_nul ya termina).
Pendiente: puerta_previa lista 309 contratos (>50): la cubre Actions. Prueba real con dos builds simultáneos no hecha (RAM compartida con otros workers).
Aviso: los tests de antes_de_push escriben duraciones.json real (mín. 120 s lo protege).
