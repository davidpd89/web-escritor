## Informe CI — 17/12/2026 — web-escritor

- **Estado inicial:** c3 #2419 fusionada. Contratos de main, run 50078172293, `success` antes del trabajo.
- **Defecto reproducido:** el nuevo contrato detectó ambos agregadores afectados, correspondientes a #2415 y #2412, antes del arreglo.
- **Cambios:** sustitución de `always()` por `!cancelled()` en `required-merge-gate` y `content-indexes`; nuevo contrato YAML transversal, actualización de `test_gate_espera` y retirada de comentario obsoleto. Revisados los otros dos workflows sin necesidad de cambios.
- **Verificaciones posteriores:** 72 tests y 68 subtests aprobados: arquitectura CI, gate, borradores y los tres contratos reparar_en_origen, check_reading_data_cobertura y gh_listas. La suite con git_rutas_nul se interrumpió tras superar diez minutos materializando el catálogo; pendiente en Actions. puerta_previa --lista: 134 contratos; no se ejecutan localmente por la norma >50. git diff --check sin errores.
- **Registro ACTIONS:** actualizada la fila existente, sin marcarla como resuelta hasta verificar main y una cancelación real.
- **PR:** única, en borrador. Plan: pasar a ready tras 60 segundos desde el último push y ejecutar `gh pr merge --auto --squash`, sin seguimiento posterior de CI.
- **Pendientes:** CI, fusión, contratos en main y prueba real de cancelación por `concurrency`. Las ejecuciones remotas y su comprobación quedan a cargo del jefe.
- **Navegación:** ningún navegador nuevo abierto.
Incidencia local: git archive detenido sin salida; recuperación de dos scripts y worktree desde origin/main completada. Cerrados los procesos propios de generación al exceder el plazo. Sin otros servicios locales propios activos.
