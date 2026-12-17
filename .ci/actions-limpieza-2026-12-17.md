# Limpieza Actions y worktrees — 17/12/2026
Sin commit. Sin cambios en workflows, #2345, #2331 ni Cloudflare.
Fantasma 43671627810: force-cancel devolvió HTTP 409; estado comprobado: in_progress, conclusión .
Borrado rama automation/radar-clock-2026-12-16-49832628725: exit=0; 
Pase único: 16 runs vivos; 2315 PR consultadas (paginación completa).
- Run [43671627810](https://github.com/davidpd89/web-escritor/actions/runs/43671627810): PR #1330 cerrada/fusionada; exit=1; Cannot cancel a workflow run that is completed
Informe 16/12: IDs ausentes de los estados vivos: 49801281840, 49818819055, 49819550049, 49819806171, 49822954911, 49826061038, 49832628725, 49833046800, 49833046808, 49836985334, 49836985351, 49851978318, 49852133123, 49852133193, 49857123967, 49857140887, 49857232758, 49858181002, 49858181071, 49859776082. Runs de main conservados: fuera del criterio de PR cerrada/SHA superado.
Cancelaciones aceptadas son solicitudes; no se ha esperado a su terminación ni a CI.
Worktree C:\GIT\we-main-rojo: remove sin force, exit=0; 
Worktree conservado (bloqueado): C:/GIT/web-escritor/.worktrees/cupos-api-1212
Worktree conservado (bloqueado): C:/GIT/web-escritor/.worktrees/gemini-meta-1213
Worktree conservado (sucio/no accesible): C:/GIT/web-escritor/.worktrees/jefe-f1
Worktree conservado (bloqueado): C:/GIT/web-escritor/.worktrees/jefe06
Worktree conservado (sucio/no accesible): C:/GIT/web-escritor/.worktrees/jefe08
Worktree conservado (commits locales/no verificable): C:/GIT/web-escritor/.worktrees/jefe13
Worktree conservado (bloqueado): C:/GIT/web-escritor/.worktrees/meta-integracion-1212
Worktree conservado (bloqueado): C:/GIT/web-escritor/.worktrees/proveedores-seguros-1212
Worktree conservado (bloqueado): C:/GIT/web-escritor/.worktrees/textos-agrupar-20261213
Worktree prune: exit=0; 
No se crearon navegadores, servicios ni procesos temporales persistentes. Se conservaron los cambios previos del usuario.

Comprobado: #2397 cerrada con comentario de sustitucion por #2408; rama eliminada (API exit 0). Ningun run vivo de esa rama en el pase.
Comprobado: we-r2386, we-r2365 y we-r2383 ausentes del registro final; we-main-rojo retirado. Los demas worktrees se conservaron.
Pendiente: fantasma 43671627810: API in_progress frente a force-cancel HTTP 409 y cancel normal que dice completado; no resuelto. Cero cancelaciones de runs aceptadas. No se hicieron esperas de CI.
Incidencia local corregida: PowerShell interpreto stderr de exito de gh como error tras cerrar #2397; se reanudo tras corregirlo.
Clasificador: ninguna denegacion; gh no disponible en aislamiento, ejecutado con elevacion autorizada.
